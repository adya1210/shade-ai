"""ShadeAI, a cross-brand foundation shade translator: Streamlit UI only.

Run: streamlit run app.py
"""
import logging
from html import escape

import streamlit as st

from shade_translator.blush import BLUSH_PATH, load_blush, suggest_blush
from shade_translator.bronzer import (BRONZER_PATH, MAX_GAP, load_bronzers, suggest_bronzer,
                                      suggest_contour)
from shade_translator.data import load_shades
from shade_translator.feedback import count_feedback, describe, log_feedback, votes, votes_text
from shade_translator.matcher import CLOSE, GOOD, NO_MATCH, match
from shade_translator.photo import (PHOTO_TIP, UNREADABLE, PhotoError, cap_for_photo, lab_to_hex,
                                    preview_with_box, read_skin, shade_from_lab)
from shade_translator.style import CSS, HERO, card_header
from shade_translator.tuning import PROBLEMS, answer_text, conflict, log_review, maybe_tune

FOOTER = (
    "Shade data: The Pudding / Sephora & Ulta swatches (2021). "
    "Swatch colors are approximate. Sample before buying."
)
NONE_TEXT = "None in this product."
PICK_MODE = "Pick my current shade"
PHOTO_MODE = "Use a photo of my skin"
PHOTO_TITLE = "Your skin tone (from photo)"
FACE_FOUND = "We found your face and read the color of both cheeks (highlighted)."
NO_FACE = ("No face found, so we read the color inside the box. "
           "For best results, use a front-facing photo of your face.")

st.set_page_config(page_title="ShadeAI", page_icon="🎨", layout="wide")
st.html(CSS)


@st.cache_data
def get_shades():
    return load_shades()


shades = get_shades()


@st.cache_data
def _blush_table(_modified):
    return load_blush()


def get_blush():
    """The blush list, re-read whenever blush.csv changes (the file's timestamp is the cache key)."""
    return _blush_table(BLUSH_PATH.stat().st_mtime if BLUSH_PATH.exists() else None)


@st.cache_data
def _bronzer_table(_modified):
    return load_bronzers()


def get_bronzers():
    """The bronzer/contour list, re-read whenever bronzer.csv changes."""
    return _bronzer_table(BRONZER_PATH.stat().st_mtime if BRONZER_PATH.exists() else None)


def a_to_z(values):
    """Alphabetical, ignoring case, so no brand gets a better spot."""
    return sorted(set(values), key=str.lower)


def product_picker(side):
    """Brand -> product dropdowns. Returns (brand, product); either may be None."""
    brand = st.selectbox(
        "Brand", a_to_z(shades["brand"]), index=None,
        placeholder="Choose a brand", key=f"{side}_brand",
    )
    products = a_to_z(shades.loc[shades["brand"] == brand, "product"]) if brand else []
    product = st.selectbox(
        "Product", products, index=None, placeholder="Choose a product",
        key=f"{side}_product", disabled=brand is None,
    )
    return brand, product


def shades_in(brand, product):
    """All shades of one product, listed light to deep."""
    rows = shades[(shades["brand"] == brand) & (shades["product"] == product)]
    return rows.sort_values("L", ascending=False)


def swatch(shade, size, title=None, note=None, subtitle=None, ideal=None):
    """A color block with the shade name under it (plus optional title and notes).
    ideal: an L*a*b* color shown as a small dot above the block ("Your ideal color")."""
    if subtitle is None:
        subtitle = f"{shade['brand']} · {shade['product']}"
    parts = []
    if title:
        parts.append(f'<div class="swatch-title"><span class="orb small"></span>{escape(title)}</div>')
    if ideal is not None:
        parts.append(f'<div class="swatch-ideal"><span class="swatch-ideal-dot" '
                     f'style="background:{lab_to_hex(ideal)}"></span>Your ideal color</div>')
    parts.append(
        f'<div class="swatch-chip" style="background:{shade["hex"]};height:{size}px"></div>'
    )
    parts.append(f'<div class="swatch-name">{escape(shade["label"])}</div>')
    parts.append(f'<div class="swatch-sub">{escape(subtitle)}</div>')
    if note:
        parts.append(f'<div class="swatch-note">{escape(note)}</div>')
    st.markdown(f'<div class="swatch">{"".join(parts)}</div>', unsafe_allow_html=True)


