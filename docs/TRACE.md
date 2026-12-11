# TRACE: Cross-Brand Shade Translator (VGP MVP)

Append-only project log. Each step gets one dated entry covering what was asked, what was built, what changed, and the test results. Past entries are never edited. Corrections go in a new entry.

---

## 2026-12-01 · Step 1: Plan

**Asked (verbatim):**
> Read PROMPT.md and follow it.

**Response:**
- **Architecture:** `allShades.csv` → `data.py` (load, clean, top-20 brands, label, dedupe, L\*a\*b\*) → `matcher.py` (`match(source_row, target_shades)` → best, lighter, deeper, ΔE, confidence; uses skimage CIEDE2000) → `app.py` (one-page Streamlit UI). 👍/👎 → `feedback.py` → `feedback.csv`.
- **Files:** `data.py`, `matcher.py`, `feedback.py` (added so the feedback log can be tested without the UI), `app.py`, `test_shade_translator.py` (pytest + Streamlit AppTest), `requirements.txt` (pinned), `README.md`, `TRACE.md`.
- **Data checks run during planning:**
  - The raw CSV has 6,816 rows and 107 brands.
  - The top 20 brands run from bareMinerals (370) to Lancôme (128). #21 has 119, so there's no tie.
  - No row in the whole dataset is missing both `name` and `specific`, so the `description` fallback never triggers on real data. RT-LABEL-01 will therefore use a synthetic row.
  - 10 rows are exact duplicates.
  - 7 products (all Sephora) repeat a shade name with a second, different swatch color, about 56 rows.
  - Some shades share an identical hex within a product, e.g. MAC Studio Waterweight NW18 and NW20 are both #E9B697.
  - 3 products have only 1 shade.

**Clarifying questions → answers:**
1. *How should the lighter and deeper alternatives be picked?* → **Closest color to my shade.** Among target shades with higher (or lower) L\* than the best match, pick the one with the smallest color difference from the user's source shade.
2. *What should happen when a product repeats a shade name with a second swatch color?* → **Keep the first swatch per name.**
3. *How should TRACE.md logging work?* → **Claude writes per-step entries** (no hook).

**Plan feedback (verbatim):**
> Approved, with one change: exclude Clinique Almost Powder Makeup. Its swatches are broken (all near-white, even "Deep"), so it's a data-quality problem, not a real product range. Also do a quick check for any other product where the swatch lightness barely varies across shades, and list those for me before dropping anything else. Re-point RT-NOMATCH-01 to the next qualifying product and confirm it still triggers "No close match." Log this decision in TRACE.md.

