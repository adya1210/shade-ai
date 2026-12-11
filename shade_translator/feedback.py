"""Append-only log of "Did this match?" answers (no Streamlit imports)."""
import csv
import os
import tempfile
from datetime import datetime
from pathlib import Path

from .paths import DATA_DIR

FEEDBACK_PATH = DATA_DIR / "feedback.csv"
# problems: for a "no", what was off with the foundation match (e.g. "Too dark; Too pink").
COLUMNS = ["timestamp", "source_shade", "target_shade", "delta_e", "answer", "problems"]


def describe(shade):
    """One-line shade name for the log: brand | product | label."""
    return f"{shade['brand']} | {shade['product']} | {shade['label']}"


def _add_missing_columns(path):
    """A log written before the problems column existed gets that column (blank in old rows)."""
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.reader(f))
    if not rows or rows[0] == COLUMNS:
        return
    old = [dict(zip(rows[0], row)) for row in rows[1:]]
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        writer.writerows([row.get(c, "") for c in COLUMNS] for row in old)
    os.replace(tmp, path)


def log_feedback(source_shade, target_shade, delta_e, answer, problems="", path=FEEDBACK_PATH):
    """Append exactly one row. The header is written only when the file is new."""
    path = Path(path)
    is_new = not path.exists() or path.stat().st_size == 0
    if not is_new:
        _add_missing_columns(path)
    with path.open("a", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        if is_new:
            writer.writerow(COLUMNS)
        writer.writerow([
            datetime.now().isoformat(timespec="seconds"),
            source_shade,
            target_shade,
            f"{delta_e:.2f}",
            answer,
            problems,
        ])


def count_feedback(path=FEEDBACK_PATH):
    """Number of answers logged so far (rows minus the header)."""
    path = Path(path)
    if not path.exists():
        return 0
    with path.open(newline="", encoding="utf-8") as f:
        return max(sum(1 for _ in csv.reader(f)) - 1, 0)


def votes(target_shade, source_shade=None, path=FEEDBACK_PATH):
    """(yes votes, total votes) for a match. With source_shade, only that exact source -> target pair;
    with source_shade=None, every vote on target_shade whose source was a photo."""
    path = Path(path)
    if not path.exists():
        return 0, 0
    with path.open(newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("target_shade") == target_shade]
    if source_shade is None:
        rows = [r for r in rows if r.get("source_shade", "").startswith("photo ")]
    else:
        rows = [r for r in rows if r.get("source_shade") == source_shade]
    return sum(r.get("answer") == "yes" for r in rows), len(rows)


def votes_text(yes, total, from_photo):
    """Plain-English summary of past votes for this match."""
    who = "people matched to this shade from a photo" if from_photo else "people with your shade"
    if total == 0:
        return f"No votes yet from {who}. Be the first to tell us."
    person = "person" if total == 1 else "people"
    if from_photo:
        return f"{yes} of {total} {person} matched to this shade from a photo said it matched."
    return f"{yes} of {total} {person} with your shade said this matched."
