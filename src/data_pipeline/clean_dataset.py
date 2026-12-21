"""Clean listings.csv into listings_clean.csv: the modelling sample.

Every rule below is applied in order and logged (rows dropped / values nulled) to
data/processed/cleaning_log.csv, so the report can quote exact counts.

Usage (repo root):
    uv run python src/data_pipeline/clean_dataset.py
Input : data/processed/listings.csv          (from build_dataset.py)
Output: data/processed/listings_clean.csv, data/processed/cleaning_log.csv
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"

START_MONTH = "2016-12"        # first month the macro table covers
MIN_PRICE = 200_000            # below this it is a deposit, a part or a typo
MAX_PRICE = 500_000_000
MIN_YEAR = 1960                # vintage/classic cars follow a different market
MAX_KM = 500_000               # above this it is a placeholder (111111111, 99999999 ...)
MIN_MODEL_ADS = 20             # make+model groups smaller than this are kept but flagged
REPOST_DAYS = 60               # same car, same price re-posted within this window = one listing
PLACEHOLDER_KM = re.compile(r"^(\d)\1{3,}$")  # 1111, 99999, 111111 ...

log = []


def step(df, name, mask_drop=None, note=""):
    """Drop rows where mask_drop is True and record the count."""
    n = int(mask_drop.sum()) if mask_drop is not None else 0
    log.append({"step": name, "rows_before": len(df), "rows_dropped": n, "rows_after": len(df) - n, "note": note})
    return df[~mask_drop] if mask_drop is not None else df


def null_values(df, name, col, mask, note=""):
    n = int((mask & df[col].notna()).sum())
    df.loc[mask, col] = np.nan
    log.append({"step": name, "rows_before": len(df), "rows_dropped": 0, "rows_after": len(df),
                "note": f"{col} set to null on {n} rows. {note}".strip()})
    return df


def clean(L: pd.DataFrame) -> pd.DataFrame:
    L = L.copy()
    L["posted_year"] = L.year_month.str[:4].astype(int)
    log.append({"step": "input", "rows_before": len(L), "rows_dropped": 0, "rows_after": len(L), "note": "listings.csv"})

    L = step(L, "date range", L.year_month < START_MONTH, f"posted before {START_MONTH} (macro data starts there)")
    L = step(L, "no make/model/year", L.make.isna() | L.model.isna() | L.year.isna(), "title could not be parsed")
    L = step(L, "no price", L.price_lkr.isna(), "Negotiable / rent / per-month / missing price")
    L = step(L, "price out of range", (L.price_lkr < MIN_PRICE) | (L.price_lkr > MAX_PRICE),
             f"outside Rs {MIN_PRICE:,}-{MAX_PRICE:,}")
    L = step(L, "manufacture year out of range", (L.year < MIN_YEAR) | (L.year > L.posted_year + 1),
             f"before {MIN_YEAR} or after the posting year + 1")

    km = L.mileage_km
    junk_km = (km > MAX_KM) | km.fillna(-1).astype("int64").astype(str).str.match(PLACEHOLDER_KM)
    L = null_values(L, "placeholder mileage", "mileage_km", junk_km, f"> {MAX_KM:,} km or repeated digits")
    zero_old = (L.mileage_km == 0) & (L.year < L.posted_year - 1)
    L = null_values(L, "zero mileage on old car", "mileage_km", zero_old, "0 km on a car 2+ years old")

    L = step(L, "price outlier flag", L.price_is_outlier.astype(bool),
             "> 3x or < 1/3 of the make+model+year median (from build_dataset.py)")

    # Re-posts: same source, same title, price and mileage, posted within REPOST_DAYS -> keep the earliest.
    L["posted_date"] = pd.to_datetime(L.posted_date)
    L = L.sort_values("posted_date")
    L["km_key"] = L.mileage_km.fillna(-1)
    key = ["source", "title", "price_lkr", "km_key"]
    gap = L.groupby(key, dropna=False).posted_date.diff().dt.days
    L = step(L, "re-posted ads", gap.notna() & (gap <= REPOST_DAYS),
             f"same source+title+price+mileage within {REPOST_DAYS} days")

    # Cross-posts: same car on both sites in the same month -> keep the ikman copy.
    xkey = ["make", "model", "year", "price_lkr", "year_month", "km_key"]
    L = L.sort_values(["source"])  # ikman sorts before riyasewana
    dup = L.duplicated(xkey, keep="first") & L.mileage_km.notna()
    L = step(L, "cross-posted on both sites", dup, "same make/model/year/mileage/price in the same month")

    # Flags (kept in the data, used to filter in the index)
    size = L.groupby(["make", "model"]).ad_id.transform("size")
    L["model_n_ads"] = size
    L["small_model_group"] = size < MIN_MODEL_ADS
    L["fuel_from_ad"] = L.fuel_source.isin(["title", "lookup_exact"])
    L["log_price"] = np.log(L.price_lkr)
    L["vehicle_age"] = (L.posted_year - L.year).clip(lower=0)
    month_n = L.groupby("year_month").ad_id.transform("size")
    L["month_n_ads"] = month_n
    L["thin_month"] = month_n < 100
    L["posted_date"] = L.posted_date.dt.date
    log.append({"step": "output", "rows_before": len(L), "rows_dropped": 0, "rows_after": len(L),
                "note": f"{int(L.small_model_group.sum())} rows in make+model groups < {MIN_MODEL_ADS} ads; "
                        f"{int(L.thin_month.sum())} rows in months with < 100 ads"})
    return L.drop(columns=["posted_year", "km_key"]).sort_values(["year_month", "source", "ad_id"])


if __name__ == "__main__":
    L = pd.read_csv(PROC / "listings.csv", low_memory=False)
    C = clean(L)
    C.to_csv(PROC / "listings_clean.csv", index=False)
    pd.DataFrame(log).to_csv(PROC / "cleaning_log.csv", index=False)
    print(pd.DataFrame(log).to_string(index=False))
