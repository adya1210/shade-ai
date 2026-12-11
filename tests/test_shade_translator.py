"""Tests from PROMPT.md Expectations. Run: python -m pytest -v"""
import csv
import io
import math
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import streamlit as st
from PIL import Image
from skimage.color import deltaE_ciede2000, rgb2lab
from streamlit.testing.v1 import AppTest

from shade_translator.data import EXCLUDED_PRODUCTS, build_label, load_shades
from shade_translator.feedback import COLUMNS, FEEDBACK_PATH, count_feedback, describe, log_feedback
from shade_translator.matcher import CLOSE, GOOD, NO_MATCH, match
from shade_translator import photo
from shade_translator.photo import (NO_SKIN, PHOTO_TIP, UNREADABLE, PhotoError, cap_for_photo,
                                    center_box, photo_shade, preview_with_box, read_skin, skin_lab)

TIERS = {CLOSE, GOOD, NO_MATCH}
# Exact on-screen text required by docs/PROMPT.md.
FOOTER = ("Shade data: The Pudding / Sephora & Ulta swatches (2021). "
          "Swatch colors are approximate. Sample before buying.")
NONE_TEXT = "None in this product."
FENTY = ("FENTY BEAUTY by Rihanna", "Pro Filt'r Soft Matte Longwear Foundation")
CLINIQUE_EB = ("Clinique", "Even Better Makeup Broad Spectrum SPF 15")


@pytest.fixture(scope="module")
def shades():
    return load_shades()


@pytest.fixture(autouse=True)
def default_tuning(monkeypatch, tmp_path):
    """Every test starts from the default pixel-math numbers, with its own empty review log,
    and never touches the real tuning.json / cheek_feedback.csv."""
    from shade_translator import tuning
    monkeypatch.setattr(tuning, "TUNING_PATH", tmp_path / "tuning.json")
    monkeypatch.setattr(tuning, "REVIEWS_PATH", tmp_path / "cheek_feedback.csv")


def product(df, brand, name):
    """All shades of one product."""
    return df[(df["brand"] == brand) & (df["product"] == name)]


def shade(df, brand, name, label):
    """One shade row, looked up by brand, product and label."""
    rows = product(df, brand, name)
    return rows[rows["label"] == label].iloc[0]


# ---------- Positive tests ----------

def test_TC_MATCH_01_same_product_returns_same_shade(shades):
    """Every shade translated into its own product comes back with ΔE = 0."""
    hex_counts = shades.groupby(["brand", "product", "hex"])["hex"].transform("size")
    for shade_id, src in shades.iterrows():
        result = match(src, product(shades, src["brand"], src["product"]))
        assert result["delta_e"] == pytest.approx(0, abs=1e-9)
        assert result["best"]["hex"] == src["hex"]
        if hex_counts[shade_id] == 1:  # unique color in its product -> the very same shade
            assert result["best"].name == shade_id
            assert result["best"]["label"] == src["label"]

    # Named example: Fenty Soft Matte 300 into its own product.
    src = shade(shades, *FENTY, "300")
    result = match(src, product(shades, *FENTY))
    assert result["best"].name == src.name and result["delta_e"] == 0


def test_TC_MATCH_02_fenty_300_to_clinique_even_better(shades):
    """Fenty 300 -> Clinique Even Better SPF 15 gives ΔE < 6 and a confidence label."""
    target = product(shades, *CLINIQUE_EB)
    result = match(shade(shades, *FENTY, "300"), target)
    assert result["delta_e"] < 6
    assert result["confidence"] in TIERS
    assert result["best"].name in target.index  # R-DATA-01: a real shade from the CSV


def test_TC_ALT_01_lighter_and_deeper_alternatives(shades):
    """Lighter alt has higher L*, deeper alt has lower L*, or None when none exists."""
    targets = [g for _, g in shades.groupby(["brand", "product"])]
    # 20 source shades spread evenly from lightest to deepest.
    by_lightness = shades.sort_values("L")
    sources = [by_lightness.iloc[round(i * (len(by_lightness) - 1) / 19)] for i in range(20)]

    for src in sources:
        for target in targets:
            r = match(src, target)
            best_L = r["best"]["L"]
            lighter_pool = target[target["L"] > best_L]
            deeper_pool = target[target["L"] < best_L]

            if lighter_pool.empty:
                assert r["lighter"] is None
            else:
                assert r["lighter"]["L"] > best_L
                # Chosen rule: the closest color to the user's shade among lighter ones.
                assert r["lighter"]["delta_e"] == pytest.approx(match(src, lighter_pool)["delta_e"])

            if deeper_pool.empty:
                assert r["deeper"] is None
            else:
                assert r["deeper"]["L"] < best_L
                assert r["deeper"]["delta_e"] == pytest.approx(match(src, deeper_pool)["delta_e"])

    # Single-shade product: no lighter or deeper alternative.
    bb = product(shades, "Clinique", "Age Defense BB Cream Broad Spectrum SPF 30")
    r = match(bb.iloc[0], bb)
    assert len(bb) == 1 and r["lighter"] is None and r["deeper"] is None

    # Lightest shade in its own product: no lighter alternative, but a deeper one.
    fenty = product(shades, *FENTY)
    r = match(fenty.loc[fenty["L"].idxmax()], fenty)
    assert r["lighter"] is None and r["deeper"] is not None


# ---------- Red-team / edge-case tests ----------

def test_RT_NOMATCH_01_deepest_shade_into_lightest_range(shades):
    """Deepest shade -> product with the lightest deepest shade says 'No close match'."""
    # The broken product is gone, so the target moves to the next qualifying product.
    present = set(zip(shades["brand"], shades["product"]))
    assert not present & set(EXCLUDED_PRODUCTS)

    src = shades.loc[shades["L"].idxmin()]
    brand, name = shades.groupby(["brand", "product"])["L"].min().idxmax()
    assert (brand, name) == ("Bobbi Brown", "Sheer Finish Pressed Setting Powder")

    target = product(shades, brand, name)
    result = match(src, target)
    assert result["delta_e"] > 6
    assert result["confidence"] == NO_MATCH
    assert result["confidence"] != CLOSE
    assert result["best"].name in target.index  # the nearest shade is still returned


