"""Download archived listing pages (raw HTML) from the Wayback Machine.

Reads the CDX scope indexes in data/raw/CDX_indexes/wayback_<site>.json, picks the
car/SUV listing-page captures of ikman.lk and riyasewana.com, and saves each one as
data/raw/snapshots/<site>/<timestamp>__<page-slug>.html.gz

Resumable: files already on disk are skipped, so you can stop it (Ctrl+C) and rerun.
Polite: one request at a time with a pause between requests; waits on HTTP 429.

Usage (from the repo root):
    uv run python src/data_pipeline/collection/download_snapshots.py            # everything
    uv run python src/data_pipeline/collection/download_snapshots.py --limit 50 # quick test
    uv run python src/data_pipeline/collection/download_snapshots.py --site ikman.lk --from 2021 --to 2022
"""
import argparse
import csv
import gzip
import json
import re
import sys
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[3]
CDX_DIR = ROOT / "data" / "raw" / "CDX_indexes"
SNAP_DIR = ROOT / "data" / "raw" / "snapshots"
MANIFEST = SNAP_DIR / "manifest.csv"
SITES = {"ikman.lk": "wayback_ikman_lk.json", "riyasewana.com": "wayback_riyasewana_com.json"}

# Listing pages that hold car / SUV ads. Vans, bikes and "vehicles" pages are left out.
KEEP = {
    "ikman.lk": re.compile(r"^ikman\.lk/en/ads/[a-z-]+/(cars|cars-vehicles)(/[a-z0-9-]+){0,2}(\?page=\d+)?$"),
    "riyasewana.com": re.compile(r"^riyasewana\.com/search/(cars|suvs|jeeps)(/[a-z0-9-]+)?(\?page=\d+)?$"),
}


def slug(query_url: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", query_url.split("/", 1)[1].lower()).strip("-")[:120]


def select(site, year_from, year_to):
    rows = json.loads((CDX_DIR / SITES[site]).read_text(encoding="utf-8"))
    seen_digest, picked = set(), []
    for r in sorted(rows, key=lambda r: r["timestamp"]):
        if r["statuscode"] != "200" or r["mimetype"] != "text/html":
            continue
        if not KEEP[site].match(r["query_url"]):
            continue
        y = int(r["timestamp"][:4])
        if not (year_from <= y <= year_to):
            continue
        key = (r["query_url"], r["digest"])  # identical content of the same page: download once
        if key in seen_digest:
            continue
        seen_digest.add(key)
        picked.append(r)
    return picked


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", choices=list(SITES), action="append")
    ap.add_argument("--from", dest="year_from", type=int, default=2016)
    ap.add_argument("--to", dest="year_to", type=int, default=2026)
    ap.add_argument("--pause", type=float, default=3.0, help="seconds between requests")
    ap.add_argument("--limit", type=int, default=0, help="stop after N downloads (0 = no limit)")
    args = ap.parse_args()

    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    new_manifest = not MANIFEST.exists()
    mf = open(MANIFEST, "a", newline="", encoding="utf-8")
    w = csv.writer(mf)
    if new_manifest:
        w.writerow(["site", "timestamp", "original", "query_url", "page_type", "digest", "file", "http_status", "bytes"])

    session = requests.Session()
    session.headers["User-Agent"] = "university-research-project (wayback snapshot fetch)"
    done = 0
    for site in args.site or list(SITES):
        todo = select(site, args.year_from, args.year_to)
        out_dir = SNAP_DIR / site
        out_dir.mkdir(exist_ok=True)
        print(f"{site}: {len(todo)} captures selected")
        for i, r in enumerate(todo, 1):
            path = out_dir / f"{r['timestamp']}__{slug(r['query_url'])}.html.gz"
            if path.exists():
                continue
            url = f"https://web.archive.org/web/{r['timestamp']}id_/{r['original']}"
            for attempt in range(8):
                try:
                    resp = session.get(url, timeout=90)
                except requests.RequestException as e:
                    wait = 30 * (attempt + 1)
                    print(f"  network error ({e}); retry in {wait}s")
                    time.sleep(wait)
                    continue
                if resp.status_code == 429:
                    print("  429 Too Many Requests: waiting 120s")
                    time.sleep(120)
                    continue
                if resp.status_code >= 500:
                    time.sleep(30 * (attempt + 1))
                    continue
                break
            else:
                print(f"  giving up on {url}")
                continue
            tmp = path.with_suffix(".part")
            if resp.status_code == 200:
                tmp.write_bytes(gzip.compress(resp.content))
            w.writerow([site, r["timestamp"], r["original"], r["query_url"], r["page_type"], r["digest"],
                        path.name if resp.status_code == 200 else "", resp.status_code, len(resp.content)])
            mf.flush()
            if resp.status_code == 200:
                tmp.replace(path)  # only a complete file gets the final name, so Ctrl+C never leaves a half file
            done += 1
            if i % 25 == 0:
                print(f"  {site}: {i}/{len(todo)}")
            if args.limit and done >= args.limit:
                print("limit reached")
                return
            time.sleep(args.pause)
    print(f"finished; {done} new files")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nPaused. Run the same command again to continue where it stopped.")
        sys.exit(0)
