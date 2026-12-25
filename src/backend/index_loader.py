import csv
import os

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

def load_index(data_dir):
    """Turn the wide CSV (one column per segment) into one row per segment and month."""
    rows = []
    for line in read_csv(os.path.join(data_dir, "price_index_monthly.csv")):
        month = line["year_month"]
        for segment, column in SEGMENTS.items():
            if not line[column]:
                continue   # no index for this segment in this month
            nominal = float(line[column])
            count = int(line["n_ads"]) if segment == "all" else None
            low = line["reliable"] != "True"
            rows.append((segment, month, round(nominal, 2), None, count, int(low), 0))
    return rows
