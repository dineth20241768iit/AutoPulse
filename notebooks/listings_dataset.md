# AutoPulse modelling dataset

Built by `src/data_pipeline/build_dataset.py`. Everything in `data/processed/` is regenerated from
`data/raw/` + `config/` on every run; never edit the outputs by hand.

## How to rebuild

```bash
uv add pyyaml                       # once; build_macro reads config/events.yaml
# 1. download the archived listing pages (resumable; ~7,200 pages, ~6-9 h at the default 3 s pause)
uv run python src/data_pipeline/collection/download_snapshots.py
#    options: --site ikman.lk|riyasewana.com  --from 2021 --to 2026  --pause 3  --limit 50 (smoke test)
# 2. parse, clean, join macro data, write outputs
uv run python src/data_pipeline/build_dataset.py --version 1.0.0
```

The downloader reads `data/raw/CDX_indexes/wayback_ikman_lk.json` and `wayback_riyasewana_com.json`,
keeps only car listing pages (ikman `/en/ads/<area>/cars[/<make>[/<model>]]` and `cars-vehicles`;
Riyasewana `/search/cars|suvs|jeeps[/<make>]`), skips captures with an identical digest of the same URL, and
writes `data/raw/snapshots/<site>/<timestamp>__<slug>.html.gz` plus `manifest.csv`. Re-running skips files
already downloaded. HTTP 429 waits 120 s and retries.

Outputs (`data/processed/`): `listings.csv`, `listing_observations.csv`, `macro_monthly.csv`, `events.csv`,
`autopulse.sqlite` (same four tables), `DATA_VERSION`, `CHANGELOG.md`; plus `notebooks/coverage_report.md`.

## listings.csv — one row per ad (key: source + ad_id)

| column | meaning |
|---|---|
| source | `ikman` or `riyasewana` |
| category | site category of the page the ad was found on (cars, suvs, jeeps, cars-vehicles subcategory) |
| ad_id | site ad id (ikman: 24-hex id or URL slug for 2016-18 pages; Riyasewana: numeric id from the URL) |
| url | ad URL as linked from the listing page |
| title | raw title, untouched |
| make, model, variant | parsed from the title with `config/make_aliases.csv` + `config/model_specs.csv`. Unknown model = first word after the make. Model codes (320d, c200) stay in `variant` |
| year | manufacture year: last 4-digit year in the title, else the card's year field. **Use this, not age, in models** |
| mileage_km | odometer from the card; null when not shown |
| price_lkr | asking price in rupees from the first observation; null for "Negotiable", rentals and per-month prices |
| price_negotiable | true when the site showed "Negotiable" |
| price_is_outlier | price < Rs 100k, per-period price, or > 3x / < 1/3 of the make+model+year median (groups of 5+) |
| location, district | raw town text; district via `config/town_district.csv` (25 districts) |
| body_type, body_type_source | from the card (2025+ ikman), else category page (suvs/jeeps), else model lookup |
| condition | brand new / reconditioned / used where the card states it (2025+ ikman only; ~90% null) |
| fuel_type, fuel_source | `title` when a word/code in the title says it (hybrid, diesel, 320d, CDI...), `lookup_exact` when the model only comes in one fuel, `lookup_typical` otherwise. **`lookup_typical` is a guess**: filter or flag it in models |
| transmission, transmission_source | same logic as fuel |
| engine_cc, engine_cc_source | `title` when the title has "1500cc", else typical cc for the model |
| segment | hybrid_ev > luxury (make list) > suv > economy |
| is_dealer | ikman member/shop badge; Riyasewana pages do not show it (null) |
| is_top_ad | paid/promoted slot |
| posted_date, posted_date_method | best date the ad was posted. Methods in order of trust: `ad_id_timestamp` (ikman 24-hex id embeds creation time), `listed_date`, `listed_date_no_year` (year taken from the snapshot), `relative_time` ("3 hours ago"), `snapshot` (fallback: capture date) |
| year_month | month of posted_date: the time unit for the price index and macro join |
| first_seen, last_seen, n_snapshots | capture times the ad appeared in |

## listing_observations.csv — one row per ad per snapshot

Same ad can appear in many snapshots; this table keeps each sighting (price changes, top-ad status,
`listing_total` = the "N ads" total on that page, `page_url`, `layout`, `snapshot_file`). Use it for
re-listing / price-change analysis and to audit any listing back to its source file.

## macro_monthly.csv — one row per month, 2016-12 to now (built by `src/data_pipeline/macro/build_macro.py`)