**Decision record: data-quality exclusion**
- **Excluded:** Clinique *Almost Powder Makeup*. Its 6 swatches are all near-white: L\* 95.8–95.9, with only 3 distinct hex values (#F3F3F0, #F4F3F1, #F4F3F2), and that includes "Deep". This is a scraping or swatch defect, not a real shade range.
- **Narrow-lightness check:** I checked the L\* range across shades for products with 3+ shades. The median range is 46.1. Almost Powder was a clear outlier at 0.1; the next narrowest is 6.6. These borderline products were listed for review, and **none was dropped**:
  - Armani Crema Nuda Tinted Moisturizer: 6.6. Its order doesn't match the names ("Fair Glow" sits mid-range).
  - It Cosmetics Bye Bye Redness: 7.0
  - Bobbi Brown Sheer Finish Pressed Setting Powder: 7.2
  - Armani Designer Lift: 8.1
  - Dior Dreamskin Cushion SPF 50: 9.6
  - Clinique Chubby in the Nude: 10.6
  - Armani Maestro Fusion: 11.3
  - Dior Forever Perfect Matte Powder: 11.7
  - MAC Studio Waterweight: 14.8 across 16 shades (NC15–NC45). The ordering is noisy: NC35 comes out lighter than NC20.

  All of these are light-to-medium ranges whose swatches order sensibly by name. They look like real narrow ranges.
- **RT-NOMATCH-01 re-pointed:**
  - The definition is unchanged: translate the deepest shade into the product with the lightest deepest shade. It is now evaluated after the exclusion.
  - The source is KVD Vegan Beauty *Lock-It Foundation* "87 Deep N" (#412A28, L\* 19.8).
  - The new target is Bobbi Brown *Sheer Finish Pressed Setting Powder*, whose deepest shade has L\* 82.6.
  - Pre-check: the nearest shade is "Warm Natural" (#F5C4A2) at a color difference of about 63.7. That is above 6, so "No close match in this product" still triggers.

**Rule updates:** None. Rules R-DATA-01 through R-FB-01 are unchanged. The clarifications above are recorded as decisions.

**Files changed:** `TRACE.md` created. No code (planning only).

**Test results:** n/a (no code yet).

**Steering / Verification (human):** Chose "closest color to my shade" for the alternatives so results stay ranked by color difference only (R-NEUTRAL-01), and "keep first swatch" so shades don't appear twice in the demo. Overrode the prompt's "keep every product" rule. Claude flagged Clinique Almost Powder as all near-white, so I had it excluded as bad data and asked for a check of other narrow-range products before anything else was dropped. Reviewed the 9 it listed and agreed they're real light-only ranges, not broken data.

---

## 2026-12-01 · Step 2: Module 1, Data

**Asked (verbatim, PROMPT.md step 2; started after the plan was approved):**
> **Module 1: Data.** Load, clean and filter to the top 20 brands. Print a summary (rows, brands, products, missing labels). Save nothing to the original CSV.

**Built:**
- `data.py`:
  - `load_shades()` returns the cleaned DataFrame (`brand, product, label, hex, L, a, b`). The original CSV row index is kept as a stable shade ID.
  - `build_label()` joins `specific` + `name` with whitespace collapsed. If both are missing it falls back to `description`, with the scraped trailing "selected" stripped.
  - `hex_to_lab()` converts hex to L\*a\*b\* with `skimage.color.rgb2lab`.
  - `EXCLUDED_PRODUCTS` holds the Step 1 exclusion and its reason.
  - `summary()` runs when you call `python data.py`.
  - The CSV is downloaded from the TidyTuesday URL only if it's missing. Nothing is ever written to an existing CSV.
- `requirements.txt` is pinned to the locally verified versions: streamlit 1.40.1, pandas 2.2.3, numpy 1.26.4, scikit-image 0.24.0, pytest 7.4.4.

**Pipeline:** drop missing or bad hex → keep the top 20 brands by shade count (ties broken alphabetically; there were none) → build labels → drop exact duplicates (brand + product + label + hex) → keep the first swatch for a repeated shade name → remove excluded products → add L\*a\*b\*.

**Summary output (`python data.py`):**
```
Raw rows in allShades.csv             6,816  (107 brands)
Dropped: missing or bad hex               0
Rows in top 20 brands               3,461
Dropped: no usable label                  0
Dropped: exact duplicates                12
Dropped: repeated shade name             54  (kept first swatch)
Dropped: excluded products                6
    - Clinique | Almost Powder Makeup: broken swatches: all 6 are near-white, even 'Deep'
FINAL: 3,389 shades | 20 brands | 149 products
Labels: missing name 927 | missing specific 876 | missing both (description fallback) 0 | final empty/'nan' 0
```

**What changed vs. plan:**
- The dedupe split is 12 exact + 54 repeated-name, against the planned 10 + 56. The total is the same (66).
- The difference comes from how "exact duplicate" is defined. It now means same label and same hex, so 2 rows whose descriptions differ in wording but show the same shade and color moved into the exact-duplicate bucket.
- The final count matches the plan: 3,389 shades, 149 products.

**Checks run:**
- The `allShades.csv` SHA-1 is unchanged before and after (`54d509f4…`).
- The Almost Powder product is absent.
- Fenty Soft Matte "300" → #E5A778, L\* 73.32.
- The deepest shade is KVD Lock-It "87 Deep N" (L\* 19.77).
- The synthetic fallback row gives the label "355N (medium skin with a neutral golden undertone)", with no "nan".
- The shade-ID index is unique.

**Note for Step 4:** pandas sorts case-sensitively ("bareMinerals" lands after "ULTA"). Dropdowns will sort case-insensitively, and the summary already does.

**Rule updates:** None.

**Test results:** The formal TC/RT tests start in Step 3. The checks above passed.

**Steering / Verification (human):** Checked the summary against the plan: 3,389 shades, 20 brands, 149 products, Almost Powder excluded. Accepted the 12/54 duplicate split because the total (66) was unchanged and the reason made sense. Confirmed no labels show "nan" and the original CSV wasn't modified.

---

## 2026-12-01 · Step 3: Module 2, Matcher

**Asked (verbatim):**
> Approved, go ahead with Step 3

PROMPT.md step 3:
> **Module 2: Matcher.** Write `match(source_row, target_product) → best match, lighter alt, deeper alt, ΔE, confidence`. Lighter/deeper = the nearest shades in the target product with higher/lower L* than the best match. Run the tests in Expectations against it and show the results.

**Built:**
- `matcher.py` (no Streamlit imports):
  - `match(source_row, target_shades)` computes `skimage.color.deltaE_ciede2000` from the source L\*a\*b\* to every shade in the target product and ranks them by ΔE only. Ties keep dataset order.
  - It returns `best`, `lighter`, `deeper` (shade rows, or `None`), `delta_e` and `confidence`. Each returned row carries its own `delta_e`.
  - Lighter and deeper follow the Step 1 decision: the lowest-ΔE shade (measured against the user's shade) among those with higher or lower L\* than the best match.
  - `confidence()`: ΔE < 3 → "Close match"; 3 ≤ ΔE ≤ 6 → "Good match, check in daylight"; ΔE > 6 → "No close match in this product".
- `test_shade_translator.py` (pytest) holds the 5 data and matcher tests below. The tests that need the UI (TC-FB-01, RT-EMPTY-01, and the on-screen parts of RT-NOMATCH-01, RT-LABEL-01 and TC-ALT-01's "None in this product") come in Steps 4–5.

**Test results** (`python -m pytest -v test_shade_translator.py`: 5 passed in 8.3 s)

| ID | Result | Evidence |
|---|---|---|
| TC-MATCH-01 | PASS | All 3,389 shades were translated into their own product, and every one gave ΔE = 0 with an identical hex. For the 3,338 shades whose color is unique in their product, the exact same shade came back. The other 51 are same-color twins (e.g. MAC NW18 and NW20), for which the identical hex was asserted. |
| TC-MATCH-02 | PASS | Fenty Soft Matte "300" (#E5A778) → Clinique Even Better SPF 15: **WN 48 Oat** (#DDA477), ΔE **1.59**, "Close match". Lighter alt: WN 54 Honey Wheat, ΔE 2.40. Deeper alt: WN 80 Tawnied Beige, ΔE 3.58. |
| TC-ALT-01 | PASS | 20 source shades (evenly spaced from lightest to deepest) × 149 products = 2,980 pairs. Every lighter alt has L\* above the best match and every deeper alt has L\* below it. Each alt is the closest color among those shades, and `None` is returned only when no such shade exists. The single-shade Clinique Age Defense BB Cream gives `None` for both. |
| RT-NOMATCH-01 | PASS | The excluded product is absent, and the target resolves dynamically to Bobbi Brown Sheer Finish Pressed Setting Powder. KVD "87 Deep N" (#412A28) → Warm Natural (#F5C4A2), ΔE **63.67**, "No close match in this product". The nearest shade is still returned so it can be shown, clearly labeled. |
| RT-LABEL-01 | PASS | A synthetic row with no name or specific gets the label "355N (medium skin with a neutral golden undertone)", with "selected" stripped. Specific-only, name-only and extra-whitespace cases also pass. All 3,389 real labels are non-empty and none contains "nan". |

The tier boundaries were also checked: 2.99 → Close, 3.0 → Good, 6.0 → Good, 6.01 → No close match.

**Observation, no change made:** under the "closest color to my shade" rule, an alternative can be only slightly lighter or deeper than the best match. In TC-MATCH-02 the lighter alt, Honey Wheat, is just 0.6 L\* lighter than Oat and is itself a close match (ΔE 2.40). This is the rule working as chosen. The alternative rule ("next step up/down in L\*") would give more visibly different alternatives.

**Rule updates:** None.

**Steering / Verification (human):** Reviewed all 5 test results; the Fenty → Clinique (1.59) and no-match (63.67) values matched the pre-checks. Claude flagged that alternatives can be very close to the best match; I kept the "closest color" rule because a close backup shade is more useful than a visibly different one with the wrong undertone, and asked for clearer UI labels instead.

---

## 2026-12-01 · Step 4: Module 3, Streamlit UI

**Asked (verbatim):**
> Approved, go ahead with Step 4. Keep the "closest color to my shade" rule for alternatives; a close backup shade is useful to the user. In the UI, label them as "If this looks too dark, try:" (lighter) and "If this looks too light, try:" (deeper), and show each one's color difference.

PROMPT.md step 4:
> **Module 3: Streamlit UI.** Dropdowns (brand → product → shade, then target brand → product), result card with swatches. Run it locally and tell me the command.

**Built:**
- `app.py` (UI only, one page):
  - **Dropdowns:** "Your foundation" (brand → product → shade) sits next to "Translate to" (brand → product). Every dropdown starts empty, and a child dropdown stays disabled until its parent is chosen. Brands and products are listed alphabetically ignoring case (R-NEUTRAL-01). Shades are listed light → deep.
  - **Empty state:** until both the source shade and the target product are chosen, the page shows only "Choose your shade and a product to translate to." (RT-EMPTY-01).
  - **Result card:**
    - "Your shade" and "Your match" swatches (180 px) sit side by side, each with its shade name and brand · product (R-UX-01).
    - The confidence label shows the color difference to 1 decimal (R-CONF-01): green for Close match, amber for Good match (check in daylight), red for No close match.
    - A one-line plain-English key reads: "0 means identical. Under 3 is hard to tell apart; over 6 looks clearly different."
  - **No match:** when the color difference is over 6, the match swatch is titled "Nearest available shade", and the red message says "No close match in this product … This is the nearest shade this product offers." (R-NOMATCH-01).
  - **Alternatives (your wording):** "If this looks too dark, try:" shows the lighter alt, and "If this looks too light, try:" shows the deeper alt. Each shows its swatch, its name and "Color difference: x.x", or "None in this product." when there isn't one.
  - **Footer:** always rendered last. There's no early `st.stop()` (R-SRC-01).
  - **No jargon:** the page never shows "ΔE" or "CIEDE2000".
  - **Escaping:** shade names are HTML-escaped in the swatch cards. Today's data has no Markdown-sensitive characters, but this protects against them.
  - **Data loading:** cached with `@st.cache_data`.
- `test_shade_translator.py` gains 5 UI tests that use `streamlit.testing.v1.AppTest`, which runs `app.py` headless. They assert the exact footer text from PROMPT.md.

**Test results** (`python -m pytest -v test_shade_translator.py`: **10 passed** in 16.0 s)

| ID | Result | Evidence |
|---|---|---|
| TC-MATCH-01 | PASS | Unchanged from Step 3. |
| TC-MATCH-02 | PASS | Matcher check unchanged from Step 3. |
| TC-MATCH-02 (UI) | PASS | The page shows the 300 (#E5A778) and WN 48 Oat (#DDA477) swatches side by side with their names. The green label reads "Close match · Color difference: 1.6". "If this looks too dark, try:" shows WN 54 Honey Wheat (2.4), and "If this looks too light, try:" shows WN 80 Tawnied Beige (3.6). |
| TC-ALT-01 | PASS | Matcher check unchanged from Step 3. |
| TC-ALT-01 (UI) | PASS | With the single-shade Clinique Age Defense BB Cream as target, "None in this product." appears under both alternative headings. |
| RT-NOMATCH-01 | PASS | Matcher check unchanged from Step 3. |
| RT-NOMATCH-01 (UI) | PASS | KVD "87 Deep N" → Bobbi Brown Sheer Finish shows a red "No close match in this product" with Warm Natural titled "Nearest available shade". There's no green "Close match". |
| RT-LABEL-01 | PASS | Matcher check unchanged from Step 3. |
| RT-LABEL-01 (UI) | PASS | The Fenty Soft Matte shade dropdown lists 50 readable names, including "300", and none is "nan". Every UI test also asserts that no "nan" word appears on the page. |
| RT-EMPTY-01 | PASS | The page was checked on a fresh load and after each partial pick: source brand, then product, then shade, then target brand. Each time there was no exception, no result, and the footer was visible. The result appears only once the target product is picked. Switching the source brand afterwards clears its product and shade and removes the result without crashing. |

**Negative control:** two deliberately broken copies of `app.py` were run through the same checks. One had the footer removed. The other showed results on partial input, which crashed with `ValueError: Target product has no shades`. The RT-EMPTY-01 checks caught both, so the tests can fail.

**Run check:** `streamlit run app.py --server.headless true` started cleanly, `/_stcore/health` returned `ok`, and the log had no errors. The server was then stopped.

**Run command:** `streamlit run app.py` (opens http://localhost:8501)

**Rule updates:** None. UI wording decision: the alternative headings are "If this looks too dark, try:" (lighter) and "If this looks too light, try:" (deeper), each with its own color difference. The "closest color to my shade" rule was reconfirmed.

**Steering / Verification (human):** Ran the app in the browser. Tested Estée Lauder 2C5 Creamy Tan → bareMinerals BAREPRO: correctly showed "No close match" (7.4) with "Nearest available shade," and the swatches visibly differ (cool vs. warm undertone). Labels, alternatives and footer display correctly. Chose this pair as our demo example. Decided to add photo input as a secondary option, with a capped confidence label because lighting affects photo color.

---

## 2026-12-01 · Step 5: Module 4, Feedback log

**Asked (verbatim):**
> Approved, go ahead with Step 5. After Step 5 and before Step 6, add a new Step 5b: photo input, then pause for review. Log it in TRACE.md as a scope change and rule update.
>
> - On the "Your foundation" side, add a toggle: "Pick my current shade" or "Use a photo of my skin." Photo input via st.camera_input or st.file_uploader (jpg/png).
> - Extract the skin color simply: take the center 40% of the image, drop pixels that are too dark or too bright (L* < 10 or > 95), and use the median in L*a*b*. Use Pillow, numpy and skimage only, no AI model.
> - Show the extracted color as a swatch labeled "Your skin tone (from photo)," then run the existing matcher against the chosen target product.
> - R-PHOTO-01: photo-based results can never show "Close match"; cap at "Good match, check in daylight," and show the tip "Use daylight, no filter, close-up of your jawline."
> - R-PRIV-01: the photo is processed in memory only and never saved to disk. In feedback.csv, log the source as "photo" plus the extracted hex, never the image.
> - Tests:
>   - TC-PHOTO-01: a solid-color image of a known shade's hex gives an extracted color within ΔE 1 of it and the same match as picking that shade.
>   - RT-PHOTO-01: the same color with a dark border is still extracted correctly (within ΔE 2).
>   - RT-PHOTO-02: a corrupt or non-image file shows a friendly error with no crash.
>   - RT-PHOTO-03: a photo result never displays "Close match."
>   - RT-PRIV-01: after a photo match and a 👍, no image file exists anywhere in the project folder.

PROMPT.md step 5:
> **Module 4: Feedback log.** Under each result, "Did this match? 👍 / 👎" appends a row to `feedback.csv` (timestamp, source shade, target shade, ΔE, answer). Show a running count of matches logged.

**Built:**
- `feedback.py` (no Streamlit imports):
  - `log_feedback()` appends exactly one row to `feedback.csv`: `timestamp, source_shade, target_shade, delta_e, answer`. It writes the header only when the file is new.
  - `count_feedback()` returns the number of data rows. It uses `csv` parsing, so product names containing commas are safe.
  - `describe()` formats a shade as `brand | product | label`.
- `app.py`: under each result there is now a divider, "Did this match?", and **👍 Yes** / **👎 No** buttons.
  - A click logs one row (answer `yes` or `no`) and shows "Thanks, your answer was logged."
  - "Matches logged so far: N" is always shown under a result and updates on the same rerun as the click.
  - Streamlit buttons are True only on the rerun triggered by the click, so later reruns can't write a duplicate row.
- `test_shade_translator.py`: TC-FB-01 added. A fixture backs up `feedback.csv` before the test and restores it byte-for-byte afterwards (or deletes it if it didn't exist).

**Test results** (`python -m pytest -v test_shade_translator.py`: **11 passed** in 9.7 s)

| ID | Result | Evidence |
|---|---|---|
| TC-FB-01 | PASS | **Unit level:** 2 calls → exactly 2 data rows and one header. **App level:** Fenty 300 → Clinique Even Better, then one 👍 click. The row count goes up by exactly 1, with `answer=yes`, `source_shade="FENTY BEAUTY by Rihanna \| Pro Filt'r Soft Matte Longwear Foundation \| 300"`, `target_shade="Clinique \| Even Better Makeup Broad Spectrum SPF 15 \| WN 48 Oat"`, `delta_e=1.59` and a valid ISO timestamp. The on-screen count goes from N to N+1. A rerun with no click adds 0 rows. One 👎 click adds exactly 1 more row (`answer=no`). |
| All 10 earlier tests | PASS | Unchanged. The footer, "no jargon" and "no nan" checks still hold with the feedback section on the page. |

After the run, `feedback.csv` is absent, matching its state before the tests. The fixture worked.

**Scope change (requested 2026-12-01, to be built in Step 5b, before Step 6):**
- **Photo input.** On the "Your foundation" side, a toggle offers "Pick my current shade" or "Use a photo of my skin". A photo can come from the camera or a jpg/png upload.
- **Color extraction:** center 40% of the image → drop pixels with L\* < 10 or > 95 → median in L\*a\*b\*. Pillow, numpy and skimage only, no AI model.
- **Result:** the extracted color is shown as "Your skin tone (from photo)" and then run through the existing matcher.
- This expands PROMPT.md's "build only the shade translator plus feedback log" scope, at the user's request. The out-of-scope list (no AI/LLM, accounts, deployment, etc.) still holds.

**Rule updates (added; existing rules unchanged):**

| ID | Rule |
|---|---|
| R-PHOTO-01 | Photo-based results can never show "Close match". Confidence is capped at "Good match, check in daylight", and the tip "Use daylight, no filter, close-up of your jawline." is shown. |
| R-PRIV-01 | The photo is processed in memory only and never saved to disk. `feedback.csv` logs the source as "photo" plus the extracted hex, never the image. |

**New tests (for Step 5b):** TC-PHOTO-01, RT-PHOTO-01, RT-PHOTO-02, RT-PHOTO-03, RT-PRIV-01, as specified above.

**Note for Step 5b:** Streamlit 1.40.1's test harness (AppTest) can click buttons but cannot drive `st.file_uploader` or `st.camera_input`.

**Steering / Verification (human):** Clicked 👍 in the browser and saw "Thanks, your answer was logged" and the count go from 0 to 1. Approved Claude's testing approach for the photo feature: the color extraction is tested directly and the upload is simulated in the app tests, because Streamlit's test tool can't upload files. I'll verify the camera by hand.

---

## 2026-12-01 · Step 5b: Photo input (scope change)

**Asked (verbatim):**
> Go, build Step 5b that way.

The full Step 5b spec, with R-PHOTO-01, R-PRIV-01 and the five tests, is quoted verbatim in the Step 5 entry. "That way" refers to the testing approach proposed at the Step 5 pause:
- Photo logic goes in `photo.py` and is unit-tested.
- The UI-level photo tests run the real `app.py` in AppTest, with `st.file_uploader` replaced by an in-memory stand-in, because Streamlit 1.40.1's AppTest cannot upload files.
- The camera is checked manually.

**Built:**
- `photo.py` (no Streamlit, no AI model; Pillow + numpy + skimage only):
  - `skin_lab(bytes)`: decode in memory → center crop → drop pixels with L\* < 10 or > 95 → per-channel **median** in L\*a\*b\*. The crop is the middle 40% of the width and of the height, at least 1 px.
  - A file that won't decode raises `PhotoError` with the message "We couldn't read that file. Please upload a JPG or PNG photo."
  - A photo with no usable pixels raises "We couldn't find a usable skin color in the center of that photo. Use daylight, no filter, close-up of your jawline."
  - `photo_shade()` returns a row that `matcher.match()` accepts (hex, L, a, b).
  - `lab_to_hex()` converts L\*a\*b\* to hex.
  - `cap_for_photo()` turns "Close match" into "Good match, check in daylight" (R-PHOTO-01).
- `app.py`:
  - "Your foundation" now opens with a toggle: **Pick my current shade** / **Use a photo of my skin**. The pick flow is unchanged.
  - Photo mode shows the tip "Use daylight, no filter, close-up of your jawline.", a JPG/PNG uploader, and a "Use my camera instead" switch. The switch is off by default, so the browser doesn't ask for camera permission until the user wants it.
  - After a successful read, a small swatch titled **"Your skin tone (from photo)"** appears in the picker. Bad files show a friendly red message in the picker instead of a crash.
  - Once a target product is chosen, the existing matcher runs. The result card's left swatch is "Your skin tone (from photo)", and the confidence is capped. A blue note reads "Matched from a photo, so sample before buying. Use daylight, no filter, close-up of your jawline."
  - Alternatives and 👍/👎 work as before. A photo's feedback row logs `source_shade` as `photo #RRGGBB` (R-PRIV-01).
  - The upload is read with `.getvalue()` and never written to disk. Streamlit 1.40.1 itself keeps uploads in an in-memory dict (`MemoryUploadedFileManager.file_storage`), checked in the installed package source.
- `requirements.txt`: `Pillow==11.0.0` is now pinned explicitly, since `photo.py` imports it. It's the version already installed alongside Streamlit.
- `test_shade_translator.py`: 5 photo tests. Test images are built in memory with Pillow and never written to disk.

**Interpretation notes:**
- "Center 40%" means 40% of each side.
- "Median in L\*a\*b\*" means a per-channel median.
- The filter keeps pixels with 10 ≤ L\* ≤ 95.
- `delta_e` in `feedback.csv` is the real color difference. Only the on-screen label is capped.

**Test results** (`python -m pytest -v test_shade_translator.py`: **16 passed** in 9.8 s)

| ID | Result | Evidence |
|---|---|---|
| TC-PHOTO-01 | PASS | Three shades were tested: Fenty "300" (#E5A778), the deepest shade KVD "87 Deep N" (#412A28), and the lightest shade with L\* ≤ 94. As PNG and JPEG (q90), each extracted color is within ΔE 1 of the shade, and the PNG hex comes back identical. Matching the photo color into **all 149 products** gives the same best shade as picking that shade, every time. |
| RT-PHOTO-01 | PASS | Tested with Fenty 300 and KVD 87 Deep N. **(a)** A black border covering 61% of the center crop is extracted within ΔE 2. The test also shows that without the L\* < 10 filter the border would win (ΔE > 6), so the filter is doing the work. **(b)** A dark-brown border (#2B1D14, L\* 12.2, which survives the filter) covering 44% of the crop is also within ΔE 2, because the median ignores it. |
| RT-PHOTO-02 | PASS | **Unit level:** a text file, an empty file, a truncated PNG, a truncated JPEG and a PNG header followed by junk all raise the friendly "couldn't read" message. An all-black image raises the "no usable skin color" message. **In the app:** three bad uploads each show the red friendly message, with no exception, no result card and the footer still visible. Photo mode with no photo yet (the real uploader) shows no result and doesn't crash. |
| RT-PHOTO-03 | PASS | A Fenty 300 photo matched into Clinique Even Better (1.6, which is a "Close match" when the shade is picked) and into its own product (exact color, 0.0) shows the amber "Good match, check in daylight", the tip, and "Your skin tone (from photo)" #E5A778. "Close match" appears nowhere on the page, and there's no green box. The cap is unit-tested for all three tiers. |
| RT-PRIV-01 | PASS | After a photo match (JPEG) and one 👍, the project folder (caches and virtual envs excluded) contains no image file, checked by both extension and PNG/JPEG/GIF/TIFF magic bytes. `feedback.csv` is the only file that changed. Its new row reads `source_shade = photo #E5A778`, `answer = yes`, and the log contains no image bytes. |
| The 11 earlier tests | PASS | Unchanged. The "result shown" helper now ignores red error boxes, since a friendly photo error isn't a result. |

**Run check:** `streamlit run app.py --server.headless true` → `/_stcore/health` returned `ok`, and the server log had no errors.

**Findings:**
1. **Test fix (my error, now corrected).** TC-PHOTO-01 first failed. It used the lightest shade the filter keeps, Maybelline Dream Radiant "Fair Ivory" #FDEEE1 at L\* 94.94, which is 0.06 under the cutoff. JPEG rounding moved its red channel from 253 to 254, giving L\* 95.02, so the shade was filtered out as "too bright". The test now picks the lightest shade with L\* ≤ 94, leaving 1 unit of margin.
   - Real skin photos have a spread of pixel values, so this edge only affects artificial solid-color images right at the cutoff.
   - The cutoff stays at 95, as specified.
2. **Data quality (listed for decision; nothing dropped).** 39 shades have L\* > 95. **33 of them are colorless near-white** (chroma ≤ 1.5) under names that can't be white, such as "90 Sand", "72 Sunny", "Honey" and "Medium Buff". These are broken swatches, the same defect as Almost Powder:

   | Product | Broken shades |
   |---|---|
   | Clinique Superbalanced Makeup | 10 of 11 |
   | Maybelline Fit Me Dewy + Smooth | 14 of 24 |
   | Laura Mercier Flawless Fusion | 3 of 30 (Ivory, Cashew, Honey) |
   | Lancôme Teint Idole | 3 of 50 (335 Bisque, 418 Bisque C, 435 Bisque W) |
   | Lancôme Rénergie Lift | 1 (140 Porcelaine 20 C) |
   | Clinique Superpowder | 1 (Matte Neutral) |
   | L'Oréal Pro-Matte | 1 (106.5 Shell) |

   The other 6 have chroma 5.0–9.2 and are plausibly real very fair shades: Lancôme 090 Ivoire N, Maybelline 102 Fair Porcelain, Maybelline Fair Porcelain, Bobbi Brown Porcelain, L'Oréal Snow and Rose Pearl. By comparison, every real shade with L\* 85–95 has chroma ≥ 4.4.
   - This affects the pick flow too, not just photos. Picking a broken shade as your source would match against white.
   - Proposed rule, awaiting decision: drop shades with L\* > 95 **and** chroma < 3 (33 shades). That would leave Clinique Superbalanced with 1 shade. RT-NOMATCH-01's target would be unchanged.
3. **`feedback.csv` holds a real user click.** The row is dated 2026-12-01T13:01:50: Estée Lauder "2C5 Creamy Tan" → bareMinerals "21 Sable", 7.42, yes. No test performs this translation, so it came from a manual app session. The test fixture backed it up and restored it byte-for-byte.

**Not automated:** `st.camera_input` and the real `st.file_uploader` interaction can't be driven by AppTest in Streamlit 1.40.1. They need a manual check: upload a JPG and take a camera photo in `streamlit run app.py`.

**Rule updates:** R-PHOTO-01 and R-PRIV-01 (added in the Step 5 entry) are now implemented and tested. No other rule changes.

**Steering / Verification (human):** Tested a real camera photo by hand. The first photo had hair and an ear in the center, which pulled the extracted color too dark (#9E6C58) compared with the cheek; retaking it with skin filling the frame fixed it. Decided not to raise the dark-pixel cutoff, because that would discard real skin pixels for deeper skin tones, and asked for a visible sampling box instead (Step 7). Confirmed photo results never show "Close match."

---

## 2026-12-01 · Step 5c: Data-quality rule R-DATA-02 (rule update)

**Asked (verbatim):**
> Yes, add a rule R-DATA-02: drop shades that are both near-white (L* > 95) and colorless (chroma < 3), and log it. Also exclude Clinique Superbalanced Makeup entirely, since 10 of its 11 swatches are broken; add it to EXCLUDED_PRODUCTS with that reason. Re-run the data summary and all tests, confirm the new totals and that RT-NOMATCH-01 and TC-MATCH-02 still pass, then go ahead with Step 6.

**Rule update (added):**

| ID | Rule |
|---|---|
| R-DATA-02 | Drop shades whose swatch is both near-white (L\* > 95) and colorless (chroma √(a\*² + b\*²) < 3). These are broken scrapes, not real shades. Very fair shades that still have color (chroma ≥ 5 here) are kept. |

**Built / changed:**
- `data.py`:
  - `EXCLUDED_PRODUCTS` now also lists Clinique *Superbalanced Makeup*, with the reason "broken swatches: 10 of 11 are near-white and colorless".
  - New constants `NEAR_WHITE_L = 95` and `COLORLESS_C = 3`.
  - New pipeline step 7 (after L\*a\*b\* is computed) drops R-DATA-02 shades.
  - `summary()` prints the R-DATA-02 count.
- `test_shade_translator.py`: new rule check `test_R_DATA_02_broken_white_swatches_removed`. It checks that:
  - no shade remains with L\* > 95 and chroma < 3
  - no excluded product is present
  - broken examples are gone (Maybelline Fit Me Dewy "Sandy Beige", Laura Mercier Flawless Fusion "Honey")
  - tinted very fair shades are kept (L'Oréal "Snow", Bobbi Brown "Porcelain")

**Data summary (`python data.py`):**
```
Rows in top 20 brands               3,461
Dropped: exact duplicates                12
Dropped: repeated shade name             54  (kept first swatch)
Dropped: excluded products               17   (Almost Powder 6 + Superbalanced 11)
Dropped: near-white + colorless          23  (R-DATA-02: L* > 95 and chroma < 3)
FINAL: 3,355 shades | 20 brands | 148 products      (was 3,389 | 20 | 149)
Final labels empty or 'nan'               0
```
- R-DATA-02 drops 23 rather than 33, because 10 of the 33 broken swatches were in Superbalanced, which is now excluded as a whole product.
- The 23 come from Maybelline Fit Me Dewy (14), Laura Mercier Flawless Fusion (3), Lancôme Teint Idole (3), Lancôme Rénergie Lift (1), Clinique Superpowder (1) and L'Oréal Pro-Matte (1).
- No product was emptied by the rule: 149 − 1 = 148.
- Brand totals changed for Clinique (226 → 214), L'Oréal (153 → 152), Lancôme (128 → 124), Laura Mercier (150 → 147) and Maybelline (129 → 115).

**Test results** (`python -m pytest -v test_shade_translator.py`: **17 passed** in 9.6 s; all 16 earlier tests plus the R-DATA-02 check)
- **TC-MATCH-02:** PASS, unchanged. Fenty "300" → Clinique Even Better SPF 15 gives WN 48 Oat (#DDA477), ΔE 1.59, "Close match". Alts: WN 54 Honey Wheat 2.40 / WN 80 Tawnied Beige 3.58.
- **RT-NOMATCH-01:** PASS, unchanged. KVD "87 Deep N" → the target still resolves to Bobbi Brown Sheer Finish Pressed Setting Powder → Warm Natural, ΔE 63.67, "No close match in this product". R-DATA-02 only removes light shades, so it can't lower any product's deepest shade.
- **TC-ALT-01:** now sweeps 20 × 148 = 2,960 pairs. PASS.

**Steering / Verification (human):** Approved R-DATA-02 to drop shades that are both near-white and colorless, which keeps real light shades like "Porcelain" and "Snow." Excluded Clinique Superbalanced Makeup entirely, since 10 of its 11 swatches were broken, consistent with the Almost Powder decision. Confirmed totals dropped to 3,355 shades / 148 products and that TC-MATCH-02 and RT-NOMATCH-01 still pass.

---

## 2026-12-01 · Step 6: Final check

**Asked (verbatim):** "…then go ahead with Step 6." (from the Step 5c request)

PROMPT.md step 6:
> **Final check.** Re-run all tests, confirm the app starts cleanly from a fresh terminal, and write a short `README.md` (how to install and run).

**Fresh-machine check:**
- **Setup:** I copied only the source files and `requirements.txt` to a new folder, leaving out caches, `feedback.csv` and **`allShades.csv`**. I created a new venv (Python 3.12.7) and ran everything in a clean shell (`env -i`, minimal PATH).
  1. `pip install -r requirements.txt` → OK. Installed exactly streamlit 1.40.1, pandas 2.2.3, numpy 1.26.4, scikit-image 0.24.0, pillow 11.0.0, pytest 7.4.4.
  2. `python data.py` with the CSV missing → it downloaded from the TidyTuesday URL, and the downloaded file is **byte-identical** to the project copy (SHA-1 `54d509f4…`). Summary: 3,355 shades | 20 brands | 148 products.
  3. `python -m pytest` → **17 passed** (11.0 s).
  4. `streamlit run app.py --server.headless true` → `/_stcore/health` returned `ok`, and the server log had no errors.
  5. With the venv moved *inside* the project copy as `.venv` (as the README instructs), tests still give **17 passed**. RT-PRIV-01 correctly ignores the 34 PNG files bundled in the installed packages.
- **Python version limit (checked on PyPI):**
  - numpy 1.26.4 and scikit-image 0.24.0 ship wheels only for CPython 3.9–3.12, so the pinned set **won't install on Python 3.13+**.
  - The README says to use Python 3.12.
  - The pins were not changed.

**Final test run (project folder):** `python -m pytest -v test_shade_translator.py`: **17 passed** in 9.7 s.

| Test | Rule(s) | Result |
|---|---|---|
| TC-MATCH-01 | R-MATCH-01 | PASS |
| TC-MATCH-02 (matcher + UI) | R-MATCH-01, R-CONF-01, R-UX-01 | PASS / PASS |
| TC-ALT-01 (matcher + UI) | R-MATCH-01 | PASS / PASS |
| TC-FB-01 | R-FB-01 | PASS |
| RT-NOMATCH-01 (matcher + UI) | R-NOMATCH-01 | PASS / PASS |
| RT-LABEL-01 (data + UI) | R-DATA-01, R-UX-01 | PASS / PASS |
| RT-EMPTY-01 | R-UX-01, R-SRC-01 | PASS |
| TC-PHOTO-01 | R-MATCH-01 | PASS |
| RT-PHOTO-01 | (photo extraction) | PASS |
| RT-PHOTO-02 | (no crash on bad input) | PASS |
| RT-PHOTO-03 | R-PHOTO-01 | PASS |
| RT-PRIV-01 | R-PRIV-01 | PASS |
| R-DATA-02 check | R-DATA-02 | PASS |

- R-NEUTRAL-01 is covered by design, not by a dedicated test: brands and products are listed alphabetically ignoring case, and results are ranked by ΔE only (matcher sort).
- R-SRC-01's footer text is asserted, word for word, on every UI test.
- `feedback.csv` still holds exactly the user's own manual row from 13:01:50. Test runs never left a row behind.

**README.md written:** what the app does, install (Python 3.12, venv, `pip install -r requirements.txt`), run (`streamlit run app.py`), test (`python -m pytest -v`), a file table, and data/privacy notes.

**Definition of done:**
- [x] `pip install -r requirements.txt` then `streamlit run app.py` works on a fresh setup. Verified with a clean shell, new venv and fresh copy, on Python 3.12.
- [x] All tests pass and are recorded in TRACE.md (17/17).
- [x] No out-of-scope features: no size translator, routine builder, compatibility checker, accounts/login, AI/LLM call, payments, affiliate links or deployment. Photo input was added only through the user-approved scope change (Steps 5/5b), using no AI model.
- [x] Ambiguities were asked rather than guessed: alternatives rule, duplicate swatches, trace method, data exclusions, photo test approach.

**Still needs a human check (can't be automated in Streamlit 1.40.1):**
1. Upload a real JPG/PNG skin photo.
2. Take a photo with "Use my camera instead".
3. Look over the page visually in light and dark browser themes.

**Final rule set:** R-DATA-01, **R-DATA-02** (Step 5c), R-MATCH-01, R-CONF-01, R-NOMATCH-01, R-NEUTRAL-01, R-UX-01, R-SRC-01, R-FB-01, **R-PHOTO-01**, **R-PRIV-01** (Step 5).

**Steering / Verification (human):** Reviewed the final check: all tests pass in a clean install and the README covers install, run and test. Noted the Python 3.12 requirement for teammates running it on their own laptops. Will delete feedback.csv before the demo so the logged-matches count starts at 0.

---

## 2026-12-01 · Step 7: Photo preview box (UX fix)

**Asked (verbatim):**
> Small UX fix for photo mode: on the photo preview, draw a visible box outlining the center 40% area being sampled, and change the tip to "Fill the box with skin: daylight, no filter, no hair or background." Don't change the color-extraction rules or thresholds. Log it in TRACE.md and re-run all tests.

**Built / changed:**
- `photo.py`:
  - **New `preview_with_box(bytes)`:** decodes the photo in memory, turns phone photos upright (`ImageOps.exif_transpose`, preview only), shrinks it to at most 640 px on the longest side, and outlines the sampled area. The outline is a white line just inside the box edge with a black line just outside, so it shows on light and deep skin and on any background. Line width scales with the image, minimum 2 px.
  - **New `center_box(w, h)`:** the crop rectangle, now a single shared definition. Sampling and the drawn box both call it, so they can't drift apart. The formula is unchanged (middle 40% of each side, at least 1 px).
  - **New `_open_rgb(bytes)`:** the existing decode step and friendly-error handling, moved unchanged into a helper that both `skin_lab()` and the preview use.
  - **`PHOTO_TIP`** is now "Fill the box with skin: daylight, no filter, no hair or background." It appears under the photo toggle, in the blue note on photo results, and at the end of the "no usable skin color" error.
  - **Unchanged:** `CENTER = 0.40`, `L_MIN = 10`, `L_MAX = 95`, the per-channel median, the confidence cap, and R-DATA-02. `skin_lab()` behaves exactly as before.
- `app.py`:
  - In photo mode, once a photo is readable, it shows the boxed preview (`st.image`, captioned "We sample the color inside the box.") and then extracts the color.
  - The preview also shows when extraction then fails with "no usable skin color", so the user can see what was inside the box.
  - A corrupt file shows only the friendly error.
  - The picker tip is now shown without a "Tip:" prefix, to avoid a double colon.
- **Privacy (R-PRIV-01):** the preview is a Pillow image in memory. Streamlit 1.40.1 serves `st.image` content from `MemoryMediaFileStorage`; I checked `web/server/server.py` in the installed package. No file is written.

**Rule update:**

| ID | Rule (updated) |
|---|---|
| R-PHOTO-01 | Photo-based results can never show "Close match". Confidence is capped at "Good match, check in daylight", and the tip **"Fill the box with skin: daylight, no filter, no hair or background."** is shown. *(Tip text changed; it was "Use daylight, no filter, close-up of your jawline.")* |

**New test, TC-PHOTO-02 (preview box marks the sampled area):** PASS
- The tip text matches exactly.
- `center_box` gives the middle 40% of each side: 200×200 → (60, 60, 140, 140), and 1000×500 → (300, 150, 700, 350).
- **Sampling stays inside the box.** Skin inside the box with a filter-surviving blue (#4A6FA5) outside reads back as skin (ΔE < 0.01). Reversed, with blue inside, it does not (ΔE > 6).
- **On the preview:** the pixel just inside the box edge is white, the pixel just outside is black, and the center and the corner keep the original photo color. This was checked at 200×200 (not resized) and at 2000×1000, which is resized to 640×320 with its box at (192, 96, 448, 224).
- **In the app** (with the upload stand-in): a readable photo shows 1 preview, an all-black photo shows 1 preview plus the friendly "no usable skin color" error, and a corrupt file shows 0 previews. There's no crash in any case, and the tip is visible.

**Visual check:** I rendered previews of two synthetic portraits, one light (#E5A778) and one deep (#412A28), each with dark hair across the top, to the session scratchpad, outside the project. The box was clearly visible on both. The hair dipping into the top of the box illustrates why the tip says "no hair".

**Test results** (`python -m pytest -v test_shade_translator.py`): **18 passed** in 9.9 s. The 17 earlier tests are unchanged and pass. That includes TC-PHOTO-01 and RT-PHOTO-01, which confirm the extraction behaves exactly as before, and RT-PRIV-01, which confirms no image file is written even with the preview.

**Run check:** `streamlit run app.py --server.headless true` → `/_stcore/health` returned `ok`, the log had no errors, and there are 0 image files in the project folder.

**Steering / Verification (human):** Retook a camera photo with only cheek skin inside the box; the extracted color came out lighter and closer to the actual skin (#BE8874 vs. #9E6C58 before) and matched Fenty Pro Filt'r Soft Matte 340 at 5.7, "Good match, check in daylight." Noticed Fenty 390 appears as the lighter alternative even though it is deeper in Fenty's real range; this comes from approximate product-photo swatches in the dataset, which the footer discloses and which the 👍/👎 outcome log is meant to correct over time.

---

## 2026-12-10 · UI restyle (visual only)

**Asked:** restyle the app to a soft pastel "glass" look (reference mockups supplied), still a desktop app with the same functionality.

**Built / changed:**
- New `style.py` (CSS) and `.streamlit/config.toml` (light theme, coral accent). Wide layout capped at 1180 px.
- `app.py`: header with a gradient orb; "Your foundation", "Translate to" and the result sit in frosted-glass cards ("01 · Source", "02 · Target", "03 · Result"); swatches are large rounded chips with a white border; the photo toggle is a two-option pill; buttons and dropdowns are white pills.
- **Unchanged:** all logic, widget keys and on-screen wording the tests check (alerts, captions, footer).

**Test results:** 18 passed. Checked by screenshot in headless Chrome (shade pick and photo mode).

---

## 2026-12-10 · Cheek detection with MediaPipe (scope change)

**Asked:** use Google's face AI to find the cheeks instead of sampling the center of the photo.

**Scope change:** Step 5b said "no AI model". This replaces that rule for photo input only. The model runs **locally** (no API call, so PROMPT.md's "no AI/LLM API call" still holds) and the photo still never leaves the computer or touches disk.

**Built / changed:**
- `requirements.txt`: added `mediapipe==1.3.0` (installs alongside numpy 1.26.4 and streamlit 1.40.1; `pip check` clean).
- `models/face_landmarker.task`: Google's Face Landmarker model (float16, 3.7 MB).
- `photo.py`:
  - **New `find_cheeks(img)`:** runs Face Landmarker on a copy shrunk to ≤1024 px and returns a circle on each cheek, centered on face-mesh landmarks 50 and 280, radius 10% of face width (landmarks 234 → 454). The model loads once; detections are serialized with a lock.
  - **New `read_skin(bytes)` → (L\*a\*b\*, cheeks or None):** if a face is found, samples only pixels inside the two cheek circles; otherwise falls back to the center 40% box as before. Same L\* 10–95 filter and per-channel median either way.
  - Photos are now turned upright (EXIF) before sampling as well as for the preview, so phone photos are detected correctly.
  - `preview_with_box(bytes, cheeks=None)` circles the cheeks (white ring inside, black outside) or draws the center box.
  - If the model or package can't load, the app logs a warning and uses the center box instead of crashing.
  - `PHOTO_TIP` → "Face the camera in daylight: no filter, bare cheeks, hair off your face." `NO_SKIN` no longer says "center".
- `app.py`: preview caption says either "We found your face and read the color of both cheeks (circled)." or "No face found, so we read the color inside the box. For best results, use a front-facing photo of your face." Camera label is now "Take a photo of your face".

**Rule update:**

| ID | Rule (updated) |
|---|---|
| R-PHOTO-01 | Unchanged cap ("Good match, check in daylight"). Tip is now **"Face the camera in daylight: no filter, bare cheeks, hair off your face."** |
| R-PHOTO-02 (new) | With a face in the photo, only cheek skin is sampled; with no face, the center 40% box is used and the user is told so. |

**New test, TC-PHOTO-03:** PASS. The face model loads; a solid-color photo (no face) falls back to the center box and reads within ΔE 1; with a stand-in detector, two skin-colored cheek circles on a blue image read back as skin (ΔE < 1) and the preview shows white rings at the cheeks and no center box. TC-PHOTO-02 updated for the new tip text.

**Visual check:** MediaPipe's public sample portrait (kept in the session scratchpad, not the project) uploaded in the running app: face found, both cheeks circled correctly, color #D9A385, result shown with the capped label.

**Test results:** 19 passed.

## 2026-12-07 · Face-mesh preview (visual change to cheek detection)

**Asked:** replace the cheek circles with polygons, like a face-scan mesh overlay.

**Built / changed:**
- `photo.py`: the cheek areas are now **cells of MediaPipe's face mesh** (854 triangles, built from `FaceLandmarksConnections.FACE_LANDMARKS_TESSELATION`): every cell whose middle is within 11% of face width of landmark 50 / 280. Those same cells are what gets sampled, so the highlight always shows exactly what's read. `find_cheeks` → `find_face`, returning a `Face` (all landmark points + cheek cells).
- Preview: zooms to the face (35% margin), enlarged to 640 px if small, with a thin gold wireframe over the whole face and the cheek cells filled and outlined in white. No face → the center box, as before.
- `app.py`: caption says "(highlighted)" instead of "(circled)". `style.py`: the preview no longer runs past the card edge.

**TC-PHOTO-03 updated:** the mesh loads (>2,000 edges, >800 cells); a no-face photo uses the center box; with a stand-in face, two skin-colored cheek patches on blue read back as skin (ΔE < 1.5) and are lit up on the preview, with no center box.

**Test results:** 19 passed. Visual check on MediaPipe's sample portrait in the running app.

## 2026-12-07 · Blush suggestions (scope change, proof of concept)

**Asked:** suggest real blush products from the user's skin color, for one brand (Fenty Beauty) as proof of concept.

**Data:** Fenty's site returned HTTP 429 to automated reads, so nothing was scraped. Shade names and descriptions were copied by hand from screenshots of fentybeauty.com product pages taken by a team member: Fenty Cheeks Suede Powder Blush (8 shades), Shake 'N Play Buildable Liquid Blush (5), and Cheeks Out Freestyle Cream Blush (1 so far: Raisin Standardz). Colors are the median of each swatch square in the screenshots, except Raisin Standardz, whose color was read by eye. `family` and `intensity` are our classification from each description and the measured lightness, not Fenty's. The product dropdowns in the screenshots may have been scrolled, so these lists may be incomplete.

**Built:**
- `blush.py`: `skin_profile()` gives depth from L\* (fair ≥ 78, medium 64–78, tan 50–64, deep < 50, near the dataset quartiles) and undertone from hue angle (cool < 58°, warm > 66°, else neutral). `suggest_blush()` keeps blushes whose intensity suits the depth and whose family suits the undertone, ranks by intensity then family, and returns the top 3. It is a rule table, not a nearest-color match, because blush should contrast with skin.
- `app.py`: "Blush to pair with it" section in the result card, using the user's skin color (picked shade or photo). Hidden when `blush.csv` has no rows.
- Every one of the 3,355 foundation shades gets at least one suggestion.

**New tests:** TC-BLUSH-01 (picks follow depth and undertone, come only from the list, fair skin never gets deep shades, no data means no picks) and RT-BLUSH-01 (the app shows the section with data and hides it without). Both use made-up test rows. **21 passed.**

## 2026-12-07 · Bronzer & contour suggestions (proof of concept)

**Asked:** add bronzer and contour suggestions the same way as blush.

**Data (`bronzer.csv`, 24 shades):** shade names from screenshots of three fentybeauty.com product pages: Match Stix Contour Skinstick (9), Sun Stalk'r Soufflé Pressed Mousse Cream Bronzer (8), and Cheeks Out Freestyle Cream Bronzer (7). Colors are the median of each swatch square. Only the selected square is labeled on each page, so the others were matched to names by order. That order was checked three ways: (1) the labeled square (Amber, Maple Glaze) sits where the order predicts; (2) the squares rank light to deep in the same order as the name-labeled arm swatches; (3) the 9 contour squares match the 9 shades in Fenty's chart, with Amber second. Descriptions are filled only where the page showed one.

**Built (`bronzer.py`):**
- **Contour** follows Fenty's own "Find your best contour match" chart, copied from the Match Stix page. The chart maps Soft'Lit shade families to two contour shades each (Light 100–175: Soft Amber / Amber; Light-Medium 185–250: Amber Suede / Mocha; Medium 260–340: Suedish / Truffle; Medium-Deep 345–425: Truffle / Espresso; Deep 430–498: Ebony / Caviar). The skin color goes to the nearest Fenty Pro Filt'r Soft Matte Longwear shade (CIEDE2000), and its number picks the family. Assumption: Fenty uses the same 100–498 numbering across its foundation lines.
- **Bronzer:** there is no brand chart, so this uses the common rule "a shade or two deeper than your skin, same undertone". The target is the skin color with L\* lowered by 8, and the two nearest bronzers by CIEDE2000 are suggested. The step of 8 was calibrated on Fenty's one published label: Maple Glaze (L\* 63) is "medium to medium-deep", i.e. Fenty 260–425 (L\* about 66–75).
- `app.py`: "Bronzer & contour" section in the result card (2 bronzers + 2 contours), naming the user's nearest Fenty shade and family. Data reloads when the CSV changes.

**New tests:** TC-BRONZE-01 (contour equals Fenty's chart for Fenty 110 / 200 / 300 / 385 / 498; bronzers are always deeper than the skin; Fenty 300 and 385 get Maple Glaze, matching Fenty's label; 200 random shades all get 2 + 2 picks) and RT-BRONZE-01 (the section shows in the app). **23 passed.**

## 2026-12-07 · Community votes on matches (feedback loop, level 1)

**Asked:** use the 👍/👎 log to show how past users rated a match (display only; ranking unchanged).

**Built:**
- `feedback.py`: `votes(target, source)` gives (yes, total) for an exact source → target pair. Photo sources are logged as "photo #hex" and almost never repeat, so for photos it counts votes on the target shade from any photo source. `votes_text()` gives the plain-English line, e.g. "8 of 10 people with your shade said this matched." or "No votes yet from people with your shade. Be the first to tell us."
- `app.py`: the vote line appears under the 👍/👎 buttons and is counted after logging, so a click shows up at once. **One vote per match per visit:** after voting, that match's buttons are replaced with "You said 👍 for this match. Thanks!" (kept in `st.session_state`). Reason: the live log showed about 25 rapid repeat clicks on one photo match (12:59–13:00), which would have inflated the counts. A different match can still be voted on, and reloading the page starts a new visit.
- **Unchanged:** ranking is still by color difference only, and each click still appends exactly one row.

**Tests:** new TC-VOTES-01 (pair and photo counting, wording) and RT-VOTES-01 (a 👍 is counted on screen immediately). TC-FB-01 updated: after 👍 the buttons for that match are gone; 👎 on a different match writes one row. **25 passed.**

**Known limit:** one vote per *visit*, not per person. A reload allows another vote; real accounts would be needed to stop that (out of scope).

## 2026-12-07 · Bronzer picks too deep (fix)

**Reported:** the recommended bronzer looks too dark.

**Found:** across all 3,355 shades the first pick averaged 6–8 L\* deeper than the skin (fine), but the second pick jumped far deeper for fair skin (mean 11, max 25), because Fenty's bronzer range has gaps (e.g. Maple Glaze L\* 63 → next 54.5). Also, swatch colors are pan colors: on Fenty's own arm photo, Maple Glaze applied reads about 7 L\* lighter than its square.

**Changed (`bronzer.py`):** `BRONZE_STEP` 8 → 6, and new `MAX_GAP = 12`: a bronzer is suggested only if it is deeper than the skin but at most 12 L\* deeper, so sometimes only one is shown. Skin lighter than the whole range (e.g. Fenty 100–120) gets Fenty's lightest bronzer alone, with an "apply a sheer layer" note in the app. The Fenty 300 / 385 → Maple Glaze check still holds. Second-pick worst case: 25 → 12.

**Tests:** TC-BRONZE-01 now checks every shade (not a sample of 200): 1–2 bronzers, always deeper, never more than 12 deeper unless it's the lone lightest bronzer. **25 passed.**

## 2026-12-11 · Blush, bronzer & contour from pixel math (rule update)

**Asked:** use the cheek pixels' lightness / pinkness / goldenness (L\*, a\*, b\*) and pixel math, instead of lookup tables, to find blush, bronzer and contour. Blush: 2–3 different ideal colors, each matched to the best Fenty shade. Bronzer and contour: one ideal color each, with the 2 closest Fenty shades (4 total in that section). Fenty Beauty only.

**Built:**
- `blush.py`: three ideal blush colors from the skin color, then the closest Fenty blush to each by color difference (CIEDE2000). Each blush is used once, so the three picks always differ.
  - Soft flush: L\* = 92% of skin, a\* = skin + 18, b\* = 75% of skin.
  - Everyday: 83%, +25, 60%.
  - Bold: 72%, +32, 45%.
  - Keeping a share of the skin's b\* carries the undertone through: warm skin gets peach/coral, cool skin gets pink/berry.
  - Replaces the depth × undertone rule table.
- `bronzer.py`:
  - Ideal bronzer: L\* − 8, a\* + 1, b\* + 4 (deeper, a little warmer).
  - Ideal contour: L\* − 15, a\* × 0.8, b\* × 0.6 (deeper and cooler, like a shadow).
  - Each shows the 2 closest Fenty shades. Contour no longer uses Fenty's contour chart, but it lands on or next to the chart's picks (e.g. Fenty 300 → Amber Suede / Suedish; chart: Suedish / Truffle).
- `matcher.py`: shared `hex_to_lab` and `closest` helpers.
- `app.py`: each pick shows a small "Your ideal color" dot above the Fenty swatch, with its color difference.

**Considered and rejected:** mixing each product with the skin color to simulate a sheer layer. It barely changed which shade won. It also made the ideal dot (a color on skin) impossible to compare with the swatch next to it (a pan color).

**Mistake introduced (fixed in "Pre-demo fixes" below):** this rewrite dropped the `MAX_GAP` cap and the step of 6 from "Bronzer picks too deep".

**Tests:** TC-BLUSH-01 rewritten for the math: three ideals, each deeper, pinker and less golden than the last; each pick is the closest unused shade; 3 different shades for 200 real skin colors. TC-BRONZE-01 rewritten: one ideal each, 2 closest. RT-BRONZE-01 checks 7 "Your ideal color" dots. Fixed a test leak: an earlier test cached an empty blush list. **25 passed.**

**Steering / Verification (human):**

## 2026-12-07 · Tuning the pixel math from reviews (feedback loop, level 2)

**Asked:** make the feedback fine-tune the pixel math, e.g. a script that updates it once there are 1,000 reviews.

**Built (`tuning.py`):**
- **Reviews:** under every blush, bronzer and contour pick there is a "Rate this pick" dropdown: Just right / Too light / Too dark / Too pink / Not pink enough / Too golden / Not golden enough. These are directional, because 👍/👎 says a pick is wrong but not which way to fix it. Each answer is one row in `cheek_feedback.csv`: skin L\*a\*b\*, ideal color, shade shown, answer. One answer per pick per visit.
- **Numbers:** the formula numbers moved to `tuning.py` (`DEFAULTS`). Tuned numbers are saved in `tuning.json`, along with a history of past numbers.
- **Tune:** runs every 1,000 new reviews, automatically from the app, or by hand with `python tuning.py` (`--dry-run`, `--force`, `--undo`).
  1. Each review becomes a "wanted color": the shade shown, nudged 5 units the way the person asked.
  2. Each number is fitted to those colors by least squares.
  3. Each number moves only halfway toward the fit, by at most 0.05 (shares) or 3 (shifts) per tune.
  4. An ideal with fewer than 30 reviews keeps its numbers.
- **Unchanged:** the foundation match. It has no formula to tune; it is the closest shade.

**Known limits:** most reviewers judge an on-screen swatch, not a product they've worn, and screens differ. The app changes its own numbers with no one checking; the step caps and `--undo` limit the risk.

**Tests:** TC-TUNE-01: 999 reviews → no tune; 3,000 simulated reviewers who want a deeper bronzer → the bronzer depth moves deeper every tune, within the cap, and nothing else moves; undo works. TC-TUNE-02: the fit math. RT-TUNE-01: rating a pick logs exactly one review, once. Tests never touch the real review log. **28 passed.**

**Steering / Verification (human):**

## 2026-12-07 · README and AGENT.md for Demo Day

**Asked:** a README with how to run the app without any AI (venv, install, run), plus an `AGENT.md` for AI coding agents, referenced from the README.

**Built:**
- `README.md`: step-by-step setup for Mac and Windows, with Python 3.12 called out (3.13+ fails); troubleshooting; how to use the app; what it can't help with; a "what decides each step" table (rule / model / person); tuning; tests; files; data and privacy.
- `AGENT.md`: exact setup and verification commands, the file map, the R-rules from `PROMPT.md`, which data files not to touch, and how to add trace entries.

**Verified:** in a fresh copy of the project with a new Python 3.12 venv, `pip install -r requirements.txt` worked, **28 passed**, and `streamlit run app.py` served the page (HTTP 200).

**Steering / Verification (human):**

## 2026-12-07 · Pre-demo fixes (bronzer depth, non-skin photos)

**Bronzer depth, a regression from "pixel math" above.** That rewrite dropped `MAX_GAP`. The second bronzer pick was more than 12 L\* deeper than the skin for 949 of 3,355 shades (max 25.5), the problem "Bronzer picks too deep" had fixed.
- **Changed:** `MAX_GAP = 12` is restored. Bronzers must be deeper than the skin and at most 12 deeper. Skin lighter than the whole range gets the lightest bronzer alone, with the "apply a sheer layer" note back in the app.
- **Bronzer step:** −8 → −7. A step of −6 (the old value) no longer works with the new formula, which also adds goldenness: Fenty 300 then got Biscotti, only 0.8 L\* deeper than the skin and not Fenty's labeled Maple Glaze. −7 is the smallest step that keeps 300 and 385 → Maple Glaze.

| Step (with cap) | First pick, mean L\* deeper | Second pick, mean / max | First pick < 2 deeper |
|---|---|---|---|
| −6 | 5.7 | 6.5 / 12.0 | 428 shades |
| −7 | 6.4 | 6.2 / 12.0 | 257 shades |
| −8 | 7.0 | 5.9 / 12.0 | 178 shades |

**Non-skin photos.** The customer team may try an input the app isn't meant for. Before, a photo with no face fell back to the center box and any color got a match.
- **Changed (`photo.py`):** a photo color further than 8 (color difference) from every real foundation shade is refused: "That photo doesn't look like skin, so we can't match it." The preview is still shown.
- **Measured:** real photo colors in `feedback.csv` sit within 1.6 of a shade. Blue, green, purple, gray, black, yellow, pink and red sit at 9.6–29.
- **Considered and rejected:** refusing every photo without a face. That would also refuse close-ups of bare skin, which the app supports.
- **Known limit:** beige walls, wood and orange surfaces are skin-colored, so color alone still accepts them.

**Docs:** README and AGENT.md updated.

**Tests:** TC-BRONZE-01 checks the cap on every shade, and that the picks are the closest bronzers that fit. New RT-PHOTO-04: non-skin colors are refused, real photo colors are accepted, and the app shows the error with no result. TC-PHOTO-02 updated: a blue center is now refused rather than matched. **29 passed.**

**Steering / Verification (human):**

## 2026-12-08 · Renamed to ShadeAI

**Asked:** rename the app from "Shade Translator" to "ShadeAI".

**Changed:** the page header (`style.py`), browser tab title and module docstring (`app.py`), and the titles of `README.md` and `AGENT.md`. Left as they were: `PROMPT.md` (the original build prompt) and earlier trace entries, because they record what was asked and built at the time, plus file and folder names such as `test_shade_translator.py`. Behavior is unchanged.

**Tests:** **29 passed.**

**Steering / Verification (human):**

## 2026-12-08 · One 👍 / 👎 for the whole result, with "What was off?" (UX change, rule update)

**Asked:** why have both "Rate this pick" and "Did this match?" Keep only the 👍/👎 at the bottom. On 👎, ask what was wrong, with one or several choices (too dark, too pink, ...).

**Changed:**
- `app.py`: the "Rate this pick" dropdowns under each blush/bronzer/contour pick are gone. "Did this match?" now covers the foundation match and every pick.
  - **👍** logs the foundation match as "yes" and every pick as "Just right".
  - **👎** opens a "What was off?" form. It has one multi-select per item (the foundation match plus each pick) with Too light / Too dark / Too pink / Not pink enough / Too golden / Not golden enough. Blank items count as right.
  - The form refuses to send with nothing chosen, or with opposites for the same item (e.g. Too light + Too dark).
- `tuning.py`: one review can hold several problems ("Too dark; Too pink"). The wanted color moves in all those directions at once.
- `feedback.py`: new `problems` column (what was off with the foundation match). An existing `feedback.csv` gets the column added, blank, on its next write. Old rows are otherwise unchanged.

**Assumptions (for the team to confirm):** a 👍 means every pick looked right. After a 👎, the foundation match is logged "yes" if it was left blank. Both choices feed the tuning.

**Rule update, R-FB-01:** was "each 👍/👎 click writes exactly one row". Now each *vote* writes exactly one row to `feedback.csv`: a 👍 when clicked, a 👎 when its form is sent (a 👎 that is never sent writes nothing). Each vote also writes one review per pick to `cheek_feedback.csv`.

**Tests:** TC-FB-01 updated: 👎 logs nothing until the form is sent, then one row with its problems. RT-TUNE-01 rewritten: 👍 → 7 "Just right" reviews; 👎 form has 8 items; empty and contradictory answers are refused; multiple problems are saved; blank items count as right. New TC-TUNE-03 (several problems in one answer) and TC-FB-02 (old log gets the new column, rows kept). **31 passed.**

**Steering / Verification (human):**

---

## 2026-12-11 · Reorganize files into folders

**Asked:**
> can we reconfigure the files into folders so that it's cleaner and industry standard

**Changed (no behavior change):**
- `shade_translator/`: new package holding `data.py`, `matcher.py`, `photo.py`, `blush.py`, `bronzer.py`, `tuning.py`, `feedback.py`, `style.py`. Imports inside it are relative (`from .matcher import …`). New `paths.py` (`DATA_DIR`, `MODELS_DIR`) is the one place that knows where files live.
- `data/`: `allShades.csv`, `blush.csv`, `bronzer.csv`, `feedback.csv`, `cheek_feedback.csv` (moved with `git mv`, contents unchanged). `tuning.json` will be written here.
- `tests/test_shade_translator.py`: imports from `shade_translator`; `AppTest` loads `../app.py`; `PROJECT` is the repo root.
- `docs/`: `PROMPT.md`, `TRACE.md`. `README.md` and `AGENT.md` stay at the root.
- `app.py` stays at the root, so `streamlit run app.py` is unchanged. It imports from `shade_translator`.
- New `pyproject.toml` (project metadata; pytest `testpaths` and `pythonpath`). `.gitignore` now ignores `__pycache__/`, `.pytest_cache/`, `.DS_Store`; committed `.pyc` files removed from git.
- Command changes: `python tuning.py …` → `python -m shade_translator.tuning …`; `python data.py` → `python -m shade_translator.data`. README and AGENT.md updated.

**Tests:** **31 passed.** Also checked: `python -m shade_translator.tuning --dry-run` and `python -m shade_translator.data` run, and `streamlit run app.py --server.headless true` returns HTTP 200.

**Steering / Verification (human):**