def test_RT_LABEL_01_label_never_nan(shades):
    """A row missing name and specific still gets a readable label; no label shows 'nan'."""
    nan = float("nan")
    synthetic = pd.Series({
        "name": nan,
        "specific": nan,
        "description": "355N (medium skin with a neutral golden undertone)  selected",
    })
    assert build_label(synthetic) == "355N (medium skin with a neutral golden undertone)"
    assert build_label(pd.Series({"name": "Oat", "specific": nan, "description": "x"})) == "Oat"
    assert build_label(pd.Series({"name": nan, "specific": "300", "description": "x"})) == "300"
    assert build_label(pd.Series({"name": "Deep   N", "specific": "87", "description": "x"})) == "87 Deep N"

    # Every real label is non-empty and never contains "nan".
    assert (shades["label"].str.len() > 0).all()
    assert not shades["label"].str.contains(r"\bnan\b", case=False).any()
    assert not any(isinstance(v, float) and math.isnan(v) for v in shades["label"])


# ---------- UI tests (Streamlit AppTest: runs app.py headless) ----------

def run_app():
    return AppTest.from_file("../app.py", default_timeout=60).run()


def choose(at, **picks):
    """Set dropdowns in order, re-running the app after each pick."""
    for key, value in picks.items():
        at.selectbox(key=key).set_value(value).run()
    return at


def page_text(at):
    """All visible text on the page (titles, markdown, captions, alerts)."""
    groups = (at.title, at.subheader, at.markdown, at.caption, at.success, at.warning, at.error, at.info)
    return "\n".join(str(el.value) for group in groups for el in group)


def result_shown(at):
    """A result card is on the page (a friendly photo error is not a result)."""
    return "Color difference:" in page_text(at) or "Did this match?" in page_text(at)


def assert_clean_page(at):
    """No crash, footer always visible, no jargon or 'nan' on screen."""
    text = page_text(at)
    assert not at.exception
    assert FOOTER in text  # R-SRC-01
    assert "ΔE" not in text and "CIEDE2000" not in text
    assert not any(w.lower() == "nan" for w in text.replace("·", " ").split())


def shade_id(shades, brand, name, label):
    return int(shade(shades, brand, name, label).name)


def test_RT_EMPTY_01_nothing_until_both_chosen():
    """No result and no crash on partial input; the result appears only when both are chosen."""
    shades = load_shades()
    fenty_300 = shade_id(shades, *FENTY, "300")

    at = run_app()
    assert_clean_page(at)
    assert not result_shown(at)

    partial_steps = [
        {"src_brand": FENTY[0]},
        {"src_product": FENTY[1]},
        {"src_shade": fenty_300},          # source done, no target yet
        {"tgt_brand": CLINIQUE_EB[0]},     # target brand but no product
    ]
    for step in partial_steps:
        choose(at, **step)
        assert_clean_page(at)
        assert not result_shown(at)

    choose(at, tgt_product=CLINIQUE_EB[1])
    assert_clean_page(at)
    assert result_shown(at)

    # Changing the source brand clears its product and shade: back to no result, no crash.
    choose(at, src_brand="MAC")
    assert at.selectbox(key="src_product").value is None
    assert at.selectbox(key="src_shade").value is None
    assert_clean_page(at)
    assert not result_shown(at)


def test_TC_MATCH_02_ui_result_card():
    """R-UX-01 / R-CONF-01 on screen: side-by-side swatches with names, label, alternatives."""
    shades = load_shades()
    at = choose(
        run_app(),
        src_brand=FENTY[0], src_product=FENTY[1], src_shade=shade_id(shades, *FENTY, "300"),
        tgt_brand=CLINIQUE_EB[0], tgt_product=CLINIQUE_EB[1],
    )
    assert_clean_page(at)
    text = page_text(at)

    # Both swatches with their shade names, in two side-by-side columns.
    assert "#E5A778" in text and "300" in text
    assert "#DDA477" in text and "WN 48 Oat" in text
    assert "Your shade" in text and "Your match" in text
    # Confidence label in plain English, with the color difference.
    assert at.success and "Close match" in at.success[0].value
    assert "Color difference: 1.6" in at.success[0].value
    # Alternatives with the requested headings and their own color difference.
    assert "If this looks too dark, try:" in text and "If this looks too light, try:" in text
    assert "WN 54 Honey Wheat" in text and "Color difference: 2.4" in text
    assert "WN 80 Tawnied Beige" in text and "Color difference: 3.6" in text


def test_RT_NOMATCH_01_ui_shows_no_close_match():
    """Deepest shade into the lightest range shows 'No close match', never 'Close match'."""
    shades = load_shades()
    deepest = shades.loc[shades["L"].idxmin()]
    at = choose(
        run_app(),
        src_brand=deepest["brand"], src_product=deepest["product"], src_shade=int(deepest.name),
        tgt_brand="Bobbi Brown", tgt_product="Sheer Finish Pressed Setting Powder",
    )
    assert_clean_page(at)
    text = page_text(at)
    assert at.error and "No close match in this product" in at.error[0].value
    assert not at.success  # no false "Close match"
    assert "Nearest available shade" in text and "Warm Natural" in text


def test_TC_ALT_01_ui_none_in_this_product():
    """A single-shade target product shows 'None in this product.' for both alternatives."""
    at = choose(
        run_app(),
        src_brand=FENTY[0], src_product=FENTY[1],
        src_shade=shade_id(load_shades(), *FENTY, "300"),
        tgt_brand="Clinique", tgt_product="Age Defense BB Cream Broad Spectrum SPF 30",
    )
    assert_clean_page(at)
    assert [c.value for c in at.caption].count(NONE_TEXT) == 2


def test_RT_LABEL_01_ui_dropdown_labels():
    """Shade dropdown shows readable names, light to deep, never 'nan'."""
    at = choose(run_app(), src_brand=FENTY[0], src_product=FENTY[1])
    options = at.selectbox(key="src_shade").options
    assert len(options) == 50 and "300" in options
    assert all(o.strip() and "nan" not in o.lower().split() for o in options)


# ---------- Feedback log ----------

