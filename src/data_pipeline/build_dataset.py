"""Build the modelling tables from raw snapshots + macro inputs + event config.

    uv run python src/data_pipeline/build_dataset.py              # full build
    uv run python src/data_pipeline/build_dataset.py --version v3 # name the data version

Outputs (data/processed/):
    listings.csv               one row per unique ad (source + ad_id)
    listing_observations.csv   one row per ad per snapshot (source + ad_id + observed_at)
    macro_monthly.csv          one row per month, 2016-12 .. latest (built by macro/build_macro.py)
    events.csv                 policy / tax / macro events (from config/events.yaml)
    autopulse.sqlite           the same four tables
    DATA_VERSION / CHANGELOG.md
and notebooks/coverage_report.md.
"""
import argparse
import csv
import datetime as dt
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "extraction"))
sys.path.insert(0, str(HERE / "macro"))
import normalise as N  # noqa: E402
import parse_listings as P  # noqa: E402

ROOT = HERE.parents[1]
SNAP = ROOT / "data" / "raw" / "snapshots"
OUT = ROOT / "data" / "processed"
NOTEBOOKS = ROOT / "notebooks"

SOURCE = {"ikman.lk": "ikman", "riyasewana.com": "riyasewana"}
CONDITION = {"brand new": "new", "new": "new", "reconditioned": "reconditioned", "recondition": "reconditioned",
             "unregistered": "reconditioned", "used": "used", "registered": "used"}
BODY = {"suv / 4x4": "suv", "suv": "suv", "saloon": "saloon", "hatchback": "hatchback", "station wagon": "station_wagon",
        "mpv": "mpv", "coupé/sports": "coupe", "coupe/sports": "coupe", "convertible": "convertible"}


def load_manifest():
    m = {}
    f = SNAP / "manifest.csv"
    if f.exists():
        for r in csv.DictReader(open(f, encoding="utf-8")):
            if r["file"]:
                m[(r["site"], r["file"])] = r
    return m


def page_category(query_url: str):
    q = query_url or ""
    if "/search/suvs" in q or "/search/jeeps" in q:
        return "suv"
    return "car"


def observations():
    manifest = load_manifest()
    rows, pages = [], []
    for site_dir in sorted(p for p in SNAP.iterdir() if p.is_dir()):
        site = site_dir.name
        for f in sorted(site_dir.glob("*.html*")):
            ts = f.name.split("__")[0]
            meta = manifest.get((site, f.name), {})
            snap = P.snapshot_time(ts)
            try:
                layout, cards = P.parse_page(site, P.read_snapshot(f), snap)
            except Exception as e:  # a broken capture must not stop the build
                pages.append(dict(site=site, file=f.name, layout="error", cards=0, error=str(e)[:200]))
                continue
            pages.append(dict(site=site, file=f.name, layout=layout, cards=len(cards), error=""))
            for c in cards:
                c.update(source=SOURCE.get(site, site), observed_at=snap.isoformat(), snapshot_file=f.name,
                         page_url=meta.get("query_url", ""), page_type=meta.get("page_type", ""), layout=layout,
                         page_category=page_category(meta.get("query_url", "")))
                rows.append(c)
    return pd.DataFrame(rows), pd.DataFrame(pages)


def enrich(obs: pd.DataFrame) -> pd.DataFrame:
    out = []
    obs = obs.astype(object).where(obs.notna(), None)
    for r in obs.to_dict("records"):
        price, negotiable, unit = N.parse_price(r["price_raw"])
        make, model, variant, year = N.parse_title(r["title"], r.get("year_hint"))
        r.update(price_lkr=price, price_negotiable=negotiable or (price is None and "negotiable" in str(r["price_raw"]).lower()),
                 price_unit_flag=unit, mileage_km=N.parse_mileage(r["mileage_raw"]), make=make, model=model,
                 variant=variant, year=year, district=N.to_district(r["location"]),
                 non_car=N.is_non_car(r["title"], r.get("category")))
        if not r["posted_date"]:
            r["posted_date"], r["posted_date_method"] = dt.date.fromisoformat(r["observed_at"][:10]), "snapshot"
        out.append(r)
    return pd.DataFrame(out)


