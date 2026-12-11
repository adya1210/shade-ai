"""Blush suggestions from a skin color, using a small hand-collected list of real Fenty blush shades.

Pixel math, not a lookup table: the skin color (median of the cheek pixels, in L*a*b*) is turned
into three ideal blush colors, a soft, an everyday and a bold flush, and each is matched to the
closest Fenty blush by color difference (CIEDE2000, the same math as the foundation matcher).

  L* (lightness):  a share of the skin's own lightness, so deeper skin gets deeper blush;
  a* (pinkness):   the skin's pinkness plus a fixed boost, since blush adds the color of a flush;
  b* (goldenness): a share of the skin's own goldenness, so warm skin gets peach/coral and
                   cool skin gets pink/berry (the undertone carries through).
The numbers live in tuning.py (DEFAULTS) and are re-fitted from user reviews of the picks.
Data: blush.csv (one row per shade, copied by hand from the brand's site; colors approximate).
"""
import math
from pathlib import Path

import pandas as pd

from . import tuning
from .matcher import closest, hex_to_lab
from .paths import DATA_DIR

BLUSH_PATH = DATA_DIR / "blush.csv"
COLUMNS = ["brand", "product", "shade", "description", "family", "intensity", "hex"]

# Skin depth from L* (cutoffs sit near the dataset's quartiles: 58 / 71 / 79). Used for the caption.
DEPTHS = [(78, "fair"), (64, "medium"), (50, "tan"), (-1, "deep")]
# Undertone from hue angle atan2(b*, a*) in degrees (dataset's middle third is ~58-66).
COOL_BELOW, WARM_ABOVE = 58, 66

# The ideal blushes: (name in tuning.py, name on screen). Each is deeper, pinker and less golden
# than the last: L* = share of the skin's, a* = skin's + a boost, b* = share of the skin's.
IDEALS = [("blush_soft", "Soft flush"), ("blush_everyday", "Everyday"), ("blush_bold", "Bold")]


def skin_profile(shade):
    """(depth, undertone) for a shade row with L, a, b."""
    depth = next(name for cutoff, name in DEPTHS if shade["L"] >= cutoff)
    hue = math.degrees(math.atan2(shade["b"], shade["a"]))
    undertone = "cool" if hue < COOL_BELOW else "warm" if hue > WARM_ABOVE else "neutral"
    return depth, undertone


def ideal_blushes(skin):
    """[(name, (L, a, b))]: the three ideal blush colors for this skin."""
    params = tuning.load_state()["params"]
    return [(name, tuning.ideal(kind, skin, params)) for kind, name in IDEALS]


def load_blush(path=BLUSH_PATH):
    """The blush list with L*a*b* columns, or an empty table if the file is missing."""
    if not Path(path).exists():
        return pd.DataFrame(columns=COLUMNS + ["L", "a", "b"])
    df = pd.read_csv(path, dtype=str).fillna("")[COLUMNS]
    for col in ("family", "intensity"):
        df[col] = df[col].str.strip().str.lower()
    lab = hex_to_lab(df["hex"])
    df["L"], df["a"], df["b"] = lab[:, 0], lab[:, 1], lab[:, 2]
    return df


def suggest_blush(skin, blushes):
    """(depth, undertone, picks). picks has one row per ideal color that found a shade: the ideal's
    name, tuning kind and color (ideal, ideal_kind, ideal_lab) plus the closest Fenty blush and its
    delta_e. Each blush is used once, so a later ideal takes its next-closest shade instead of repeating one."""
    depth, undertone = skin_profile(skin)
    picks, left = [], blushes
    for (kind, _), (name, lab) in zip(IDEALS, ideal_blushes(skin)):
        best = closest(lab, left)
        if best.empty:
            break
        row = best.iloc[0]
        picks.append(row.to_dict() | {"ideal": name, "ideal_kind": kind, "ideal_lab": lab})
        left = left.drop(index=row.name)
    return depth, undertone, pd.DataFrame(picks)
