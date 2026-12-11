"""Load and clean The Pudding's foundation-shade dataset (allShades.csv).

Run `python data.py` to print a summary of the cleaned data.
"""
import re
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from skimage.color import rgb2lab

from .paths import DATA_DIR

CSV_PATH = DATA_DIR / "allShades.csv"
CSV_URL = (
    "https://raw.githubusercontent.com/rfordatascience/tidytuesday/main/"
    "data/2021/2021-03-30/allShades.csv"
)
TOP_N_BRANDS = 20

# Products removed for data-quality reasons (decisions logged in TRACE.md, Steps 1 and 5c).
EXCLUDED_PRODUCTS = {
    ("Clinique", "Almost Powder Makeup"): "broken swatches: all 6 are near-white, even 'Deep'",
    ("Clinique", "Superbalanced Makeup"): "broken swatches: 10 of 11 are near-white and colorless",
}

# R-DATA-02: a swatch that is both near-white and colorless is a broken scrape, not a shade.
NEAR_WHITE_L = 95   # L* above this is near-white
COLORLESS_C = 3     # chroma below this is colorless (real fair shades have chroma >= 4.4)


def _clean_text(value):
    """Trimmed string with single spaces, or '' for a missing value."""
    if pd.isna(value):
        return ""
    return " ".join(str(value).split())


def build_label(row):
    """Shade label = specific + name (whichever exist), else the description."""
    label = " ".join(p for p in (_clean_text(row.get("specific")), _clean_text(row.get("name"))) if p)
    if not label:
        # Scraped descriptions sometimes end in "selected" (the active swatch on the page).
        label = re.sub(r"\s+selected$", "", _clean_text(row.get("description")))
    return label


def hex_to_lab(hex_codes):
    """Convert '#RRGGBB' strings to an (n, 3) array of CIELAB values (L*, a*, b*)."""
    rgb = np.array([[int(h[i:i + 2], 16) for i in (1, 3, 5)] for h in hex_codes], dtype=float) / 255
    return rgb2lab(rgb)


def _load(path=CSV_PATH):
    """Return (cleaned DataFrame, stats dict). Never writes to an existing CSV."""
    path = Path(path)
    if not path.exists():
        urllib.request.urlretrieve(CSV_URL, path)

    df = pd.read_csv(path)  # pandas reads the dataset's "NA" strings as missing
    stats = {"raw_rows": len(df), "raw_brands": df["brand"].nunique()}

    # 1. Drop rows with a missing or malformed hex.
    df["hex"] = df["hex"].astype("string").str.strip().str.upper()
    valid_hex = df["hex"].str.fullmatch(r"#[0-9A-F]{6}").fillna(False).astype(bool)
    stats["dropped_bad_hex"] = int((~valid_hex).sum())
    df = df[valid_hex]

    # 2. Keep the top 20 brands by number of shades (ties broken alphabetically).
    counts = df.groupby("brand").size().sort_values(ascending=False, kind="stable")
    df = df[df["brand"].isin(counts.head(TOP_N_BRANDS).index)].copy()
    stats["top_brand_rows"] = len(df)

    # 3. Build a readable label; drop any row that still has none.
    no_specific_or_name = df["specific"].isna() & df["name"].isna()
    stats["label_from_description"] = int(no_specific_or_name.sum())
    stats["missing_name"] = int(df["name"].isna().sum())
    stats["missing_specific"] = int(df["specific"].isna().sum())
    df["label"] = df.apply(build_label, axis=1)
    stats["dropped_no_label"] = int((df["label"] == "").sum())
    df = df[df["label"] != ""]

    # 4. Drop exact duplicates, then keep the first swatch for a repeated shade name.
    before = len(df)
    df = df.drop_duplicates(["brand", "product", "label", "hex"])
    stats["dropped_exact_dupes"] = before - len(df)
    before = len(df)
    df = df.drop_duplicates(["brand", "product", "label"])
    stats["dropped_repeat_names"] = before - len(df)

    # 5. Remove products with broken swatch data.
    excluded = df.set_index(["brand", "product"]).index.isin(list(EXCLUDED_PRODUCTS))
    stats["dropped_excluded"] = int(excluded.sum())
    df = df[~excluded]

    # 6. Add CIELAB columns used by the matcher.
    df[["L", "a", "b"]] = hex_to_lab(df["hex"])

    # 7. R-DATA-02: drop near-white, colorless swatches.
    broken = (df["L"] > NEAR_WHITE_L) & (np.hypot(df["a"], df["b"]) < COLORLESS_C)
    stats["dropped_near_white"] = int(broken.sum())
    df = df[~broken]

    # The original row index is kept as a stable shade ID (traceable to the CSV).
    return df[["brand", "product", "label", "hex", "L", "a", "b"]], stats


def load_shades(path=CSV_PATH):
    """Cleaned shades for the top 20 brands with label, hex, L, a, b columns."""
    return _load(path)[0]


def summary(path=CSV_PATH):
    """Print row, brand, product and label counts for the cleaned data."""
    df, s = _load(path)
    products = df.groupby(["brand", "product"]).ngroups
    bad_labels = df["label"].str.contains(r"\bnan\b", case=False) | (df["label"] == "")
    print("Shade data summary")
    print(f"  Raw rows in allShades.csv            {s['raw_rows']:>6,}  ({s['raw_brands']} brands)")
    print(f"  Dropped: missing or bad hex          {s['dropped_bad_hex']:>6,}")
    print(f"  Rows in top {TOP_N_BRANDS} brands              {s['top_brand_rows']:>6,}")
    print(f"  Dropped: no usable label             {s['dropped_no_label']:>6,}")
    print(f"  Dropped: exact duplicates            {s['dropped_exact_dupes']:>6,}")
    print(f"  Dropped: repeated shade name         {s['dropped_repeat_names']:>6,}  (kept first swatch)")
    print(f"  Dropped: excluded products           {s['dropped_excluded']:>6,}")
    for (brand, product), reason in EXCLUDED_PRODUCTS.items():
        print(f"      - {brand} | {product}: {reason}")
    print(f"  Dropped: near-white + colorless      {s['dropped_near_white']:>6,}  "
          f"(R-DATA-02: L* > {NEAR_WHITE_L} and chroma < {COLORLESS_C})")
    print(f"  FINAL: {len(df):,} shades | {df['brand'].nunique()} brands | {products} products")
    print("Labels (in top-brand rows, before dedupe)")
    print(f"  Missing name                         {s['missing_name']:>6,}")
    print(f"  Missing specific                     {s['missing_specific']:>6,}")
    print(f"  Missing both -> description label    {s['label_from_description']:>6,}")
    print(f"  Final labels empty or 'nan'          {int(bad_labels.sum()):>6,}")
    print("Shades per brand (final, alphabetical)")
    for brand, n in sorted(df.groupby("brand").size().items(), key=lambda kv: kv[0].lower()):
        print(f"  {brand:<28}{n:>5}")


if __name__ == "__main__":
    summary()
