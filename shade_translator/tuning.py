"""Feedback-tuned numbers for the blush, bronzer and contour pixel math (no Streamlit imports).

Each ideal color is worked out from the skin color one channel at a time: lightness (L*),
pinkness (a*) and goldenness (b*). A channel is either
    "scale": ideal = skin x number     (e.g. blush lightness = 92% of the skin's)
    "shift": ideal = skin + number     (e.g. bronzer lightness = skin - 7)
The numbers start at DEFAULTS and live in tuning.json once tuned.

Reviews come from the app's "Did this match?" 👍 / 👎. A 👍 counts every blush / bronzer / contour pick
shown as "Just right". A 👎 asks what was off, item by item: any of Too light / Too dark / Too pink /
Not pink enough / Too golden / Not golden enough (several at once is fine, e.g. "Too dark; Too pink");
picks left blank count as "Just right". Each pick is one row in cheek_feedback.csv: the skin color,
the ideal color, the shade shown, the answer.

Tuning, every TUNE_EVERY new reviews (the app runs it by itself, or run this file):
  1. The color each reviewer wanted = the shown shade's color, moved NUDGE the way they asked
     ("Too dark" -> NUDGE lighter; "Too dark; Too pink" -> lighter and less pink;
     "Just right" -> the shade itself). This does not depend on the
     numbers in use when the review was given, so every review ever logged counts.
  2. For each ideal (soft / everyday / bold blush, bronzer, contour) with at least MIN_REVIEWS reviews,
     each number is fitted to those wanted colors by least squares.
  3. The numbers move LEARNING_RATE of the way toward the fit, never more than MAX_STEP per tune,
     so a few odd reviews can't swing the results. The old numbers are kept for --undo.

Run:  python tuning.py            status, and tunes if TUNE_EVERY new reviews are waiting
      python tuning.py --dry-run  show what a tune would change right now; change nothing
      python tuning.py --force    tune now, whatever the count
      python tuning.py --undo     go back to the numbers before the last tune
"""
import argparse
import copy
import csv
import json
import os
import tempfile
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .paths import DATA_DIR

TUNING_PATH = DATA_DIR / "tuning.json"
REVIEWS_PATH = DATA_DIR / "cheek_feedback.csv"

CHANNELS = ("L", "a", "b")
# How each ideal is built from the skin color: one entry per channel (L*, a*, b*). Not tuned.
FORM = {
    "blush_soft": ("scale", "shift", "scale"),
    "blush_everyday": ("scale", "shift", "scale"),
    "blush_bold": ("scale", "shift", "scale"),
    "bronzer": ("shift", "shift", "shift"),
    "contour": ("shift", "scale", "scale"),
}
# Starting numbers, before any reviews.
DEFAULTS = {
    "blush_soft": {"L": 0.92, "a": 18, "b": 0.75},
    "blush_everyday": {"L": 0.83, "a": 25, "b": 0.60},
    "blush_bold": {"L": 0.72, "a": 32, "b": 0.45},
    "bronzer": {"L": -7, "a": 1, "b": 4},
    "contour": {"L": -15, "a": 0.8, "b": 0.6},
}
# Review answers, and which way each says the reviewer wanted the color to move in (L*, a*, b*).
ANSWERS = {
    "Just right": (0, 0, 0),
    "Too light": (-1, 0, 0),
    "Too dark": (1, 0, 0),
    "Too pink": (0, -1, 0),
    "Not pink enough": (0, 1, 0),
    "Too golden": (0, 0, -1),
    "Not golden enough": (0, 0, 1),
}
JUST_RIGHT = "Just right"
PROBLEMS = [a for a in ANSWERS if a != JUST_RIGHT]   # what a 👎 can say was off
OPPOSITES = [("Too light", "Too dark"), ("Too pink", "Not pink enough"), ("Too golden", "Not golden enough")]
SEPARATOR = "; "  # several problems in one answer: "Too dark; Too pink"

