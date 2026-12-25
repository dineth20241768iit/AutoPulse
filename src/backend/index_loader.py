import csv
import os
from collections import Counter
from inflation import read_ccpi, to_real

BASE_MONTH = "2022-01"   # index is 100 in this month
MIN_LISTINGS = 100   # same limit the price index script uses

# our segment name -> column in price_index_monthly.csv
SEGMENTS = {
    "all": "index_all",
    "economy": "index_seg_economy",
    "hybrid_ev": "index_seg_hybrid_ev",
    "luxury": "index_seg_luxury",
    "suv": "index_seg_suv",
}

def read_csv(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))

def count_listings(data_dir):
    """Count the ads behind each segment and month. Empty if the file is not there."""
    path = os.path.join(data_dir, "listings_clean.csv")
    if not os.path.exists(path):
        return Counter()
    # small model groups are left out of the index, so skip them here too
    return Counter((r["segment"], r["year_month"]) for r in read_csv(path)
                   if r["small_model_group"] != "True")

def load_index(data_dir):
    """Turn the wide CSV (one column per segment) into one row per segment and month."""
    counts = count_listings(data_dir)
    macro_path = os.path.join(data_dir, "macro_monthly.csv")
    ccpi = read_ccpi(macro_path) if os.path.exists(macro_path) else {}
    rows = []
    for line in read_csv(os.path.join(data_dir, "price_index_monthly.csv")):
        month = line["year_month"]
        for segment, column in SEGMENTS.items():
            if not line[column]:
                continue   # no index for this segment in this month
            nominal = float(line[column])
            if segment == "all":
                count = int(line["n_ads"])
            else:
                count = counts[(segment, month)] if counts else None
            low = line["reliable"] != "True" or (count is not None and count < MIN_LISTINGS)
            real = to_real(nominal, month, ccpi, BASE_MONTH)
            if real is not None:
                real = round(real, 2)
            rows.append((segment, month, round(nominal, 2), real, count, int(low), 0))
    return rows