def pick_source():
    """Brand -> product -> shade. Returns (shade row, name for the log) or (None, None)."""
    brand, product = product_picker("src")
    shade_ids = [int(i) for i in shades_in(brand, product).index] if product else []
    shade_id = st.selectbox(
        "Shade", shade_ids, index=None, placeholder="Choose your shade",
        format_func=lambda i: shades.at[i, "label"], key="src_shade",
        disabled=product is None,
    )
    if shade_id is None:
        return None, None
    shade = shades.loc[shade_id]
    return shade, describe(shade)


def photo_source():
    """Photo -> skin color. Returns (color row, name for the log) or (None, None)."""
    st.caption(PHOTO_TIP)
    if st.toggle("Use my camera instead", key="use_camera"):
        upload = st.camera_input("Take a photo of your face", key="photo_camera")
    else:
        upload = st.file_uploader(
            "Upload a photo (JPG or PNG)", type=["jpg", "jpeg", "png"], key="photo_upload",
        )
    if upload is None:
        return None, None
    data = upload.getvalue()  # R-PRIV-01: the image stays in memory, never written to disk
    try:
        lab, face = read_skin(data)
        problem = None
    except PhotoError as err:
        if str(err) == UNREADABLE:  # nothing to preview
            st.error(str(err))
            return None, None
        lab, face, problem = None, None, err  # readable photo, but no usable skin
    st.image(preview_with_box(data, face), caption=FACE_FOUND if face else NO_FACE,
             use_container_width=True)
    if problem:
        st.error(str(problem))
        return None, None
    skin = shade_from_lab(lab)
    swatch(skin, 70, title=PHOTO_TITLE, subtitle="Estimated from your photo")
    return skin, f"photo {skin['hex']}"


def show_result(source, source_name, target_shades, from_photo):
    """Result card: side-by-side swatches, confidence, alternatives, feedback."""
    result = match(source, target_shades)
    best, diff, label = result["best"], result["delta_e"], result["confidence"]
    if from_photo:
        label = cap_for_photo(label)  # R-PHOTO-01

    card = st.container(key="card_result")
    card.markdown(card_header("03", "Result", "Your translation"), unsafe_allow_html=True)
    with card:
        _result_body(result, best, diff, label, source, source_name, from_photo)


def _result_body(result, best, diff, label, source, source_name, from_photo):
    left, right = st.columns(2, gap="large")
    with left:
        if from_photo:
            swatch(source, 180, title=PHOTO_TITLE, subtitle="Estimated from your photo")
        else:
            swatch(source, 180, title="Your shade")
    with right:
        title = "Nearest available shade" if label == NO_MATCH else "Your match"
        swatch(best, 180, title=title)

    message = f"**{label}** · Color difference: {diff:.1f}"
    if label == CLOSE:
        st.success(message)
    elif label == GOOD:
        st.warning(message)
    else:
        st.error(f"{message}. This is the nearest shade this product offers.")
    if from_photo:
        st.info(f"Matched from a photo, so sample before buying. {PHOTO_TIP}")
    st.caption("Color difference: 0 means identical. Under 3 is hard to tell apart; over 6 looks clearly different.")

    st.divider()
    lighter_col, deeper_col = st.columns(2, gap="large")
    for col, heading, alt in (
        (lighter_col, "If this looks too dark, try:", result["lighter"]),
        (deeper_col, "If this looks too light, try:", result["deeper"]),
    ):
        with col:
            st.markdown(f"**{heading}**")
            if alt is None:
                st.caption(NONE_TEXT)
            else:
                swatch(alt, 90, note=f"Color difference: {alt['delta_e']:.1f}")

    picks = blush_section(source) + bronzer_section(source)
    feedback_buttons(source, source_name, best, diff, from_photo, picks)