TUNE_EVERY = 1000     # new reviews needed before the numbers are re-fitted
MIN_REVIEWS = 30      # an ideal with fewer reviews than this keeps its numbers
NUDGE = 5             # L*a*b* units a "too ..." answer moves the wanted color (about one shade)
LEARNING_RATE = 0.5   # share of the way toward the fitted number moved per tune
MAX_STEP = {"scale": 0.05, "shift": 3}   # largest change to one number in one tune
LIMITS = {"scale": (0.2, 1.6), "shift": (-40, 40)}  # numbers never leave these ranges

REVIEW_COLUMNS = ["timestamp", "kind", "skin_L", "skin_a", "skin_b", "ideal_L", "ideal_a", "ideal_b",
                  "shade", "shade_L", "shade_a", "shade_b", "answer"]


# ---------- Current numbers ----------

def _fresh_state():
    return {"params": copy.deepcopy(DEFAULTS), "reviews_used": 0, "history": []}


@lru_cache(maxsize=8)
def _read_state(path, _modified):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def load_state(path=None):
    """{"params", "reviews_used", "history"} from tuning.json, or the defaults if there is none yet.
    Any ideal or number missing from the file falls back to its default."""
    path = Path(path or TUNING_PATH)
    if not path.exists():
        return _fresh_state()
    state = copy.deepcopy(_read_state(str(path), path.stat().st_mtime_ns))
    params = copy.deepcopy(DEFAULTS)
    for kind, numbers in state.get("params", {}).items():
        if kind in params:
            params[kind].update({c: float(v) for c, v in numbers.items() if c in CHANNELS})
    return {"params": params, "reviews_used": int(state.get("reviews_used", 0)),
            "history": state.get("history", [])}


def save_state(state, path=None):
    """Write tuning.json in one step, so a reader never sees half a file."""
    path = Path(path or TUNING_PATH)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)
    os.replace(tmp, path)


def ideal(kind, skin, params=None):
    """The ideal color (L, a, b) of one kind ("blush_soft", "bronzer", ...) for a skin row with L, a, b."""
    numbers = (params or load_state()["params"])[kind]
    return tuple(float(skin[c]) * numbers[c] if form == "scale" else float(skin[c]) + numbers[c]
                 for c, form in zip(CHANNELS, FORM[kind]))


# ---------- Reviews ----------

def answer_text(problems):
    """The answer for a list of problems: "Just right" if none, else e.g. "Too dark; Too pink"."""
    return SEPARATOR.join(problems) if problems else JUST_RIGHT


def conflict(problems):
    """The first pair of opposite problems both chosen (e.g. Too light and Too dark), or None."""
    return next((pair for pair in OPPOSITES if set(pair) <= set(problems)), None)


def is_valid(answer):
    """True for "Just right" or one or more known problems with no opposites."""
    parts = str(answer).split(SEPARATOR)
    if answer == JUST_RIGHT:
        return True
    return all(p in PROBLEMS for p in parts) and len(set(parts)) == len(parts) and conflict(parts) is None


def direction(answer):
    """(L*, a*, b*) direction an answer asks for: the sum of its problems' directions."""
    return tuple(np.sum([ANSWERS[p] for p in str(answer).split(SEPARATOR)], axis=0))


def log_review(kind, skin, ideal_lab, shade, answer, path=None):
    """Append one review. shade: a product row with shade, L, a, b.
    answer: "Just right", one problem, or a list of problems."""
    if not isinstance(answer, str):
        answer = answer_text(list(answer))
    if kind not in FORM or not is_valid(answer):
        raise ValueError(f"Unknown review: {kind!r}, {answer!r}")
    path = Path(path or REVIEWS_PATH)
    is_new = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(REVIEW_COLUMNS)
        writer.writerow([datetime.now().isoformat(timespec="seconds"), kind,
                         *(f"{float(skin[c]):.2f}" for c in CHANNELS),
                         *(f"{float(v):.2f}" for v in ideal_lab),
                         shade["shade"], *(f"{float(shade[c]):.2f}" for c in CHANNELS), answer])


def load_reviews(path=None):
    """Every review logged so far (an empty table if there are none)."""
    path = Path(path or REVIEWS_PATH)
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame(columns=REVIEW_COLUMNS)
    df = pd.read_csv(path, dtype={"kind": str, "shade": str, "answer": str})
    return df[df["kind"].isin(FORM.keys()) & df["answer"].map(is_valid)]


