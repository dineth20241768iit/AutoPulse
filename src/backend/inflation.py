import csv

BASE = "2021=100"

def read_ccpi(path):
    """Return {month: CCPI} with every month on the same 2021 base."""
    with open(path, encoding="utf-8", newline="") as f:
        rows = {r["year_month"]: r for r in csv.DictReader(f)}

    ccpi = {}
    # Older months use a different base or are blank, so work backwards:
    # this year's CCPI = next year's CCPI / (1 + next year's yearly inflation)
    for month in sorted(rows, reverse=True):
        row = rows[month]
        if row["ccpi_base"] == BASE and row["ccpi_index"]:
            ccpi[month] = float(row["ccpi_index"])
            continue
        next_year = f"{int(month[:4]) + 1}{month[4:]}"
        if next_year in ccpi and rows[next_year]["ccpi_yoy_pct"]:
            yearly = float(rows[next_year]["ccpi_yoy_pct"])
            ccpi[month] = ccpi[next_year] / (1 + yearly / 100)
    return ccpi

def to_real(nominal, month, ccpi, base_month):
    """Take inflation out of an index value. None if that month has no CCPI."""
    if month not in ccpi or base_month not in ccpi:
        return None
    return nominal * ccpi[base_month] / ccpi[month]
