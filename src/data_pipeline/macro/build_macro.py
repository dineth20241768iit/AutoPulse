"""Build macro_monthly (one row per month, 2016-12 .. latest, no gaps) and the events table.

Inputs, all in data/raw/macro/ (plain CSV, one file per series, each with a source_url column):
    usd_lkr.csv        date,usd_lkr,usd_lkr_month_end,n_days,source_url   CBSL indicative USD/LKR spot, monthly mean of daily rates
    ccpi.csv           year_month,ccpi_index,ccpi_yoy_pct,base,source_url  CCPI headline YoY (2013=100 to 2022, 2021=100 from 2023)
    policy_rates.csv   effective_date,policy_rate_pct,rate_name,sdfr_pct,slfr_pct,source_url
                       (SDFR/SLFR corridor midpoint until 26-Nov-2024, OPR from 27-Nov-2024)
    awpr.csv           year_month,awpr_pct,awlr_pct,tbill_12m_pct,source_url  CBSL Table 4.04
    fuel_prices.csv    effective_date,petrol_92_lkr_per_l,diesel_lkr_per_l,source_url   CPC price revisions
A missing file or month leaves the column blank; nothing is filled in.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
RAW = ROOT / "data" / "raw" / "macro"
CONFIG = ROOT / "config"

NOTES = ("usd_lkr_avg: monthly mean of CBSL daily indicative USD/LKR spot rate; usd_lkr_month_end: last trading day; "
         "ccpi_yoy_pct: CCPI headline YoY as published by CBSL (2013=100 to Dec 2022, 2021=100 from Jan 2023); "
         "ccpi_index: level, base differs by period (see ccpi_base), gaps where CBSL tables did not give it - use YoY in models; "
         "policy_rate_pct: in force on the last day of the month (SDFR/SLFR midpoint to 26-Nov-2024, OPR after); "
         "awpr_pct/awlr_pct/tbill_12m_pct: CBSL Table 4.04 monthly; petrol_92/diesel: CPC retail price in force on the last day of the month; "
         "listing_total_*: mean of the 'N ads' total shown on the site's main car page in that month's snapshots")


def months(start="2016-12", end=None):
    end = end or pd.Timestamp.today().strftime("%Y-%m")
    return pd.period_range(start, end, freq="M").astype(str)


def _read(name):
    f = RAW / name
    return pd.read_csv(f) if f.exists() else None


def _step_month_end(df, date_col, value_cols, ym):
    """Value in force on the last day of each month, from a table of effective dates."""
    if df is None:
        return pd.DataFrame({"year_month": ym, **{c: None for c in value_cols}})
    d = df.copy()
    d[date_col] = pd.to_datetime(d[date_col])
    d = d.sort_values(date_col)
    out = []
    for m in ym:
        end = pd.Period(m, "M").end_time
        prior = d[d[date_col] <= end]
        out.append({"year_month": m, **{c: (prior[c].iloc[-1] if len(prior) else None) for c in value_cols}})
    return pd.DataFrame(out)


def build(listings=None, observations=None):
    ym = list(months())
    m = pd.DataFrame({"year_month": ym})

    fx = _read("usd_lkr.csv")
    if fx is not None:
        if "year_month" not in fx:
            fx["year_month"] = pd.to_datetime(fx["date"]).dt.strftime("%Y-%m")
        m = m.merge(fx.groupby("year_month", as_index=False)["usd_lkr"].mean()
                    .rename(columns={"usd_lkr": "usd_lkr_avg"}), how="left")
        if "usd_lkr_month_end" in fx:
            m = m.merge(fx.groupby("year_month", as_index=False)["usd_lkr_month_end"].last(), how="left")
    else:
        m["usd_lkr_avg"] = None

    cpi = _read("ccpi.csv")
    m = m.merge(cpi[["year_month", "ccpi_index", "ccpi_yoy_pct", "base"]].rename(columns={"base": "ccpi_base"}), how="left") if cpi is not None else m.assign(ccpi_index=None, ccpi_yoy_pct=None, ccpi_base=None)

    m = m.merge(_step_month_end(_read("policy_rates.csv"), "effective_date", ["policy_rate_pct"], ym), how="left")
    awpr = _read("awpr.csv")
    m = m.merge(awpr[[c for c in ("year_month", "awpr_pct", "awlr_pct", "tbill_12m_pct") if c in awpr]], how="left") if awpr is not None else m.assign(awpr_pct=None)
    m = m.merge(_step_month_end(_read("fuel_prices.csv"), "effective_date",
                                ["petrol_92_lkr_per_l", "diesel_lkr_per_l"], ym), how="left")

    for src, pattern in (("ikman", r"^ikman\.lk/en/ads/sri-lanka/cars$"), ("riyasewana", r"^riyasewana\.com/search/cars$")):
        col = f"listing_total_{src}"
        if observations is not None and len(observations):
            o = observations[(observations.source == src) & observations.page_url.str.match(pattern, na=False)]
            o = o.assign(year_month=o.observed_at.str[:7]).drop_duplicates(["year_month", "snapshot_file"])
            m = m.merge(o.groupby("year_month", as_index=False)["listing_total"].mean().rename(columns={"listing_total": col}), how="left")
        else:
            m[col] = None
    m["source_notes"] = NOTES
    return m


def events_table():
    import yaml  # uv add pyyaml
    ev = yaml.safe_load(open(CONFIG / "events.yaml", encoding="utf-8"))["events"]
    df = pd.DataFrame(ev)[["event_id", "date", "name", "type", "description", "source_url"]]
    df["date"] = pd.to_datetime(df["date"]).dt.date
    return df.sort_values("date")


if __name__ == "__main__":
    out = ROOT / "data" / "processed"
    out.mkdir(parents=True, exist_ok=True)
    build().to_csv(out / "macro_monthly.csv", index=False)
    events_table().to_csv(out / "events.csv", index=False)
    print("macro_monthly.csv and events.csv written")