def wanted_colors(reviews):
    """(n, 3) array: the color each reviewer wanted, the shade shown moved NUDGE the way they asked."""
    shown = reviews[["shade_L", "shade_a", "shade_b"]].to_numpy(dtype=float)
    moves = np.array([direction(a) for a in reviews["answer"]], dtype=float).reshape(-1, 3)
    return shown + NUDGE * moves


# ---------- Tuning ----------

def fit(reviews, params):
    """New numbers fitted to the reviews (see the top of this file). Ideals with too few reviews keep theirs."""
    new = copy.deepcopy(params)
    for kind, rows in reviews.groupby("kind"):
        if kind not in FORM or len(rows) < MIN_REVIEWS:
            continue
        skin = rows[["skin_L", "skin_a", "skin_b"]].to_numpy(dtype=float)
        want = wanted_colors(rows)
        for i, (c, form) in enumerate(zip(CHANNELS, FORM[kind])):
            x, y = skin[:, i], want[:, i]
            if form == "scale":
                if x @ x == 0:
                    continue
                best = float(x @ y / (x @ x))   # least squares for want = skin x number
            else:
                best = float(np.mean(y - x))    # least squares for want = skin + number
            old = params[kind][c]
            step = float(np.clip(LEARNING_RATE * (best - old), -MAX_STEP[form], MAX_STEP[form]))
            new[kind][c] = round(float(np.clip(old + step, *LIMITS[form])), 4)
    return new


def maybe_tune(force=False, dry_run=False, tuning_path=None, reviews_path=None):
    """Re-fit the numbers if TUNE_EVERY new reviews are waiting (or force). Returns (old, new) params
    if it tuned (or would have, with dry_run), else None."""
    state = load_state(tuning_path)
    reviews = load_reviews(reviews_path)
    if not force and len(reviews) - state["reviews_used"] < TUNE_EVERY:
        return None
    old = state["params"]
    new = fit(reviews, old)
    if not dry_run:
        counts = reviews["kind"].value_counts().to_dict()
        state["history"].append({"timestamp": datetime.now().isoformat(timespec="seconds"),
                                 "reviews": len(reviews), "reviews_per_kind": counts, "before": old})
        save_state({"params": new, "reviews_used": len(reviews), "history": state["history"]}, tuning_path)
    return old, new


def undo(tuning_path=None):
    """Go back to the numbers before the last tune. Returns the restored params, or None if never tuned."""
    state = load_state(tuning_path)
    if not state["history"]:
        return None
    last = state["history"].pop()
    # reviews_used stays, so the same reviews don't immediately re-tune.
    save_state({"params": last["before"], "reviews_used": state["reviews_used"],
                "history": state["history"]}, tuning_path)
    return last["before"]


def _show_changes(old, new):
    for kind in FORM:
        changes = [f"{c}: {old[kind][c]:g} -> {new[kind][c]:g}" for c in CHANNELS if old[kind][c] != new[kind][c]]
        print(f"  {kind:15s} {', '.join(changes) if changes else 'no change'}")


def main():
    parser = argparse.ArgumentParser(description="Tune the blush/bronzer/contour math from reviews.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dry-run", action="store_true", help="show what a tune would change now; change nothing")
    group.add_argument("--force", action="store_true", help="tune now, whatever the count")
    group.add_argument("--undo", action="store_true", help="go back to the numbers before the last tune")
    args = parser.parse_args()

    if args.undo:
        print("Restored the previous numbers." if undo() else "Nothing to undo: never tuned.")
        return
    state, reviews = load_state(), load_reviews()
    waiting = len(reviews) - state["reviews_used"]
    print(f"Reviews: {len(reviews)} logged, {waiting} new since the last tune (tunes every {TUNE_EVERY}).")
    if len(reviews):
        print("Per ideal:", ", ".join(f"{k} {n}" for k, n in reviews["kind"].value_counts().items()))
    result = maybe_tune(force=args.force or args.dry_run, dry_run=args.dry_run)
    if result is None:
        print(f"Not tuning yet: {TUNE_EVERY - waiting} more reviews needed (or use --force).")
        return
    print("Would change:" if args.dry_run else "Tuned:")
    _show_changes(*result)


if __name__ == "__main__":
    main()
