# ShadeAI

**It takes your current foundation shade, or a photo of your face, and gives back the closest shade in another brand, plus Fenty Beauty blush, bronzer and contour picks for your skin tone.**

MKTG 4604 Value Generation Project MVP. The app runs entirely on your own computer. It makes no calls to an AI service, and photos never leave the machine.

---

## Run it yourself (no AI needed)

This takes about 5 minutes the first time, mostly downloading packages.

### 1. Install Python 3.12

The app needs **Python 3.12** specifically. The pinned packages do **not** install on Python 3.13 or newer.

Check what you have:

```bash
python3.12 --version        # Mac / Linux
py -3.12 --version          # Windows
```

If that fails, install Python 3.12:
- **Mac:** download the 3.12 installer from [python.org/downloads](https://www.python.org/downloads/), or run `brew install python@3.12`.
- **Windows:** download the 3.12 installer from [python.org/downloads](https://www.python.org/downloads/) and tick **"Add python.exe to PATH"** during install.

### 2. Open a terminal in the project folder

```bash
cd "path/to/shade-translator"
```

Keep the quotes if the folder name has a space in it (for example `"shade-translator 2"`).

### 3. Create a virtual environment and install the packages

**Mac / Linux**
```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

**Windows (Command Prompt or PowerShell)**
```bash
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

When the virtual environment is active, your prompt starts with `(.venv)`.

### 4. Start the app

```bash
streamlit run app.py
```

The app opens in your browser at **http://localhost:8501**. To stop it, press **Ctrl+C** in the terminal.

**Next time,** skip steps 1 and 3. Open a terminal in the folder, activate the environment (`source .venv/bin/activate`, or `.venv\Scripts\activate` on Windows), and run `streamlit run app.py`.

### If something goes wrong

| Problem | Fix |
|---|---|
| `pip install` fails building numpy, pandas or mediapipe | You are probably on Python 3.13+. Delete the `.venv` folder and redo step 3 with Python 3.12. |
| `streamlit: command not found` | The virtual environment isn't active. Run the activate command from step 3. |
| `Port 8501 is already in use` | Another copy is running. Stop it, or run `streamlit run app.py --server.port 8502`. |
| The camera button shows nothing | Allow camera access for your browser in your computer's privacy settings, or upload a photo instead. |

Everything the app needs is in the folder: the shade data (`data/allShades.csv`) and the face model (`models/face_landmarker.task`). No internet connection is needed once the packages are installed.

---

## Or let an AI coding agent set it up

If you use an AI coding assistant (Claude Code, Cursor, GitHub Copilot or similar), point it at **[`AGENT.md`](AGENT.md)**. For example, tell it: *"Read AGENT.md and get this app running."* That file gives the agent the exact setup and verification steps, plus the project rules it must not break if it changes anything.

---

## Using the app

1. **Source: your foundation.** Either pick the brand, product and shade you wear now, or choose *Use a photo of my skin* and take or upload a front-facing photo.
2. **Target: translate to.** Pick the brand and product you want to switch to.
3. **Result:**
   - the closest shade, with a color difference score and a plain-English confidence label;
   - one lighter and one deeper alternative;
   - **3 blush picks** (soft, everyday, bold), worked out from your skin's lightness, pinkness and goldenness;
   - **2 bronzer and 2 contour picks** (bronzers are never more than a couple of shades deeper than your skin; very fair skin gets Fenty's lightest bronzer alone, with a tip to apply it sheer);
   - a **"Did this match?"** 👍 / 👎 for the whole result. 👎 asks *what was off*: for the foundation match and each pick, choose any of *Too light / Too dark / Too pink / Not pink enough / Too golden / Not golden enough*, and leave the rest blank.

**What it can't help with:** it says so instead of guessing for
- a file that isn't a JPG or PNG ("We couldn't read that file");
- a photo with no usable skin color, e.g. all black (it asks for a better photo);
- a photo whose color is nothing like any real skin tone, e.g. a blue or green object ("That photo doesn't look like skin").

If no face is found, it reads the center of the photo and says so on screen. Color alone can't tell skin from a skin-colored surface (a beige wall, wood), so such a photo still gets a result.

---

## What decides each step

The app calls no language model. Each step is decided by a rule, a model or a person:

| Step | What is decided | Decided by |
|---|---|---|
| Find the cheeks in a photo | Where the face and both cheeks are | **Model:** Google MediaPipe Face Landmarker, running locally |
| No face found | Use the center of the photo instead, and say so | **Rule** |
| Is it skin? | Refuse a color further than 8 from every real foundation shade | **Rule** |
| Skin color | Median color of the cheek pixels, ignoring pixels that are too dark (shadow, hair) or too bright (glare) | **Rule** |
| Foundation match | The shade with the smallest color difference (CIEDE2000) in the target product | **Rule** |
| Confidence label | Under 3: "Close match"; 3 to 6: "Good match, check in daylight"; over 6: "No close match". Photos are never labeled "Close match". | **Rule** |
| Ideal blush / bronzer / contour colors | Formulas that adjust the skin's lightness, pinkness and goldenness | **Rule**, with numbers re-fitted from people's reviews |
| Which Fenty shades to show | The closest Fenty shades to each ideal color; bronzers at most 12 L\* deeper than the skin | **Rule** |
| Was it right? | 👍 / 👎 on the whole result; after 👎, what was off with each item | **Person** |
| Re-tune the formulas | Every 1,000 new pick reviews (one per pick per vote), within capped steps | **Rule**, from **people's** reviews; a person can undo it |

---

## Tuning from reviews

Every 👍 / 👎 also reviews the blush, bronzer and contour picks. A 👍 counts each pick as *Just right*. After a 👎, each pick gets whatever was chosen for it, e.g. *Too dark; Too pink*; picks left blank count as *Just right*. Each pick's review becomes a row in `data/cheek_feedback.csv`. The foundation match's answer, and what was off with it, go to `data/feedback.csv`.

Every 1,000 new reviews, the app re-fits the formula numbers by itself and saves them to `data/tuning.json`. Delete that file to go back to the defaults in `shade_translator/tuning.py`. You can also run the tuning by hand:

```bash
python -m shade_translator.tuning            # status; tunes if 1,000 new reviews are waiting
python -m shade_translator.tuning --dry-run  # show what a tune would change, change nothing
python -m shade_translator.tuning --force    # tune now
python -m shade_translator.tuning --undo     # go back to the numbers before the last tune
```

Each review is read as "the color I wanted is the shade shown, nudged the way I said." Each number is fitted to those colors. It then moves only halfway there, by a small capped amount per tune, so a few odd reviews can't swing the results. An ideal color with fewer than 30 reviews keeps its numbers.

---

## Tests

With the virtual environment active:

```bash
python -m pytest -v
```

This runs 31 automated tests, named after the test IDs in `docs/PROMPT.md` and the trace (for example `TC_MATCH_02`, `RT_NOMATCH_01`, `RT_PRIV_01`). The camera and a real file upload can't be automated, so check those by hand in the running app.

---

## Files

```
app.py                    Streamlit page (UI only); run with `streamlit run app.py`
shade_translator/         The app's logic, as a Python package
data/                     Shade data and the app's logs
models/                   Face model used offline
tests/                    Automated tests
docs/                     Build prompt and build log
.streamlit/config.toml    Light theme and accent color
pyproject.toml            Project metadata and pytest settings
requirements.txt          Pinned packages
AGENT.md                  Setup and working instructions for AI coding agents
```

| File | What it does |
|---|---|
| `app.py` | The Streamlit page (UI only) |
| `shade_translator/data.py` | Loads and cleans `data/allShades.csv`. `python -m shade_translator.data` prints a summary. |
| `shade_translator/matcher.py` | Finds the closest shade by color difference (CIEDE2000) |
| `shade_translator/photo.py` | Reads a skin color from a photo, in memory: both cheeks if a face is found, else the center of the photo |
| `shade_translator/blush.py` | Works out 3 ideal blush colors (soft, everyday, bold) and matches each to the closest Fenty blush |
| `shade_translator/bronzer.py` | Works out one ideal bronzer and one ideal contour color and shows the 2 closest Fenty shades of each |
| `shade_translator/tuning.py` | The formula numbers, the pick reviews, and the script that re-fits the numbers from them |
| `shade_translator/feedback.py` | Appends 👍 / 👎 answers to `data/feedback.csv` |
| `shade_translator/style.py` | Page styling |
| `shade_translator/paths.py` | Where the data and model folders are |
| `data/blush.csv`, `data/bronzer.csv` | Hand-collected Fenty Beauty shades (colors approximate) |
| `data/allShades.csv` | Foundation shade data |
| `data/feedback.csv`, `data/cheek_feedback.csv`, `data/tuning.json` | Votes, pick reviews and tuned numbers, written by the app |
| `models/face_landmarker.task` | Google MediaPipe face model, used offline to find the cheeks |
| `tests/test_shade_translator.py` | All tests |
| `docs/PROMPT.md` | The original build prompt, with the design rules (R-…) and test IDs |
| `docs/TRACE.md` | Step-by-step build log, with decisions, test results and human steering/verification |
| `AGENT.md` | Setup and working instructions for AI coding agents |

---

## Data and privacy

- **Shade data:** The Pudding's foundation-shade dataset (Sephora and Ulta swatches, 2021; TidyTuesday 2021-03-30). The app uses the top 20 brands (3,355 shades, 148 products) after removing broken swatches; see `docs/TRACE.md`. If `data/allShades.csv` is missing, the app downloads it.
- **Color accuracy:** swatch colors are approximate. Sample before buying.
- **Photos:** photos are processed in memory and never saved. Face detection runs locally, and the photo is never sent anywhere.
- **Match votes:** `data/feedback.csv` is created on the first 👍 / 👎 click. For photo users it stores only `photo` plus the color read from the photo.
- **Pick reviews:** `data/cheek_feedback.csv` is created on the first 👍 / 👎. It stores the skin color as three numbers (L\*a\*b\*), never the photo.