def build_listings(obs: pd.DataFrame) -> pd.DataFrame:
    obs = obs.sort_values("observed_at")
    g = obs.groupby(["source", "ad_id"], sort=False)
    first = g.head(1).set_index(["source", "ad_id"])
    agg = g.agg(first_seen=("observed_at", "min"), last_seen=("observed_at", "max"),
                n_snapshots=("observed_at", "nunique"))
    # best posted date: the most reliable method seen for the ad
    rank = {"ad_id_timestamp": 0, "listed_date": 1, "listed_date_no_year": 2, "relative_time": 3, "snapshot": 4}
    best = (obs.assign(_r=obs["posted_date_method"].map(rank))
               .sort_values(["_r", "observed_at"]).groupby(["source", "ad_id"]).head(1)
               .set_index(["source", "ad_id"])[["posted_date", "posted_date_method"]])
    L = first.drop(columns=["posted_date", "posted_date_method"]).join(agg).join(best).reset_index()

    fuel = [N.fuel_from(t, mk, mo) for t, mk, mo in zip(L.title, L.make, L.model)]
    trans = [N.transmission_from(t, mk, mo) for t, mk, mo in zip(L.title, L.make, L.model)]
    eng = [N.engine_from(t, mk, mo) for t, mk, mo in zip(L.title, L.make, L.model)]
    L["fuel_type"], L["fuel_source"] = [x[0] for x in fuel], [x[1] for x in fuel]
    L["transmission"], L["transmission_source"] = [x[0] for x in trans], [x[1] for x in trans]
    L["engine_cc"], L["engine_cc_source"] = [x[0] for x in eng], [x[1] for x in eng]

    body, body_src = [], []
    for raw, pc, mk, mo in zip(L.body_type_raw, L.page_category, L.make, L.model):
        b = BODY.get(str(raw).strip().lower()) if isinstance(raw, str) else None
        if b:
            body.append(b); body_src.append("listing_card")
        elif pc == "suv":
            body.append("suv"); body_src.append("category_page")
        else:
            v, s = N.body_from(mk, mo); body.append(v); body_src.append(s)
    L["body_type"], L["body_type_source"] = body, body_src
    L["condition"] = [CONDITION.get(str(c).strip().lower()) if isinstance(c, str) else None for c in L.condition_raw]
    L.loc[L.condition.isna() & (L.mileage_km == 0), "condition"] = None  # 0 km alone does not prove "new"
    L["segment"] = [N.segment(f, mk, b) for f, mk, b in zip(L.fuel_type, L.make, L.body_type)]
    L["category"] = L["page_category"]
    L["posted_date"] = pd.to_datetime(L["posted_date"]).dt.date
    L["year_month"] = pd.to_datetime(L["posted_date"]).dt.strftime("%Y-%m")

    # outlier flags (rows are kept)
    L["price_is_outlier"] = False
    L.loc[L.price_lkr.notna() & (L.price_lkr < 100_000), "price_is_outlier"] = True
    L.loc[L.price_unit_flag.notna(), "price_is_outlier"] = True
    grp = L[L.price_lkr.notna()].groupby(["make", "model", "year"])["price_lkr"]
    med, cnt = grp.transform("median"), grp.transform("count")
    idx = med.index
    ratio = L.loc[idx, "price_lkr"] / med
    L.loc[idx[(cnt >= 5) & ((ratio > 3) | (ratio < 1 / 3))], "price_is_outlier"] = True
    L.loc[L.price_negotiable & L.price_lkr.isna(), "price_lkr"] = None
    return L


LISTING_COLS = ["source", "category", "ad_id", "url", "title", "make", "model", "variant", "year", "mileage_km",
                "price_lkr", "price_negotiable", "price_is_outlier", "location", "district", "body_type",
                "body_type_source", "condition", "fuel_type", "fuel_source", "transmission", "transmission_source",
                "engine_cc", "engine_cc_source", "segment", "is_dealer", "is_top_ad", "posted_date",
                "posted_date_method", "year_month", "first_seen", "last_seen", "n_snapshots"]
OBS_COLS = ["source", "ad_id", "observed_at", "price_lkr", "price_raw", "price_negotiable", "mileage_km", "title",
            "location", "is_top_ad", "time_label", "posted_date", "posted_date_method", "listing_total", "page_url",
            "page_type", "layout", "snapshot_file"]


