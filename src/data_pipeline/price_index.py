"""Monthly hedonic (time-dummy) price index for used cars in Sri Lanka.

Model, fitted on listings_clean.csv:

    log(price) = month effect + make_model effect + manufacture-year effect
                 + f(mileage) + source + district + dealer + error

The month effects, exponentiated and scaled to BASE_MONTH = 100, are the index: the price
change of the same kind of car (same model, same manufacture year, same mileage, same site,
same district) between months. Manufacture year is used, not age: age = month - year would be
collinear with the month effects.

The make_model effect (~2,000 levels) is removed by demeaning within make_model
(Frisch-Waugh-Lovell), so the rest is a small dense least-squares problem solved with numpy.
Standard errors are heteroskedasticity-robust (HC1). Rows with a residual beyond 4 robust SDs
are dropped and the model refitted once.

Usage (repo root):
    uv run python src/data_pipeline/price_index.py
Input : data/processed/listings_clean.csv, data/processed/macro_monthly.csv
Output: data/processed/price_index_monthly.csv, data/processed/price_index_fit.txt
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
PROC = ROOT / "data" / "processed"
BASE_MONTH = "2022-01"   # pre-crisis month with plenty of ads on both sites
MIN_MONTH_ADS = 100      # months with fewer ads are kept but marked unreliable
MIN_MODEL_ADS = 20       # small make+model groups are left out of the regression
TRIM_SD = 4.0


def design(D):
    """Dense regressors (month dummies first) and their names."""
    months = sorted(D.year_month.unique())
    cols, names = [], []
    for m in months:
        if m != BASE_MONTH:
            cols.append((D.year_month == m).to_numpy(float)); names.append(f"m_{m}")
    years = sorted(D.year.unique())
    for y in years[1:]:
        cols.append((D.year == y).to_numpy(float)); names.append(f"y_{int(y)}")
    km = D.mileage_km
    has = km.notna().to_numpy()
    lk = np.where(has, np.log1p(km.fillna(0).to_numpy()), 0.0)
    cols += [lk, lk ** 2, (~has).astype(float)]; names += ["log_km", "log_km_sq", "km_missing"]
    for s in sorted(D.source.unique())[1:]:
        cols.append((D.source == s).to_numpy(float)); names.append(f"src_{s}")
    for d in sorted(D.district.dropna().unique())[1:]:
        cols.append((D.district == d).to_numpy(float)); names.append(f"dist_{d}")
    dealer = D.is_dealer.astype(str).str.lower()
    cols.append((dealer == "true").to_numpy(float)); names.append("dealer")  # Riyasewana never shows it: 0 there
    return np.column_stack(cols), names


def fit(D):
    """Within-make_model OLS with HC1 errors. Returns coef Series, se Series, residuals, r2."""
    X, names = design(D)
    y = D.log_price.to_numpy()
    g = D.groupby(["make", "model"]).ngroup().to_numpy()
    ng = g.max() + 1
    cnt = np.bincount(g, minlength=ng)

    def demean(a):
        if a.ndim == 1:
            return a - (np.bincount(g, a, ng) / cnt)[g]
        sums = np.zeros((ng, a.shape[1]))
        np.add.at(sums, g, a)
        return a - (sums / cnt[:, None])[g]

    Xd, yd = demean(X), demean(y)
    keep = Xd.std(axis=0) > 1e-12          # drop columns with no within-group variation
    Xd, names = Xd[:, keep], [n for n, k in zip(names, keep) if k]
    XtX = Xd.T @ Xd
    XtX_inv = np.linalg.pinv(XtX)
    b = XtX_inv @ (Xd.T @ yd)
    e = yd - Xd @ b
    n, k = Xd.shape[0], Xd.shape[1] + ng
    meat = (Xd * (e ** 2)[:, None]).T @ Xd
    V = XtX_inv @ meat @ XtX_inv * n / max(n - k, 1)
    r2 = 1 - (e ** 2).sum() / ((y - y.mean()) ** 2).sum()
    return pd.Series(b, names), pd.Series(np.sqrt(np.diag(V)), names), e, r2


def robust_fit(D):
    b, se, e, r2 = fit(D)
    mad = 1.4826 * np.median(np.abs(e - np.median(e)))
    keep = np.abs(e) <= TRIM_SD * mad
    D2 = D[keep]
    b, se, e, r2 = fit(D2)
    return b, se, r2, len(D2), int((~keep).sum())


def month_index(b, se, months):
    rows = []
    for m in months:
        key = f"m_{m}"
        coef = 0.0 if m == BASE_MONTH else b.get(key, np.nan)
        s = 0.0 if m == BASE_MONTH else se.get(key, np.nan)
        rows.append({"year_month": m, "coef": coef, "se": s})
    r = pd.DataFrame(rows)
    r["index"] = 100 * np.exp(r.coef)
    r["ci_low"] = 100 * np.exp(r.coef - 1.96 * r.se)
    r["ci_high"] = 100 * np.exp(r.coef + 1.96 * r.se)
    return r


def build():
    C = pd.read_csv(PROC / "listings_clean.csv", low_memory=False)
    D = C[~C.small_model_group].copy()
    months = sorted(D.year_month.unique())
    lines = [f"Hedonic time-dummy price index, base {BASE_MONTH} = 100", ""]

    b, se, r2, n, trimmed = robust_fit(D)
    out = month_index(b, se, months).rename(columns={"index": "index_all", "ci_low": "ci_low_all",
                                                      "ci_high": "ci_high_all", "se": "se_all"}).drop(columns="coef")
    lines += [f"ALL: n={n:,} (trimmed {trimmed:,} residual outliers), within-model R2 incl. model effects={r2:.3f}",
              *(f"  {k}: {b[k]:+.4f} (se {se[k]:.4f})" for k in b.index if not k.startswith(("m_", "y_", "dist_")))]

    n_month = D.groupby("year_month").size().rename("n_ads")
    n_src = D.groupby(["year_month", "source"]).size().unstack(fill_value=0).add_prefix("n_")
    out = out.merge(n_month, on="year_month").merge(n_src, on="year_month", how="left")
    out["reliable"] = out.n_ads >= MIN_MONTH_ADS

    for name, sub in [*((f"seg_{s}", D[D.segment == s]) for s in sorted(D.segment.unique())),
                      *((f"src_{s}", D[D.source == s]) for s in sorted(D.source.unique()))]:
        if (sub.year_month == BASE_MONTH).sum() < 30:
            lines.append(f"{name}: skipped, base month has < 30 ads"); continue
        bb, ss, rr, nn, tt = robust_fit(sub)
        mi = month_index(bb, ss, months)
        mi.loc[~mi.year_month.isin(sub.year_month.unique()), "index"] = np.nan
        out = out.merge(mi[["year_month", "index"]].rename(columns={"index": f"index_{name}"}), on="year_month")
        lines.append(f"{name}: n={nn:,}, R2={rr:.3f}")

    raw = D.groupby("year_month").price_lkr.median()
    out["median_price_raw"] = out.year_month.map(raw)
    macro = pd.read_csv(PROC / "macro_monthly.csv")[["year_month", "usd_lkr_avg"]]
    out = out.merge(macro, on="year_month", how="left")
    fx_base = out.loc[out.year_month == BASE_MONTH, "usd_lkr_avg"].iloc[0]
    out["index_all_usd"] = out.index_all / (out.usd_lkr_avg / fx_base)
    out = out.drop(columns="usd_lkr_avg")

    out.to_csv(PROC / "price_index_monthly.csv", index=False)
    (PROC / "price_index_fit.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return out


if __name__ == "__main__":
    build()