def blush_section(skin):
    """Three ideal blush colors worked out from the skin color, each matched to the closest Fenty blush.
    Returns the picks shown, for the feedback questions."""
    depth, undertone, picks = suggest_blush(skin, get_blush())
    if picks.empty:
        return []
    st.divider()
    st.markdown("**Blush to pair with it**")
    st.caption(f"For {depth} skin with a {undertone} undertone: three ideal flushes worked out from your "
               "skin's lightness, pinkness and goldenness, each matched to the closest Fenty blush. "
               "Blush colors are approximate.")
    for col, (_, b) in zip(st.columns(3, gap="large"), picks.iterrows()):
        with col:
            note = f"Color difference: {b['delta_e']:.1f}"
            if b["description"]:
                note = f"{b['description'].capitalize()} · {note}"
            swatch({"label": b["shade"], "hex": b["hex"]}, 70, title=b["ideal"], ideal=b["ideal_lab"],
                   subtitle=f"{b['brand']} · {b['product']}", note=note)
    return [{"kind": b["ideal_kind"], "title": f"{b['ideal']} blush", "ideal": b["ideal_lab"], "product": b}
            for _, b in picks.iterrows()]


def bronzer_section(skin):
    """One ideal bronzer and one ideal contour color, each with the closest Fenty shades (2 each; 1 bronzer
    for skin lighter than Fenty's whole bronzer range). Returns the picks shown, for the feedback questions."""
    products = get_bronzers()
    bronzer_ideal, bronzers = suggest_bronzer(skin, products)
    contour_ideal, contours = suggest_contour(skin, products)
    picks = ([("Bronzer", bronzer_ideal, b) for _, b in bronzers.iterrows()]
             + [("Contour", contour_ideal, c) for _, c in contours.iterrows()])
    if not picks:
        return []
    st.divider()
    st.markdown("**Bronzer & contour**")
    st.caption(
        "Your ideal bronzer is a shade or two deeper than your skin and a little more golden; your ideal "
        "contour is deeper still and cooler, like a natural shadow. Each shows the closest Fenty shades. "
        "Colors are approximate."
    )
    if not bronzers.empty and (skin["L"] - bronzers["L"]).max() > MAX_GAP:
        st.caption("Fenty's lightest bronzer is still quite deep for your skin: apply a sheer layer.")
    for col, (kind, ideal, p) in zip(st.columns(4, gap="medium"), picks):
        with col:
            note = f"Color difference: {p['delta_e']:.1f}"
            swatch({"label": p["shade"], "hex": p["hex"]}, 70, title=kind, ideal=ideal,
                   subtitle=f"{p['brand']} · {p['product']}", note=note)
    return [{"kind": kind.lower(), "title": kind, "ideal": ideal, "product": p} for kind, ideal, p in picks]


def feedback_buttons(skin, source_name, best, diff, from_photo, picks):
    """'Did this match?' 👍 / 👎 for the whole result: the foundation match and every blush, bronzer and
    contour pick. 👍 logs them all as right. 👎 asks what was off, item by item, then logs that.
    Either way the foundation match gets exactly one row in feedback.csv, and each pick one review in
    cheek_feedback.csv (used to tune the pixel math, tuning.py). One vote per match per visit."""
    st.divider()
    st.markdown("**Did this match?**")
    st.caption("Your foundation match, plus the blush, bronzer and contour picks above.")
    target_name = describe(best)
    voted = st.session_state.setdefault("voted", {})
    pair = (source_name, target_name)
    if pair in voted:
        if voted[pair] == "yes":
            st.caption("You said 👍 for this match. Thanks!")
        else:
            st.caption("You said 👎 for this match. Thanks, we noted what was off.")
    elif st.session_state.get("fb_open") == pair:
        _what_was_off(skin, source_name, best, diff, picks, pair)
    else:
        yes_col, no_col, _ = st.columns([1, 1, 5])
        if yes_col.button("👍 Yes", key="fb_yes"):
            _save_vote(skin, source_name, best, diff, picks, {}, pair, "yes")
            st.caption("Thanks, your answer was logged.")
        if no_col.button("👎 No", key="fb_no"):
            st.session_state["fb_open"] = pair  # show "What was off?" next
            st.rerun()
    # Counted after logging, so a click shows up right away.
    yes, total = votes(target_name, None if from_photo else source_name)
    st.markdown(f'<div class="votes">{escape(votes_text(yes, total, from_photo))}</div>',
                unsafe_allow_html=True)
    st.caption(f"Matches logged so far: {count_feedback()}")