def coverage_report(L, obs, pages, version):
    lines = [f"# Coverage report ({version})", "",
             f"Built {dt.datetime.now().isoformat(timespec='seconds')} from {len(pages)} snapshot files.", "",
             "## Rows per source and posted month", "",
             "Months with fewer than 30 ads are marked with `*`.", ""]
    tab = L.groupby(["year_month", "source"]).size().unstack(fill_value=0).sort_index()
    lines.append("| year_month | " + " | ".join(tab.columns) + " | total |")
    lines.append("|---|" + "---|" * (len(tab.columns) + 1))
    for ym, row in tab.iterrows():
        tot = int(row.sum())
        lines.append(f"| {ym}{' *' if tot < 30 else ''} | " + " | ".join(str(int(v)) for v in row) + f" | {tot} |")
    lines += ["", "## Missing values per column (% of listings)", "", "| column | % missing |", "|---|---|"]
    for c in LISTING_COLS:
        lines.append(f"| {c} | {100 * L[c].isna().mean():.1f} |")
    lines += ["", "## Flags", "",
              f"- listings: {len(L)}; observations: {len(obs)}",
              f"- price_is_outlier: {int(L.price_is_outlier.sum())}",
              f"- price_negotiable: {int(L.price_negotiable.sum())}",
              f"- posted_date_method: {dict(Counter(L.posted_date_method))}",
              f"- fuel_source: {dict(Counter(L.fuel_source.fillna('missing')))}",
              f"- page layouts: {dict(Counter(pages.layout))}",
              f"- pages that failed to parse: {int((pages.layout == 'error').sum())}"]
    (NOTEBOOKS / "coverage_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", default=dt.date.today().isoformat())
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    raw_obs, pages = observations()
    if raw_obs.empty:
        sys.exit("No snapshots found in data/raw/snapshots. Run collection/download_snapshots.py first.")
    obs = enrich(raw_obs)
    removed = obs[obs.non_car]
    obs = obs[~obs.non_car].copy()
    # the same ad on two listing pages captured minutes apart is one sighting
    obs["_day"] = obs.observed_at.str[:10]
    obs = obs.sort_values("observed_at").drop_duplicates(["source", "ad_id", "_day", "price_raw"])
    obs = obs.drop_duplicates(["source", "ad_id", "observed_at"])
    L = build_listings(obs)

    L[LISTING_COLS].to_csv(OUT / "listings.csv", index=False)
    obs[OBS_COLS].to_csv(OUT / "listing_observations.csv", index=False)

    import build_macro  # noqa: E402
    macro = build_macro.build(L, obs)
    events = build_macro.events_table()
    macro.to_csv(OUT / "macro_monthly.csv", index=False)
    events.to_csv(OUT / "events.csv", index=False)

    with sqlite3.connect(OUT / "autopulse.sqlite") as db:
        L[LISTING_COLS].to_sql("listings", db, if_exists="replace", index=False)
        obs[OBS_COLS].to_sql("listing_observations", db, if_exists="replace", index=False)
        macro.to_sql("macro_monthly", db, if_exists="replace", index=False)
        events.to_sql("events", db, if_exists="replace", index=False)

    assert not L.duplicated(["source", "ad_id"]).any(), "listings key not unique"
    assert not obs.duplicated(["source", "ad_id", "observed_at"]).any(), "observations key not unique"
    assert L.posted_date.notna().all(), "listing without posted_date"

    (OUT / "DATA_VERSION").write_text(args.version + "\n", encoding="utf-8")
    counts = L.assign(y=L.year_month.str[:4]).groupby(["source", "y"]).size()
    entry = [f"## {args.version}", "", f"- listings {len(L)}, observations {len(obs)}, removed non-car {len(removed)}",
             "- listings by source and posted year: " + ", ".join(f"{s} {y}: {n}" for (s, y), n in counts.items()), ""]
    log = OUT / "CHANGELOG.md"
    old = log.read_text(encoding="utf-8") if log.exists() else "# Data changelog\n\n"
    log.write_text(old + "\n".join(entry) + "\n", encoding="utf-8")
    coverage_report(L, obs, pages, args.version)
    print(f"done: {len(L)} listings, {len(obs)} observations, {len(removed)} non-car rows removed")


if __name__ == "__main__":
    main()