| column | source |
|---|---|
| usd_lkr_avg, usd_lkr_month_end | CBSL indicative USD/LKR spot rate, daily, monthly mean / last trading day |
| ccpi_yoy_pct | CCPI headline year-on-year %, CBSL (2013=100 series to Dec 2022, 2021=100 from Jan 2023). Jan-Oct 2017 missing |
| ccpi_index, ccpi_base | index level where CBSL tables gave it; bases differ by period and 2020-02..2022-11 is blank. **Do not use the level across bases; use the YoY** |
| policy_rate_pct | in force on the last day of the month: midpoint of SDFR/SLFR corridor to 26-Nov-2024, OPR from 27-Nov-2024 (`data/raw/macro/policy_rates.csv` keeps SDFR and SLFR too) |
| awpr_pct, awlr_pct, tbill_12m_pct | CBSL Table 4.04 monthly interest rates |
| petrol_92_lkr_per_l, diesel_lkr_per_l | CPC retail price in force on the last day of the month |
| listing_total_ikman / _riyasewana | mean "N ads" count on the main car page in that month's snapshots (market-size proxy) |

Every raw macro CSV in `data/raw/macro/` carries a `source_url` per row.

## events.csv

From `config/events.yaml`: 15 dated policy/macro events (import suspension 2020-03, rupee float 2022-03,
rate hike 2022-04, default 2022-04, VAT changes, IMF EFF 2023-03, staged import reopening 2024-12 / 2025-02,
excise revision 2025-01, OPR 2024-11), each with a source URL. Turn them into dummies or post-event
windows in the modelling notebook, not here.

## Known limits (read before modelling)

- **Coverage is uneven.** ikman: dense 2017, then almost nothing mid-2018 to mid-2021, dense 2021-2024,
  thin 2025-26. Riyasewana: ~1 page a month 2019-2026. Check `coverage_report.md` and drop or pool months
  with < 30 ads instead of trusting them.
- **No pre-ban ikman data 2019-early 2021**, so the 2020 import ban is identified only from Riyasewana.
- Fuel/transmission/engine are imputed from model lookups for most rows; keep the `*_source` columns as
  features or restrict to `title`/`lookup_exact` in robustness checks.
- Asking prices, not transaction prices.
- Corrections to the brief: use manufacture `year` (not age = calendar year - year, which is collinear with
  time); evaluate on a time split (train ≤ T, test > T), not random K-fold, because random folds leak
  future market levels; the monthly stage-2 regression has ~45-60 usable months and collinear macro series
  (FX, CCPI, rates all jumped in 2022), so keep it to a few terms and short lags.

## Cleaning: listings_clean.csv

`uv run python src/data_pipeline/clean_dataset.py` turns `listings.csv` into `listings_clean.csv`.
Every rule and its row count is written to `cleaning_log.csv`. Build v1.0.0: 111,854 → 102,058 rows.

| step | rows dropped / nulled |
|---|---|
| posted before 2016-12 | 99 dropped |
| title not parsed (no make/model/year) | 333 dropped |
| no usable price (Negotiable, rent, per month) | 4,378 dropped |
| price outside Rs 200k – 500M | 319 dropped |
| manufacture year before 1960 or after posting year + 1 | 348 dropped |
| placeholder mileage (> 500,000 km or repeated digits like 111111) | 843 mileages set to null |
| 0 km on a car 2+ years old | 216 mileages set to null |
| price outlier flag (> 3x or < 1/3 of make+model+year median) | 791 dropped |
| re-posts: same site, title, price, mileage within 60 days | 2,558 dropped (earliest kept) |
| cross-posts: same make/model/year/mileage/price on both sites in one month | 970 dropped (ikman copy kept) |

Columns added: `model_n_ads`, `small_model_group` (make+model with < 20 ads), `fuel_from_ad`
(fuel read from the ad or exact from the model, not guessed), `log_price`, `vehicle_age`,
`month_n_ads`, `thin_month` (< 100 ads that month).

## Price index: price_index_monthly.csv

`uv run python src/data_pipeline/price_index.py`. Hedonic time-dummy regression on the cleaned
listings (make+model groups with 20+ ads, residual outliers beyond 4 robust SD trimmed, then refit):

    log(price) = month + make_model + manufacture_year + log(km) + log(km)^2 + km_missing
                 + source + district + dealer

Month effects → index, **base 2022-01 = 100**. The index is the price change of the same kind of
car between months, so it is not moved by a shift in which cars get listed (the raw median is).
Fit for v1.0.0: n = 93,241, R² = 0.971 (incl. model effects). Details in `price_index_fit.txt`.

| column | meaning |
|---|---|
| index_all, ci_low_all, ci_high_all, se_all | all listings, 95% CI from HC1 robust errors |
| n_ads, n_ikman, n_riyasewana | ads in the regression that month |
| reliable | n_ads ≥ 100. **Use only reliable months in the shock regression** |
| index_seg_economy / hybrid_ev / luxury / suv | same model fitted on each segment |
| index_src_ikman / riyasewana | same model fitted on each site (robustness check) |
| median_price_raw | plain median price, for comparison only |
| index_all_usd | index_all converted to US dollars with usd_lkr_avg (2022-01 = 100) |

Limits: no data Jun 2018 – Feb 2019 and almost none Jan – Jun 2020; 2016-12 – 2018-05 is ikman only
and Mar 2019 – Jun 2019 is Riyasewana only, so the 2018 → 2019 link rests on the estimated site
difference (−2%). Segment and site indices are noisy in months with few ads; read them with `n_ads`.