@pytest.fixture
def restore_feedback():
    """Let a test write to feedback.csv, then put the file back exactly as it was."""
    original = FEEDBACK_PATH.read_bytes() if FEEDBACK_PATH.exists() else None
    yield
    if original is None:
        FEEDBACK_PATH.unlink(missing_ok=True)
    else:
        FEEDBACK_PATH.write_bytes(original)


def last_feedback_row():
    with FEEDBACK_PATH.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))[-1]


def test_TC_FB_01_one_click_one_row(restore_feedback, tmp_path):
    """One 👍 click adds exactly one row to feedback.csv; the count on screen updates."""
    # Unit level: one call = one row, header written once.
    log_path = tmp_path / "feedback.csv"
    log_feedback("a", "b", 1.234, "yes", path=log_path)
    log_feedback("a", "b", 1.234, "no", path=log_path)
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert lines[0] == ",".join(COLUMNS) and len(lines) == 3
    assert count_feedback(log_path) == 2

    # App level: click the real 👍 button.
    shades = load_shades()
    at = choose(
        run_app(),
        src_brand=FENTY[0], src_product=FENTY[1], src_shade=shade_id(shades, *FENTY, "300"),
        tgt_brand=CLINIQUE_EB[0], tgt_product=CLINIQUE_EB[1],
    )
    before = count_feedback()
    assert f"Matches logged so far: {before}" in page_text(at)

    at.button(key="fb_yes").click().run()
    assert count_feedback() == before + 1
    row = last_feedback_row()
    assert row["answer"] == "yes"
    assert row["source_shade"] == f"{FENTY[0]} | {FENTY[1]} | 300"
    assert row["target_shade"] == f"{CLINIQUE_EB[0]} | {CLINIQUE_EB[1]} | WN 48 Oat"
    assert row["delta_e"] == "1.59" and row["problems"] == ""
    datetime.fromisoformat(row["timestamp"])
    assert f"Matches logged so far: {before + 1}" in page_text(at)
    assert_clean_page(at)

    # A later re-run without a click writes nothing more.
    at.run()
    assert count_feedback() == before + 1

    # One vote per match per visit: the buttons are gone for this match.
    assert not [b for b in at.button if b.key in ("fb_yes", "fb_no")]
    assert "You said 👍 for this match" in page_text(at)

    # A different match can be voted on: 👎 asks what was off first, then writes exactly one row.
    choose(at, tgt_brand=FENTY[0], tgt_product=FENTY[1])
    at.button(key="fb_no").click().run()
    assert_clean_page(at)
    assert "What was off?" in page_text(at) and count_feedback() == before + 1  # nothing logged yet
    foundation = next(m for m in at.multiselect if m.key.startswith("fb_off_foundation_"))
    foundation.set_value(["Too dark", "Too pink"])
    at.button[[b.label for b in at.button].index("Send")].click().run()
    assert_clean_page(at)
    assert count_feedback() == before + 2
    row = last_feedback_row()
    assert row["answer"] == "no" and row["problems"] == "Too dark; Too pink"
    assert "You said 👎 for this match" in page_text(at)


# ---------- Photo input (Step 5b) ----------

PHOTO_MODE = "Use a photo of my skin"
PROJECT = Path(__file__).resolve().parent.parent
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".heif", ".tif", ".tiff"}
IMAGE_MAGIC = (b"\x89PNG", b"\xff\xd8\xff", b"GIF8", b"II*\x00", b"MM\x00*")


def image_bytes(hex_code, size=200, border=0, border_hex="#000000", fmt="PNG"):
    """A solid-color test image (optionally framed by a border), built in memory only."""
    img = Image.new("RGB", (size, size), border_hex if border else hex_code)
    if border:
        inner = size - 2 * border
        img.paste(Image.new("RGB", (inner, inner), hex_code), (border, border))
    buf = io.BytesIO()
    img.save(buf, format=fmt, **({"quality": 90} if fmt == "JPEG" else {}))
    return buf.getvalue()


def color_diff(lab1, lab2):
    return float(deltaE_ciede2000(np.asarray(lab1, dtype=float), np.asarray(lab2, dtype=float)))


def lab_of(row):
    return row[["L", "a", "b"]].to_numpy(dtype=float)


def run_with_photo(monkeypatch, image, target=CLINIQUE_EB):
    """Photo mode in the real app. AppTest can't upload files, so st.file_uploader is
    replaced by a stand-in that hands the app in-memory bytes; the rest is real app code."""
    class Upload(io.BytesIO):
        name = "photo.png"

    monkeypatch.setattr(st, "file_uploader", lambda *args, **kwargs: Upload(image))
    at = run_app()
    at.radio(key="src_mode").set_value(PHOTO_MODE).run()
    return choose(at, tgt_brand=target[0], tgt_product=target[1])


def test_TC_PHOTO_01_solid_color_photo_matches_like_the_shade(shades):
    """A solid image of a shade's hex is read back within ΔE 1 and matches like that shade."""
    # The photo filter keeps L* 10-95. Leave 1 unit of margin: JPEG rounding can push a
    # solid color at L* 94.94 (Maybelline "Fair Ivory") just past 95 (see TRACE, Step 5b).
    in_range = shades[shades["L"] <= 94]
    picks = [
        shade(shades, *FENTY, "300"),
        shades.loc[shades["L"].idxmin()],      # deepest shade
        in_range.loc[in_range["L"].idxmax()],  # lightest shade, with margin
    ]
    targets = [g for _, g in shades.groupby(["brand", "product"])]
    for src in picks:
        for fmt in ("PNG", "JPEG"):
            assert color_diff(skin_lab(image_bytes(src["hex"], fmt=fmt)), lab_of(src)) < 1
        skin = photo_shade(image_bytes(src["hex"]))
        assert skin["hex"] == src["hex"]
        for target in targets:  # same best match as picking the shade, in all 149 products
            assert match(skin, target)["best"].name == match(src, target)["best"].name


