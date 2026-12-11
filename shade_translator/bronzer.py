"""Bronzer and contour suggestions from a skin color, using hand-collected Fenty Beauty shades.

Pixel math: the skin color (median of the cheek pixels, in L*a*b*) is turned into one ideal
bronzer color and one ideal contour color, and each is matched to the 2 closest Fenty shades by
color difference (CIEDE2000, the same math as the foundation matcher).

  Bronzer = warmth the sun would add: a shade or two deeper, a little pinker, more golden.
  Contour = a shadow: deeper still, and less pink and less golden (the cool, grayish brown of a
            real shadow), so it reads as depth rather than color.
The numbers live in tuning.py (DEFAULTS) and are re-fitted from user reviews of the picks. The bronzer
depth started from Fenty's own label: Maple Glaze is "medium to medium-deep", i.e. Fenty 260-425.
A bronzer is only suggested if it is deeper than the skin but at most MAX_GAP deeper (Fenty's range
has gaps, so the second-nearest could otherwise jump far too deep; see TRACE.md, "Bronzer picks too deep").
Data: bronzer.csv (colors measured from the brand's swatch squares; approximate).
"""
from pathlib import Path

import pandas as pd

from . import tuning
from .matcher import closest, hex_to_lab
from .paths import DATA_DIR

BRONZER_PATH = DATA_DIR / "bronzer.csv"
COLUMNS = ["brand", "product", "shade", "description", "kind", "hex"]

PICKS = 2  # shades shown for each
# Never suggest a bronzer more than this much deeper (L*) than the skin. If none fits (very fair skin),
# Fenty's lightest bronzer is shown alone, and the app says to apply a sheer layer.
MAX_GAP = 12


def load_bronzers(path=BRONZER_PATH):
    """The bronzer/contour list with L*a*b* columns, or an empty table if the file is missing."""
    if not Path(path).exists():
        return pd.DataFrame(columns=COLUMNS + ["L", "a", "b"])
    df = pd.read_csv(path, dtype=str).fillna("")[COLUMNS]
    df["kind"] = df["kind"].str.strip().str.lower()
    lab = hex_to_lab(df["hex"])
    df["L"], df["a"], df["b"] = lab[:, 0], lab[:, 1], lab[:, 2]
    return df


def ideal_bronzer(skin):
    """The ideal bronzer color (L, a, b) for this skin."""
    return tuning.ideal("bronzer", skin)


def ideal_contour(skin):
    """The ideal contour color (L, a, b) for this skin."""
    return tuning.ideal("contour", skin)


def suggest_bronzer(skin, products, n=PICKS):
    """(ideal color, up to n bronzers closest to it, each with its delta_e). Only bronzers deeper than
    the skin but at most MAX_GAP deeper; if none fits, the single lightest bronzer."""
    ideal = ideal_bronzer(skin)
    bronzers = products[products["kind"] == "bronzer"]
    if bronzers.empty:
        return ideal, closest(ideal, bronzers)
    gap = skin["L"] - bronzers["L"]
    fits = bronzers[(gap > 0) & (gap <= MAX_GAP)]
    if fits.empty:
        return ideal, closest(ideal, bronzers[bronzers["L"] == bronzers["L"].max()], 1)
    return ideal, closest(ideal, fits, n)


def suggest_contour(skin, products, n=PICKS):
    """(ideal color, the n contour shades closest to it, each with its delta_e)."""
    ideal = ideal_contour(skin)
    return ideal, closest(ideal, products[products["kind"] == "contour"], n)