def _what_was_off(skin, source_name, best, diff, picks, pair):
    """After 👎: one multi-select per item (foundation match + each pick); blank means it looked fine."""
    form_id = abs(hash(pair))  # fresh choices for each match
    items = [("foundation", f"Foundation match: {best['label']}")]
    items += [(i, f"{p['title']}: {p['product']['shade']}") for i, p in enumerate(picks)]
    with st.form("fb_form"):
        st.markdown("**What was off?** Choose everything that applies. Leave an item blank if it looked fine.")
        chosen = {item: st.multiselect(label.replace("$", "\\$"), PROBLEMS, key=f"fb_off_{item}_{form_id}",
                                       placeholder="Looked fine")
                  for item, label in items}
        sent = st.form_submit_button("Send")
    if not sent:
        return
    labels = dict(items)
    clash = next(((item, pair_) for item, problems in chosen.items() if (pair_ := conflict(problems))), None)
    if not any(chosen.values()):
        st.error("Choose at least one thing that was off.")
    elif clash:
        item, (a, b) = clash
        st.error(f"{labels[item]}: choose either \"{a}\" or \"{b}\", not both.")
    else:
        _save_vote(skin, source_name, best, diff, picks, chosen, pair, "no")
        st.session_state.pop("fb_open", None)
        st.rerun()


def _save_vote(skin, source_name, best, diff, picks, chosen, pair, thumb):
    """Log one vote: one feedback.csv row for the foundation match, one review per pick.
    chosen: {item: [problems]}; items with no problems count as right."""
    foundation = chosen.get("foundation", [])
    log_feedback(source_name, describe(best), diff, "no" if foundation else "yes",
                 answer_text(foundation) if foundation else "")
    for i, p in enumerate(picks):
        log_review(p["kind"], skin, p["ideal"], p["product"], chosen.get(i, []))
    st.session_state["voted"][pair] = thumb
    try:
        maybe_tune()  # re-fits only once enough new reviews are waiting
    except Exception:  # a failed tune must never break the page; the old numbers stay
        logging.getLogger(__name__).warning("Tuning failed; keeping the current numbers.", exc_info=True)


# ---------- Page ----------
st.markdown(HERO, unsafe_allow_html=True)
st.caption("Find the shade you already wear in another brand. Results are ranked by color difference only.")

source_col, target_col = st.columns(2, gap="medium")
with source_col.container(key="card_src"):
    st.markdown(card_header("01", "Source", "Your foundation"), unsafe_allow_html=True)
    mode = st.radio(
        "Start from", [PICK_MODE, PHOTO_MODE], horizontal=True,
        key="src_mode", label_visibility="collapsed",
    )
    from_photo = mode == PHOTO_MODE
    source, source_name = photo_source() if from_photo else pick_source()
with target_col.container(key="card_tgt"):
    st.markdown(card_header("02", "Target", "Translate to"), unsafe_allow_html=True)
    tgt_brand, tgt_product = product_picker("tgt")

# Nothing is shown until both the source and the target product are chosen.
if source is not None and tgt_product is not None:
    show_result(source, source_name, shades_in(tgt_brand, tgt_product), from_photo)
else:
    st.caption("Choose your shade (or add a photo) and a product to translate to.")

st.divider()
st.caption(FOOTER)