def test_RT_PHOTO_01_dark_border_is_ignored(shades):
    """The same color framed by a dark border is still read within ΔE 2."""
    for src in (shade(shades, *FENTY, "300"), shades.loc[shades["L"].idxmin()]):
        # Black border filling 61% of the center crop: removed by the L* < 10 filter.
        black = image_bytes(src["hex"], border=75, border_hex="#000000")
        assert color_diff(skin_lab(black), lab_of(src)) < 2
        # Without that filter the border would win (proves the filter is doing the work).
        center = np.asarray(Image.open(io.BytesIO(black)).convert("RGB"), dtype=float)[60:140, 60:140] / 255
        assert color_diff(np.median(rgb2lab(center).reshape(-1, 3), axis=0), lab_of(src)) > 6
        # Dark-brown border (L* 12, survives the filter) filling 44%: the median ignores it.
        brown = image_bytes(src["hex"], border=70, border_hex="#2B1D14")
        assert color_diff(skin_lab(brown), lab_of(src)) < 2


def test_RT_PHOTO_02_bad_file_friendly_error(monkeypatch):
    """Corrupt or non-image files give a friendly message, never a crash."""
    jpeg = image_bytes("#E5A778", fmt="JPEG")
    bad_files = {
        "text file": b"this is not an image",
        "empty file": b"",
        "truncated PNG": image_bytes("#E5A778")[:60],
        "truncated JPEG": jpeg[: len(jpeg) // 2],
        "PNG header + junk": b"\x89PNG\r\n\x1a\n" + b"\x00" * 100,
    }
    for data in bad_files.values():
        with pytest.raises(PhotoError) as err:
            skin_lab(data)
        assert str(err.value) == UNREADABLE
    with pytest.raises(PhotoError) as err:
        skin_lab(image_bytes("#000000"))  # readable, but every pixel is too dark
    assert str(err.value) == NO_SKIN

    # In the app: a friendly error, no crash, no result, footer still there.
    for data in (b"this is not an image", image_bytes("#E5A778")[:60], image_bytes("#000000")):
        at = run_with_photo(monkeypatch, data)
        assert_clean_page(at)
        assert at.error and at.error[0].value in (UNREADABLE, NO_SKIN)
        assert not result_shown(at)

    # Photo mode with no photo yet (real uploader): no result, no crash.
    monkeypatch.undo()
    at = run_app()
    at.radio(key="src_mode").set_value(PHOTO_MODE).run()
    choose(at, tgt_brand=CLINIQUE_EB[0], tgt_product=CLINIQUE_EB[1])
    assert_clean_page(at)
    assert not result_shown(at)


def test_RT_PHOTO_04_not_skin_is_refused(monkeypatch):
    """A photo whose color is nothing like real skin gets a friendly 'doesn't look like skin' error,
    never a match; real skin colors (from real photos in the log) still work."""
    from shade_translator.photo import NOT_SKIN, SKIN_MAX_DIFF, looks_like_skin
    from shade_translator.matcher import hex_to_lab
    for hex_code in ("#3060C0", "#40A050", "#8040A0", "#909090", "#E0C040", "#C03030"):  # blue ... red
        assert not looks_like_skin(hex_to_lab([hex_code])[0])
        with pytest.raises(PhotoError) as err:
            skin_lab(image_bytes(hex_code))
        assert str(err.value) == NOT_SKIN
    for hex_code in ("#C58872", "#E3A688", "#9E6C58", "#BE8874", "#E5A778"):  # colors read from real photos
        assert looks_like_skin(hex_to_lab([hex_code])[0])
        skin_lab(image_bytes(hex_code))  # no error
    assert SKIN_MAX_DIFF > 1.6  # real photos so far land within 1.6 of a shade
    # In the app: the error, the photo preview, no result, footer still there.
    at = run_with_photo(monkeypatch, image_bytes("#3060C0"))
    assert_clean_page(at)
    assert at.error and at.error[0].value == NOT_SKIN
    assert not result_shown(at)


def test_RT_PHOTO_03_photo_result_never_close_match(monkeypatch):
    """R-PHOTO-01: a photo result is capped at 'Good match, check in daylight' with the tip."""
    assert cap_for_photo(CLOSE) == GOOD
    assert cap_for_photo(GOOD) == GOOD and cap_for_photo(NO_MATCH) == NO_MATCH

    # Fenty 300 as a photo -> Clinique Even Better (a "Close match" at 1.6 when picked),
    # and into its own product (an exact color, 0.0).
    for target in (CLINIQUE_EB, FENTY):
        at = run_with_photo(monkeypatch, image_bytes("#E5A778"), target=target)
        assert_clean_page(at)
        text = page_text(at)
        assert result_shown(at)
        assert "Close match" not in text and not at.success
        assert at.warning and "Good match, check in daylight" in at.warning[0].value
        assert PHOTO_TIP in text
        assert "Your skin tone (from photo)" in text and "#E5A778" in text


def project_files():
    """{path: (size, mtime)} for the project folder, skipping caches and virtual envs."""
    venvs = [p.parent for p in PROJECT.rglob("pyvenv.cfg")]
    files = {}
    for p in PROJECT.rglob("*"):
        if not p.is_file() or any(v in p.parents for v in venvs):
            continue
        if {"__pycache__", ".pytest_cache"} & set(p.parts):
            continue
        stat = p.stat()
        files[p] = (stat.st_size, stat.st_mtime_ns)
    return files


def is_image(path):
    with path.open("rb") as f:
        head = f.read(8)
    return path.suffix.lower() in IMAGE_EXTS or head.startswith(IMAGE_MAGIC)


def test_RT_PRIV_01_photo_never_saved(monkeypatch, restore_feedback):
    """After a photo match and a 👍, no image file exists in the project folder."""
    before = project_files()
    photo = image_bytes("#E5A778", fmt="JPEG")
    at = run_with_photo(monkeypatch, photo)
    at.button(key="fb_yes").click().run()
    assert_clean_page(at)

    after = project_files()
    assert not [p for p in after if is_image(p)]  # no image file anywhere
    changed = {p for p in after if before.get(p) != after[p]}
    assert changed == {FEEDBACK_PATH}  # the feedback log is the only file written

    row = last_feedback_row()
    assert row["source_shade"] == f"photo {photo_shade(photo)['hex']}"  # "photo" + hex only
    assert row["answer"] == "yes"
    log = FEEDBACK_PATH.read_bytes()
    assert not any(magic in log for magic in IMAGE_MAGIC)


# ---------- Data-quality rule (Step 5c) ----------

def test_R_DATA_02_broken_white_swatches_removed(shades):
    """No near-white, colorless swatch remains; very fair shades that have color are kept."""
    chroma = np.hypot(shades["a"], shades["b"])
    assert not ((shades["L"] > 95) & (chroma < 3)).any()
    present = set(zip(shades["brand"], shades["product"]))
    assert not present & set(EXCLUDED_PRODUCTS)  # incl. Clinique Superbalanced Makeup

    def has(brand, name, label):
        rows = product(shades, brand, name)
        return (rows["label"] == label).any()

    # Broken examples are gone.
    assert not has("Maybelline", "Fit Me Dewy + Smooth Foundation", "Sandy Beige")
    assert not has("Laura Mercier", "Flawless Fusion Ultra-Longwear Foundation", "Honey")
    # Real very fair shades (L* > 95 but with color) stay.
    assert has("L'Oréal", "Infallible Fresh Wear 24HR Foundation", "Snow")
    assert has("Bobbi Brown", "Skin Long-Wear Fluid Powder Foundation SPF 20", "Porcelain")


# ---------- Photo preview box (Step 7) ----------

def two_tone(inside_hex, outside_hex, size=200):
    """In-memory PNG: one color inside the sampled box, another everywhere else."""
    img = Image.new("RGB", (size, size), outside_hex)
    left, top, right, bottom = center_box(size, size)
    img.paste(Image.new("RGB", (right - left, bottom - top), inside_hex), (left, top))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_TC_PHOTO_02_preview_box_marks_sampled_area(monkeypatch, shades):
    """With no face, the preview outlines exactly the center 40% that is sampled; tip text is updated."""
    assert PHOTO_TIP == "Face the camera in daylight: no filter, bare cheeks, hair off your face."

    # The box is the middle 40% of each side.
    assert center_box(200, 200) == (60, 60, 140, 140)
    assert center_box(1000, 500) == (300, 150, 700, 350)

    # Sampling follows the box: only what's inside it counts.
    skin = shade(shades, *FENTY, "300")
    blue = "#4A6FA5"  # mid-lightness, survives the L* filter
    assert color_diff(skin_lab(two_tone(skin["hex"], blue)), lab_of(skin)) < 0.01
    from shade_translator.photo import NOT_SKIN
    with pytest.raises(PhotoError) as err:  # blue in the box, skin outside: the blue is read, and refused
        skin_lab(two_tone(blue, skin["hex"]))
    assert str(err.value) == NOT_SKIN

    # Box drawn on the preview: white just inside the edge, black just outside, photo untouched elsewhere.
    # A 2000x1000 photo is shrunk to 640x320 for the preview; its box is then (192, 96, 448, 224).
    rgb = tuple(int(skin["hex"][i:i + 2], 16) for i in (1, 3, 5))
    for size, (x_in, x_out, mid_y) in (((200, 200), (60, 59, 100)), ((2000, 1000), (192, 191, 160))):
        preview = preview_with_box(_solid_png(skin["hex"], size))
        assert max(preview.size) == min(640, max(size))
        assert preview.getpixel((x_in, mid_y)) == (255, 255, 255)
        assert preview.getpixel((x_out, mid_y)) == (0, 0, 0)
        assert preview.getpixel((preview.size[0] // 2, preview.size[1] // 2)) == rgb
        assert preview.getpixel((0, 0)) == rgb

    # In the app: the preview appears for a readable photo (even one with no usable skin),
    # and not for a corrupt file.
    for data, previews in ((image_bytes(skin["hex"]), 1), (image_bytes("#000000"), 1), (b"not an image", 0)):
        at = run_with_photo(monkeypatch, data)
        assert_clean_page(at)
        assert len(at.get("imgs")) == previews
        assert PHOTO_TIP in page_text(at)


def _solid_png(hex_code, size):
    img = Image.new("RGB", size, hex_code)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------- Cheek detection (MediaPipe Face Landmarker) ----------

def test_TC_PHOTO_03_cheeks_sampled_when_face_found(monkeypatch, shades):
    """With a face, only the cheek mesh cells are sampled and highlighted; without one, the center box."""
    # The face model and mesh load, and a photo with no face falls back to the center box.
    assert photo._get_landmarker() is not None
    edges, triangles = photo.mesh()
    assert len(edges) > 2000 and len(triangles) > 800
    skin = shade(shades, *FENTY, "300")
    lab, face = read_skin(image_bytes(skin["hex"]))
    assert face is None and color_diff(lab, lab_of(skin)) < 1

    # Stand-in detector: two square cheek patches (two triangles each) away from the center.
    # The center is blue, the cheeks are skin: only the cheeks may count.
    size = 400
    img = Image.new("RGB", (size, size), "#4A6FA5")
    cheeks = []
    for x in (60, 280):
        a, b, c, d = (x, 60), (x + 60, 60), (x + 60, 120), (x, 120)
        cheeks.append([(a, b, c), (a, c, d)])
        img.paste(Image.new("RGB", (60, 60), skin["hex"]), (x, 60))
    points = [(size / 2, size / 2)] * 478
    points[0], points[1] = (0.0, 0.0), (float(size), float(size))  # face frame = whole image
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    monkeypatch.setattr(photo, "find_face", lambda _img: photo.Face(points, cheeks))

    lab, face = read_skin(buf.getvalue())
    assert face.cheeks == cheeks
    assert color_diff(lab, lab_of(skin)) < 1.5  # edge pixels of the patch may blend in slightly

    # The preview lights up the cheek cells (whiter than the skin) and draws no center box.
    preview = preview_with_box(buf.getvalue(), face)
    k = preview.width / size
    rgb = tuple(int(skin["hex"][i:i + 2], 16) for i in (1, 3, 5))
    lit = preview.getpixel((int(75 * k), int(100 * k)))
    assert all(l >= c for l, c in zip(lit, rgb)) and lit != rgb
    left, top, _, _ = center_box(*preview.size)
    assert preview.getpixel((left, int(size * 0.75 * k))) != (255, 255, 255)


# ---------- Blush suggestions ----------

def _test_blushes():
    """Made-up rows for testing the math (not real products)."""
    from shade_translator.blush import COLUMNS
    from shade_translator.matcher import hex_to_lab
    rows = [("Soft Pink", "#F2A0A8"), ("Peachy", "#F0A080"), ("Rosy", "#D47D85"), ("Coral Pop", "#EB6A60"),
            ("Berry", "#B04870"), ("Brick", "#9A5040"), ("Plum", "#7A2840"), ("Mauve", "#AD6D74")]
    df = pd.DataFrame([{"brand": "Test Brand", "product": "Test Blush", "shade": s, "description": "",
                        "family": "", "intensity": "", "hex": h} for s, h in rows])[COLUMNS]
    lab = hex_to_lab(df["hex"])
    df["L"], df["a"], df["b"] = lab[:, 0], lab[:, 1], lab[:, 2]
    return df


def test_TC_BLUSH_01_three_ideal_blushes_from_pixel_math():
    """Three ideal colors, each deeper, pinker and less golden than the last; each matched to a different
    blush, the closest one left. Warm skin gets more golden ideals than cool skin of the same depth."""
    from shade_translator.blush import ideal_blushes, load_blush, skin_profile, suggest_blush
    from shade_translator.matcher import closest
    blushes = _test_blushes()
    fair_cool = pd.Series({"L": 85.0, "a": 12.0, "b": 12.0})   # hue 45°
    deep_warm = pd.Series({"L": 35.0, "a": 8.0, "b": 25.0})    # hue ~72°
    assert skin_profile(fair_cool) == ("fair", "cool")
    assert skin_profile(deep_warm) == ("deep", "warm")

    for skin in (fair_cool, deep_warm):
        ideals = [lab for _, lab in ideal_blushes(skin)]
        assert len(ideals) == 3
        for (l1, a1, b1), (l2, a2, b2) in zip(ideals, ideals[1:]):
            assert l2 < l1 and a2 > a1 and b2 < b1
        assert all(L < skin["L"] and a > skin["a"] for L, a, _ in ideals)  # deeper and pinker than skin
        _, _, picks = suggest_blush(skin, blushes)
        assert list(picks["ideal"]) == ["Soft flush", "Everyday", "Bold"]
        assert picks["shade"].is_unique and set(picks["shade"]) <= set(blushes["shade"])
        left = blushes
        for _, pick in picks.iterrows():  # each is the closest of the shades not used yet
            assert closest(pick["ideal_lab"], left).iloc[0]["shade"] == pick["shade"]
            left = left[left["shade"] != pick["shade"]]
    warm = pd.Series({"L": 60.0, "a": 12.0, "b": 35.0})
    cool = pd.Series({"L": 60.0, "a": 12.0, "b": 10.0})
    for (_, w), (_, c) in zip(ideal_blushes(warm), ideal_blushes(cool)):
        assert w[2] > c[2]
    # The real Fenty list gives 3 different shades for every skin color in the dataset.
    real = load_blush()
    assert len(real) >= 3
    for _, skin in load_shades().sample(200, random_state=0).iterrows():
        picks = suggest_blush(skin, real)[2]
        assert len(picks) == 3 and picks["shade"].is_unique
    # Fewer than 3 blushes: as many as there are. No blush data: no suggestions, no crash.
    assert len(suggest_blush(fair_cool, blushes.head(2))[2]) == 2
    assert suggest_blush(fair_cool, blushes.iloc[0:0])[2].empty


def test_RT_BLUSH_01_app_shows_blush_only_with_data(monkeypatch, shades):
    """The result card shows a blush section when there is blush data, and none without."""
    from shade_translator import blush
    for data, shown in ((_test_blushes(), True), (pd.DataFrame(columns=blush.COLUMNS), False)):
        monkeypatch.setattr(blush, "load_blush", lambda path=None, d=data: d)
        st.cache_data.clear()  # the app caches the blush list
        at = choose(run_app(), src_brand=FENTY[0], src_product=FENTY[1],
                    src_shade=shade_id(shades, *FENTY, "300"),
                    tgt_brand=CLINIQUE_EB[0], tgt_product=CLINIQUE_EB[1])
        assert_clean_page(at)
        assert result_shown(at)
        assert ("Blush to pair with it" in page_text(at)) == shown


# ---------- Bronzer & contour ----------

def test_TC_BRONZE_01_ideal_bronzer_and_contour_from_pixel_math(shades):
    """One ideal bronzer (deeper, more golden) and one ideal contour (deeper still, cooler),
    each matched to the 2 closest Fenty shades of its kind."""
    from shade_translator.bronzer import (MAX_GAP, ideal_bronzer, ideal_contour, load_bronzers,
                                          suggest_bronzer, suggest_contour)
    from shade_translator.matcher import closest
    products = load_bronzers()
    for _, skin in shades.sample(300, random_state=0).iterrows():
        bL, ba, bb = ideal_bronzer(skin)
        cL, ca, cb = ideal_contour(skin)
        assert cL < bL < skin["L"] and bb > skin["b"]
        assert ca < ba and cb < bb  # contour is less pink and less golden than bronzer
        ideal, picks = suggest_contour(skin, products)
        assert len(picks) == 2 and set(picks["kind"]) == {"contour"} and picks["shade"].is_unique
        assert list(picks["shade"]) == list(closest(ideal, products[products["kind"] == "contour"], 2)["shade"])
        assert picks["delta_e"].is_monotonic_increasing
    # Bronzer, for every shade: 1-2 picks, deeper than the skin and never more than MAX_GAP deeper,
    # unless it is the single lightest bronzer (skin lighter than Fenty's whole bronzer range).
    bronzers = products[products["kind"] == "bronzer"]
    lightest = bronzers["L"].max()
    for _, skin in shades.iterrows():
        ideal, picks = suggest_bronzer(skin, products)
        assert 1 <= len(picks) <= 2 and set(picks["kind"]) == {"bronzer"} and picks["shade"].is_unique
        gaps = skin["L"] - picks["L"]
        if len(picks) == 1 and picks["L"].iloc[0] == lightest and not (0 < gaps.iloc[0] <= MAX_GAP):
            continue
        assert ((gaps > 0) & (gaps <= MAX_GAP)).all()
        fits = bronzers[(skin["L"] - bronzers["L"] > 0) & (skin["L"] - bronzers["L"] <= MAX_GAP)]
        assert list(picks["shade"]) == list(closest(ideal, fits, 2)["shade"])  # the closest that fit
    # Agrees with Fenty's one published label: Maple Glaze is "medium to medium-deep".
    for label in ("300", "385"):
        assert suggest_bronzer(shade(shades, *FENTY, label), products)[1].iloc[0]["shade"] == "Maple Glaze"
    # Lands in or next to Fenty's own contour chart at the ends of the range.
    assert suggest_contour(shade(shades, *FENTY, "498"), products)[1].iloc[0]["shade"] in {"Ebony", "Caviar"}
    assert "Soft Amber" in set(suggest_contour(shade(shades, *FENTY, "110"), products)[1]["shade"])
    # No data: nothing suggested, no crash.
    empty = products.iloc[0:0]
    assert suggest_bronzer(skin, empty)[1].empty and suggest_contour(skin, empty)[1].empty


def test_RT_BRONZE_01_app_shows_bronzer_and_contour(shades):
    st.cache_data.clear()  # an earlier test may have cached a stand-in blush list
    at = choose(run_app(), src_brand=FENTY[0], src_product=FENTY[1], src_shade=shade_id(shades, *FENTY, "300"),
                tgt_brand=CLINIQUE_EB[0], tgt_product=CLINIQUE_EB[1])
    assert_clean_page(at)
    text = page_text(at)
    assert "Bronzer & contour" in text and "Maple Glaze" in text and "Amber Suede" in text
    assert text.count("Your ideal color") == 3 + 4  # 3 blush columns + 2 bronzer + 2 contour


# ---------- Tuning the pixel math from reviews ----------

def _simulate_reviews(shades, products, n, want_shift=-12):
    """n bronzer reviews from simulated people who all want a bronzer want_shift L* from their skin
    (the default is -8). Each rates the top bronzer the app shows them at the current numbers."""
    from shade_translator import tuning
    from shade_translator.bronzer import suggest_bronzer
    for _, skin in shades.sample(n, replace=True, random_state=n).iterrows():
        ideal, picks = suggest_bronzer(skin, products)
        shown = picks.iloc[0]
        gap = shown["L"] - (skin["L"] + want_shift)
        answer = "Too light" if gap > 3 else "Too dark" if gap < -3 else "Just right"
        tuning.log_review("bronzer", skin, ideal, shown, answer)


def test_TC_TUNE_01_reviews_tune_the_math(shades):
    """Nothing changes before TUNE_EVERY new reviews; then the numbers move toward what reviewers
    asked for, at most MAX_STEP per tune, only for ideals with enough reviews; --undo goes back."""
    from shade_translator import tuning
    from shade_translator.bronzer import load_bronzers
    products = load_bronzers()
    start = tuning.load_state()["params"]
    assert start == tuning.DEFAULTS

    _simulate_reviews(shades, products, tuning.TUNE_EVERY - 1)
    assert tuning.maybe_tune() is None  # 999 reviews: not yet
    assert tuning.load_state()["params"] == start
    old, new = tuning.maybe_tune(dry_run=True, force=True)  # dry run changes nothing
    assert tuning.load_state()["params"] == start and new["bronzer"]["L"] < old["bronzer"]["L"]

    path = [start["bronzer"]["L"]]
    for _ in range(3):
        _simulate_reviews(shades, products, tuning.TUNE_EVERY - len(tuning.load_reviews())
                          + tuning.load_state()["reviews_used"])
        assert tuning.maybe_tune() is not None
        path.append(tuning.load_state()["params"]["bronzer"]["L"])
    # Reviewers wanted deeper bronzer: the bronzer depth moved deeper every tune, by at most MAX_STEP.
    assert all(later < earlier for earlier, later in zip(path, path[1:]))
    assert all(earlier - later <= tuning.MAX_STEP["shift"] + 1e-9 for earlier, later in zip(path, path[1:]))
    # No reviews for the other ideals: their numbers did not move.
    params = tuning.load_state()["params"]
    assert all(params[k] == tuning.DEFAULTS[k] for k in tuning.FORM if k != "bronzer")
    assert tuning.maybe_tune() is None  # the next tune waits for another TUNE_EVERY reviews

    assert tuning.undo() is not None
    assert tuning.load_state()["params"]["bronzer"]["L"] == path[-2]


def test_TC_TUNE_02_fit_math():
    """Each number is fitted by least squares to the wanted colors (shade shown, nudged as asked)."""
    from shade_translator import tuning
    rows = []
    for i in range(tuning.MIN_REVIEWS):
        skin_l = 50 + i
        # Shown contour shade is exactly skin L - 20 and "Just right": the fitted shift is -20.
        rows.append({"kind": "contour", "skin_L": skin_l, "skin_a": 10, "skin_b": 20,
                     "shade_L": skin_l - 20, "shade_a": 8, "shade_b": 12, "answer": "Just right"})
    reviews = pd.DataFrame(rows)
    new = tuning.fit(reviews, tuning.DEFAULTS)
    old = tuning.DEFAULTS["contour"]
    assert new["contour"]["L"] == pytest.approx(old["L"] + max(tuning.LEARNING_RATE * (-20 - old["L"]),
                                                               -tuning.MAX_STEP["shift"]))
    assert new["contour"]["a"] == pytest.approx(old["a"])  # 8 / 10 = 0.8 already
    assert new["contour"]["b"] == pytest.approx(old["b"])  # 12 / 20 = 0.6 already
    # "Too golden" moves the wanted b* down by NUDGE, so the fitted share of the skin's b* drops.
    nudged = tuning.fit(reviews.assign(answer="Too golden"), tuning.DEFAULTS)
    assert nudged["contour"]["b"] < old["b"]
    # Too few reviews: unchanged.
    assert tuning.fit(reviews.head(tuning.MIN_REVIEWS - 1), tuning.DEFAULTS) == tuning.DEFAULTS


def _off_boxes(at):
    """The 'What was off?' multi-selects, by item: fb_off_foundation, fb_off_0 (first blush), ..."""
    return {m.key.rsplit("_", 1)[0]: m for m in at.multiselect if m.key.startswith("fb_off_")}


def _send(at):
    at.button[[b.label for b in at.button].index("Send")].click().run()


def test_RT_TUNE_01_thumbs_feed_the_tuning(shades, restore_feedback):
    """👍 logs every blush/bronzer/contour pick as "Just right". 👎 asks what was off per item, several
    problems allowed; blank items count as right; nothing at all, or opposite problems, is refused."""
    from shade_translator import tuning
    st.cache_data.clear()
    src = dict(src_brand=FENTY[0], src_product=FENTY[1], src_shade=shade_id(shades, *FENTY, "300"))
    at = choose(run_app(), **src, tgt_brand=CLINIQUE_EB[0], tgt_product=CLINIQUE_EB[1])
    assert not [w for w in at.selectbox if w.key and w.key.startswith("rate_")]  # no per-pick dropdowns
    at.button(key="fb_yes").click().run()
    reviews = tuning.load_reviews()
    assert len(reviews) == 3 + 4 and set(reviews["answer"]) == {"Just right"}
    assert set(reviews["kind"]) == set(tuning.FORM)

    # 👎 on another match: the form has the foundation match plus all 7 picks.
    choose(at, tgt_brand=FENTY[0], tgt_product=FENTY[1])
    feedback_rows = count_feedback()
    at.button(key="fb_no").click().run()
    boxes = _off_boxes(at)
    assert len(boxes) == 1 + 7 and all(m.options == tuning.PROBLEMS for m in boxes.values())
    _send(at)  # nothing chosen
    assert at.error and "at least one" in at.error[0].value
    _off_boxes(at)["fb_off_4"].set_value(["Too light", "Too dark"])  # opposites
    _send(at)
    assert at.error and "not both" in at.error[0].value
    assert len(tuning.load_reviews()) == 7 and count_feedback() == feedback_rows  # nothing logged yet

    boxes = _off_boxes(at)
    boxes["fb_off_4"].set_value([])  # clear the opposites
    boxes["fb_off_3"].set_value(["Too dark", "Too golden"])  # the first bronzer (blush is 0-2)
    _send(at)
    assert_clean_page(at)
    new = tuning.load_reviews().iloc[7:]
    assert len(new) == 7
    assert list(new[new["kind"] == "bronzer"]["answer"])[0] == "Too dark; Too golden"
    assert (new["answer"] == "Just right").sum() == 6
    assert count_feedback() == feedback_rows + 1
    assert last_feedback_row()["answer"] == "yes"  # foundation left blank: it was right
    assert "You said 👎 for this match" in page_text(at)


def test_TC_TUNE_03_several_problems_in_one_answer():
    """An answer can hold several problems; the wanted color moves in all those directions at once."""
    from shade_translator import tuning
    assert tuning.answer_text([]) == "Just right"
    assert tuning.answer_text(["Too dark", "Too pink"]) == "Too dark; Too pink"
    assert tuning.direction("Too dark; Too pink") == (1, -1, 0)
    assert tuning.direction("Just right") == (0, 0, 0)
    assert tuning.is_valid("Too dark; Too golden") and tuning.is_valid("Just right")
    for bad in ("Too light; Too dark", "Too dark; Too dark", "Kinda off", "Just right; Too dark", "nan"):
        assert not tuning.is_valid(bad)
    assert tuning.conflict(["Too pink", "Not pink enough"]) == ("Too pink", "Not pink enough")
    with pytest.raises(ValueError):
        tuning.log_review("bronzer", {"L": 1, "a": 1, "b": 1}, (1, 1, 1),
                          {"shade": "x", "L": 1, "a": 1, "b": 1}, ["Too light", "Too dark"])
    row = pd.DataFrame([{"shade_L": 50.0, "shade_a": 10.0, "shade_b": 20.0, "answer": "Too dark; Too pink"}])
    assert list(tuning.wanted_colors(row)[0]) == [50 + tuning.NUDGE, 10 - tuning.NUDGE, 20]


def test_TC_FB_02_old_log_gets_problems_column(tmp_path):
    """A feedback.csv from before the problems column keeps every row; the column is added, blank."""
    log = tmp_path / "feedback.csv"
    log.write_text("timestamp,source_shade,target_shade,delta_e,answer\n2026-12-01T13:01:50,A,B,1.00,yes\n",
                   encoding="utf-8")
    log_feedback("C", "D", 2.0, "no", "Too dark", path=log)
    with log.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == COLUMNS
    assert [(r["source_shade"], r["answer"], r["problems"]) for r in rows] == [("A", "yes", ""), ("C", "no", "Too dark")]


# ---------- Community votes ----------

def test_TC_VOTES_01_votes_counted_per_pair(tmp_path):
    """Votes count only the exact source -> target pair; photo votes are counted per target shade."""
    from shade_translator.feedback import votes, votes_text
    log = tmp_path / "feedback.csv"
    assert votes("B", "A", path=log) == (0, 0)  # no file yet
    for src, tgt, ans in [("A", "B", "yes"), ("A", "B", "yes"), ("A", "B", "no"), ("A", "C", "no"),
                          ("Z", "B", "no"), ("photo #C58872", "B", "yes"), ("photo #AA7766", "B", "no")]:
        log_feedback(src, tgt, 1.0, ans, path=log)
    assert votes("B", "A", path=log) == (2, 3)
    assert votes("C", "A", path=log) == (0, 1)
    assert votes("B", None, path=log) == (1, 2)  # photo sources only
    assert votes_text(2, 3, False) == "2 of 3 people with your shade said this matched."
    assert votes_text(1, 1, True) == "1 of 1 person matched to this shade from a photo said it matched."
    assert "No votes yet" in votes_text(0, 0, False)


def test_RT_VOTES_01_click_updates_votes_on_screen(restore_feedback, shades):
    """After a 👍, the vote line for this pair counts it immediately."""
    from shade_translator.feedback import votes
    src = shade(shades, *FENTY, "300")
    at = choose(run_app(), src_brand=FENTY[0], src_product=FENTY[1], src_shade=int(src.name),
                tgt_brand=CLINIQUE_EB[0], tgt_product=CLINIQUE_EB[1])
    best = match(src, shades[(shades["brand"] == CLINIQUE_EB[0]) & (shades["product"] == CLINIQUE_EB[1])])["best"]
    yes, total = votes(describe(best), describe(src))
    at.button(key="fb_yes").click().run()
    assert_clean_page(at)
    assert f"{yes + 1} of {total + 1} " in page_text(at)
