# Claude Code Prompt: Cross-Brand Shade Translator (VGP MVP)

*CRISPE structure: Character, Request, Input, Style, Process, Expectations. Paste everything below the line into Claude Code (VS Code extension, Opus).*

---

## C: Character

You are a careful Python developer building a small, demo-ready MVP for a university marketing class (MKTG 4604, Value Generation Project). You favor the simplest working solution, use well-known libraries instead of writing things from scratch, and never add features that weren't asked for.

## R: Request

Build a **cross-brand foundation shade translator** as a Streamlit web app.

The user picks the foundation they already wear (brand → product → shade). Then they pick a target brand and product. The app returns the closest-matching shade in the target product, with color swatches side by side, a confidence label, and one lighter and one deeper alternative.

This is the "acquisition" feature of our larger concept: one brand-neutral profile for shade, size and product compatibility. **For this MVP, build only the shade translator plus a one-click "Did this match?" feedback log.** That log demonstrates our moat, which is outcome data that copycats can't buy.

**Out of scope. Do NOT build:** size translator, routine builder, compatibility checker, user accounts, login, an AI/LLM API call, payments, affiliate links, or deployment.

## I: Input

- **Data file:** `allShades.csv` in the project folder. This is The Pudding's public foundation-shade dataset (collected from Sephora and Ulta, also published by TidyTuesday 2021-03-30). It has 6,816 rows and 107 brands. Columns: `brand, product, url, description, imgSrc, imgAlt, name, specific, colorspace, hex, hue, sat, lightness`.
  - If the file is missing, download it from: `https://raw.githubusercontent.com/rfordatascience/tidytuesday/main/data/2021/2021-03-30/allShades.csv`
  - **Shade label:** `name` and `specific` are each missing in about 27% of rows. Build a display label as `specific` + `name` (whichever exist), falling back to `description`.
  - Drop rows with no `hex`.
- **Scope of data:** keep only the **top 20 brands by number of shades**. Within those brands, keep every product.
- **Matching method:** convert each hex to CIELAB and measure color difference with **CIEDE2000 (ΔE)**. Use `scikit-image` (`skimage.color.rgb2lab`, `skimage.color.deltaE_ciede2000`); don't hand-roll the color math.
- **Confidence tiers:** ΔE < 3 = "Close match"; 3 to 6 = "Good match, check in daylight"; > 6 = "No close match in this product."
- **Business context:** our spec sheet Part A (target: 18 to 30-year-old shoppers who switch brands; positioning: brand-neutral). Shade mismatch drives a 23% return rate on foundation and concealer, and 41% of female shoppers struggle to find their shade (56% among women with darker skin tones).

## S: Style

- **Code:** plain, readable Python with short comments. Separate files: `data.py` (load and clean), `matcher.py` (matching logic, no Streamlit imports), `app.py` (UI only). Pin versions in `requirements.txt`.
- **UI:** clean and minimal. One page. Large color swatches, the shade name under each, the ΔE score and confidence label in plain English. No jargon on screen. Say "color difference", not "CIEDE2000".
- **Labeling:** a small footer: "Shade data: The Pudding / Sephora & Ulta swatches (2021). Swatch colors are approximate. Sample before buying."
- **Neutrality:** never rank, favor or promote a brand. Results are ordered by color difference only.

## P: Process

Work in this order. **Pause after each step and wait for my review before continuing.**

1. **Plan.** Read this prompt fully. Reply with: the architecture (input → processing → output), the file list, and any questions. Don't write code yet.
2. **Module 1: Data.** Load, clean and filter to the top 20 brands. Print a summary (rows, brands, products, missing labels). Save nothing to the original CSV.
3. **Module 2: Matcher.** Write `match(source_row, target_product) → best match, lighter alt, deeper alt, ΔE, confidence`. Lighter/deeper = the nearest shades in the target product with higher/lower L* than the best match. Run the tests in Expectations against it and show the results.
4. **Module 3: Streamlit UI.** Dropdowns (brand → product → shade, then target brand → product), result card with swatches. Run it locally and tell me the command.
5. **Module 4: Feedback log.** Under each result, "Did this match? 👍 / 👎" appends a row to `feedback.csv` (timestamp, source shade, target shade, ΔE, answer). Show a running count of matches logged.
6. **Final check.** Re-run all tests, confirm the app starts cleanly from a fresh terminal, and write a short `README.md` (how to install and run).

**Trace (required):** Automatically log every user prompt, system response, rule update, and test result in a project trace file for future reference and debugging. Use `TRACE.md`, append-only, with a dated entry per step: what was asked, what was built, what changed, test results. Leave a blank "Steering / Verification (human)" line under each entry for us to fill in.

## E: Expectations

### Design and behavior rules (never delete or ignore these)

| ID | Rule |
|---|---|
| R-DATA-01 | Only shades that exist in `allShades.csv` may be shown. Never invent a shade. |
| R-MATCH-01 | The best match is the lowest ΔE shade in the chosen target product. |
| R-CONF-01 | Every result shows a confidence label from the ΔE tiers. |
| R-NOMATCH-01 | If the best ΔE > 6, say "No close match in this product" and still show the nearest shade, clearly labeled. |
| R-NEUTRAL-01 | No brand is promoted; order results by ΔE only. |
| R-UX-01 | Source and result swatches are shown side by side with their shade names. |
| R-SRC-01 | The data-source and "colors are approximate" footer is always visible. |
| R-FB-01 | Each 👍/👎 click writes exactly one row to `feedback.csv`. |

### Tests (show pass/fail for each)

**Positive tests**
- **TC-MATCH-01** (R-MATCH-01): Translating a shade into its own product returns that same shade with ΔE = 0.
- **TC-MATCH-02** (R-MATCH-01, R-CONF-01): FENTY BEAUTY by Rihanna, Pro Filt'r Soft Matte Longwear Foundation shade 300 → Clinique Even Better Makeup Broad Spectrum SPF 15 returns a shade with ΔE < 6 and a confidence label.
- **TC-ALT-01** (R-MATCH-01): The lighter alternative has higher L* and the deeper alternative has lower L* than the best match, unless none exists, in which case show "None in this product."
- **TC-FB-01** (R-FB-01): One 👍 click adds exactly one row to `feedback.csv`.

**Red-team / edge-case tests**
- **RT-NOMATCH-01** (R-NOMATCH-01): Take the deepest shade in the full top-20 set and translate it into the product with the lightest deepest shade. The app shows the "No close match" message, not a false "Close match."
- **RT-LABEL-01** (R-DATA-01, R-UX-01): A row with missing `name` and `specific` still shows a readable label (from `description`) and never shows "nan."
- **RT-EMPTY-01** (R-UX-01): Nothing is shown until both the source shade and target product are chosen. No crash on partial input.

### Definition of done
- `pip install -r requirements.txt` then `streamlit run app.py` works on a fresh machine.
- All tests above pass and are recorded in `TRACE.md`.
- No out-of-scope features were added.
- If anything in this prompt is ambiguous, ask me instead of guessing.
