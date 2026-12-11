# AGENT.md: instructions for AI coding agents

You are working on **ShadeAI** (originally called Shade Translator), a Streamlit app for a university marketing class (MKTG 4604). It does two things:
- It matches a foundation shade across brands by color difference.
- From a skin color, it suggests Fenty Beauty blush, bronzer and contour.

Humans: see `README.md` for the same setup steps without an agent.

## Set up and run

The app needs **Python 3.12 exactly**. The pinned packages (numpy 1.26, mediapipe, scikit-image 0.24) do not install on 3.13+. Check with `python3.12 --version` (Windows: `py -3.12 --version`). If 3.12 is missing, stop and tell the user how to install it. Do not change the pinned versions to make a newer Python work.

From the project root (quote the path if it contains spaces):

```bash
# Mac / Linux
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Windows
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

If `.venv` already exists and `.venv/bin/python --version` (Windows: `.venv\Scripts\python --version`) reports 3.12, reuse it. If it reports another version, delete it and recreate it.

Start the app:

```bash
streamlit run app.py          # serves http://localhost:8501; stop with Ctrl+C
```

For a check without a browser, run `streamlit run app.py --server.headless true` and confirm that `http://localhost:8501` returns HTTP 200. Then stop the process you started.

## Verify

```bash
python -m pytest -q           # expect: 31 passed
```

All tests must pass before you report that something works. The camera and real file uploads cannot be automated. Say so, and ask the user to check them by hand.

## Architecture

| File | Role | Constraint |
|---|---|---|
| `app.py` | Streamlit UI only | The only file that imports Streamlit |
| `shade_translator/data.py` | Loads and cleans `data/allShades.csv` (top 20 brands, broken swatches removed) | |
| `shade_translator/matcher.py` | CIEDE2000 matching, confidence tiers, `hex_to_lab`, `closest` | No Streamlit |
| `shade_translator/photo.py` | Photo → median cheek color (MediaPipe face mesh, local model in `models/`); falls back to the center box; refuses colors that aren't skin | No Streamlit; never writes the photo to disk |
| `shade_translator/blush.py`, `shade_translator/bronzer.py` | Skin L\*a\*b\* → ideal color(s) → closest Fenty shades from `data/blush.csv` / `data/bronzer.csv` | No Streamlit |
| `shade_translator/tuning.py` | Formula numbers (`DEFAULTS`, overridden by `tuning.json`), the pick-review log (`cheek_feedback.csv`), refit every 1,000 reviews; also a CLI (`python -m shade_translator.tuning`) | No Streamlit |
| `shade_translator/feedback.py` | 👍 / 👎 log (`feedback.csv`) and vote counts | No Streamlit |
| `shade_translator/style.py` | Page CSS and HTML snippets | No Streamlit |
| `shade_translator/paths.py` | `DATA_DIR`, `MODELS_DIR`: use these to find files | |
| `tests/test_shade_translator.py` | All tests | |

Color math uses scikit-image (`rgb2lab`, `deltaE_ciede2000`). Do not hand-roll it.

## Rules you must not break

These come from `docs/PROMPT.md` (section E). Never delete or weaken them, or the tests that check them.

- **R-DATA-01:** only shades that exist in the data files may be shown. Never invent a shade.
- **R-MATCH-01:** the best match is the lowest-ΔE shade in the chosen target product.
- **R-CONF-01 / R-NOMATCH-01:** every result shows a confidence label (<3 Close, 3–6 Good, >6 No close match). Above 6, still show the nearest shade, clearly labeled. A photo result is never "Close match".
- **R-NEUTRAL-01:** no brand is promoted. Order results by color difference only.
- **R-SRC-01:** the data-source / "colors are approximate" footer is always visible.
- **R-FB-01:** each vote writes exactly one row to `feedback.csv`: a 👍 when clicked, a 👎 when its "What was off?" form is sent. Each vote also writes one review per blush/bronzer/contour pick to `cheek_feedback.csv`.
- **Privacy:** photos stay in memory. Nothing but the derived color is ever stored, and no photo or skin data is sent over the network.
- **Out of scope:** user accounts or login, payments, affiliate links, LLM/AI API calls, deployment. Don't add them unless the user explicitly asks.
- On screen, say "color difference", never "CIEDE2000" or "ΔE".

## Data files: handle with care

- `data/allShades.csv`, `data/blush.csv`, `data/bronzer.csv`: source data. Don't edit them unless asked.
- `data/feedback.csv`, `data/cheek_feedback.csv`, `data/tuning.json`: real user data and learned numbers. Never delete, rewrite or reset them unless the user asks. Tests redirect the review log and tuning file to a temporary folder. Keep it that way, and restore `feedback.csv` after any test that writes to it (see the `restore_feedback` fixture).

## When you change something

1. Keep the change as small as possible. Match the existing style: plain Python, short docstrings, named constants for any tuned number.
2. Add or update tests, and run the full suite.
3. **Append** an entry to `docs/TRACE.md`. It is append-only, so never edit old entries. Use the existing format: a `## YYYY-MM-DD · Title` heading, then **Asked**, **Built / Changed**, and **Tests** (with the pass count), ending with a blank `**Steering / Verification (human):**` line for the team to fill in.
4. Update `README.md` if setup, files or behavior changed.
5. If a request is ambiguous, ask instead of guessing.
