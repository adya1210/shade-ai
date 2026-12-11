"""Find the closest shade in a target product (no Streamlit imports here)."""
import numpy as np
from skimage.color import deltaE_ciede2000

CLOSE = "Close match"
GOOD = "Good match, check in daylight"
NO_MATCH = "No close match in this product"


def confidence(delta_e):
    """Plain-English confidence label for a color difference (ΔE)."""
    if delta_e < 3:
        return CLOSE
    if delta_e <= 6:
        return GOOD
    return NO_MATCH


def match(source_row, target_shades):
    """Match one shade into a target product.

    source_row:    one shade (a row from data.load_shades()).
    target_shades: every shade in the chosen target product.
    Returns a dict with best, lighter, deeper (shade rows, or None if there is
    no such shade), delta_e and confidence. Each returned row carries its own
    delta_e. Shades are ranked by color difference only.
    """
    if target_shades.empty:
        raise ValueError("Target product has no shades.")

    lab = ["L", "a", "b"]
    source_lab = np.tile(source_row[lab].to_numpy(dtype=float), (len(target_shades), 1))
    delta_e = deltaE_ciede2000(source_lab, target_shades[lab].to_numpy(dtype=float))

    # Rank by color difference; ties keep dataset order.
    ranked = target_shades.assign(delta_e=delta_e).sort_values("delta_e", kind="stable")
    best = ranked.iloc[0]

    # Alternatives: the closest-colored shade that is lighter / deeper than the best match.
    lighter = ranked[ranked["L"] > best["L"]]
    deeper = ranked[ranked["L"] < best["L"]]

    return {
        "best": best,
        "lighter": lighter.iloc[0] if len(lighter) else None,
        "deeper": deeper.iloc[0] if len(deeper) else None,
        "delta_e": float(best["delta_e"]),
        "confidence": confidence(best["delta_e"]),
    }


def hex_to_lab(hexes):
    """['#RRGGBB', ...] -> an (n, 3) array of L*a*b* colors."""
    from skimage.color import rgb2lab
    hexes = list(hexes)
    if not hexes:
        return np.empty((0, 3))
    rgb = np.array([[int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)] for h in hexes])
    return rgb2lab(rgb.reshape(1, -1, 3)).reshape(-1, 3)


def closest(target_lab, rows, n=1):
    """The n rows (with L, a, b columns) closest in color to target_lab, each with its delta_e."""
    if rows.empty:
        return rows.assign(delta_e=[])
    labs = rows[["L", "a", "b"]].to_numpy(dtype=float)
    diffs = deltaE_ciede2000(labs, np.broadcast_to(np.asarray(target_lab, dtype=float), labs.shape))
    return rows.assign(delta_e=diffs).sort_values("delta_e", kind="stable").head(n)
