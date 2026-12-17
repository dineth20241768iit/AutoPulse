"""Parse downloaded listing-page snapshots into ad observations.

Handles the four page layouts seen in the archive:
  ikman_legacy     ikman.lk 2016-2018, server-rendered HTML (div.ui-item cards)
  ikman_json       ikman.lk 2019+, ads in the embedded `window.initialData` JSON
  riyasewana_list  riyasewana.com up to ~2025, <li class="item round"> cards, full date
  riyasewana_card  riyasewana.com 2025+, <li class="v-card"> cards, "Oct 18" style date

Each card becomes one observation (one ad seen in one snapshot). build_dataset.py turns
the observations into the listings table.
"""
import datetime as dt
import gzip
import html
import json
import re
from pathlib import Path

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def read_snapshot(path: Path) -> str:
    data = path.read_bytes()
    if path.suffix == ".gz":
        data = gzip.decompress(data)
    return data.decode("utf-8", errors="replace")


def snapshot_time(ts: str) -> dt.datetime:
    return dt.datetime.strptime(ts[:14], "%Y%m%d%H%M%S")


def strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def date_without_year(day: int, month: int, snap: dt.datetime) -> dt.date:
    """A 'DD Mon' date on a page captured at `snap`: same year unless that would be in the future."""
    year = snap.year
    try:
        d = dt.date(year, month, day)
    except ValueError:
        return None
    if d > snap.date() + dt.timedelta(days=1):
        d = dt.date(year - 1, month, day)
    return d


UNIT = {"s": "second", "sec": "second", "second": "second", "m": "minute", "min": "minute", "minute": "minute",
        "h": "hour", "hr": "hour", "hour": "hour", "d": "day", "day": "day", "w": "week", "week": "week",
        "mo": "month", "month": "month"}


def relative_to_date(text: str, snap: dt.datetime):
    """'13 minutes', '3 minutes ago', 'a minute ago', '10m ago', '2h ago', 'Today 1:31 pm', 'Yesterday'."""
    t = (text or "").strip().lower()
    if not t:
        return None
    if t in ("just now", "a few seconds ago", "now") or t.startswith("today"):
        return snap.date()
    if t.startswith("yesterday"):
        return snap.date() - dt.timedelta(days=1)
    m = re.match(r"(an?|\d+)\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|days?|d|weeks?|w|months?|mo)\b", t)
    if not m:
        return None
    n = 1 if m.group(1) in ("a", "an") else int(m.group(1))
    unit = UNIT[m.group(2).rstrip("s") if m.group(2) not in ("s",) else "s"]
    delta = {"second": dt.timedelta(seconds=n), "minute": dt.timedelta(minutes=n), "hour": dt.timedelta(hours=n),
             "day": dt.timedelta(days=n), "week": dt.timedelta(weeks=n), "month": dt.timedelta(days=30 * n)}[unit]
    return (snap - delta).date()


def objectid_date(oid: str):
    """ikman ad ids are MongoDB ObjectIds: the first 8 hex digits are the creation time (UTC)."""
    if not re.fullmatch(r"[0-9a-f]{24}", oid or ""):
        return None
    return dt.datetime.fromtimestamp(int(oid[:8], 16), dt.timezone.utc).date()


def listing_total(text, pattern):
    m = re.search(pattern, text, re.I)
    return int(m.group(1).replace(",", "")) if m else None


# ------------------------------------------------------------------ ikman 2019+ (JSON)
def parse_ikman_json(page: str, snap: dt.datetime):
    i = page.find("window.initialData = ")
    s = page[i + len("window.initialData = "):]
    s = s[: s.find("</script>")].strip().rstrip(";")
    data = json.loads(s)["serp"]["ads"]["data"]
    total = (data.get("paginationData") or {}).get("total")
    out = []
    for is_top, ads in ((True, data.get("topAds") or []), (False, data.get("ads") or [])):
        for a in ads:
            cat = a.get("category")
            cat = cat.get("name") if isinstance(cat, dict) else cat
            details = a.get("details") or ""
            parts = [p.strip() for p in details.split("|")]
            body = condition = None
            for p in parts[1:]:
                pl = p.lower()
                if pl in ("brand new", "new", "used", "reconditioned", "recondition"):
                    condition = p
                elif p:
                    body = p
            posted = objectid_date(a.get("id"))
            method = "ad_id_timestamp" if posted else None
            if not posted:
                posted = relative_to_date(a.get("timeStamp"), snap)
                method = "relative_time" if posted else None
            out.append(dict(
                ad_id=a.get("id"), url="https://ikman.lk/en/ad/" + (a.get("slug") or ""), title=a.get("title"),
                category=cat, price_raw=a.get("price"), mileage_raw=parts[0] if parts else None,
                location=a.get("location") or (a.get("description") or "").split(",")[0],
                body_type_raw=body, condition_raw=condition,
                is_dealer=bool(a.get("isMember") or a.get("shopName") or a.get("isAuthDealer")),
                is_top_ad=is_top or bool(a.get("isTopAd")), posted_date=posted, posted_date_method=method,
                time_label=a.get("timeStamp"), year_hint=None, listing_total=total))
    return out


# ------------------------------------------------------------------ ikman 2016-2018 (HTML)
LEG_ITEM = re.compile(r'<div class="ui-item( is-top)?">(.*?)(?=<div class="ui-item|<div class="pagination|</div></div></div></div>\s*</div>\s*<div class="col)', re.S)


def parse_ikman_legacy(page: str, snap: dt.datetime):
    total = listing_total(page, r"Showing\s+[\d,]+-[\d,]+\s+of\s+([\d,]+)\s+ads")
    out = []
    for m in LEG_ITEM.finditer(page):
        block = m.group(2)
        a = re.search(r'<a href="/en/ad/([^"]+)" class="item-title[^"]*">(.*?)</a>', block, re.S)
        if not a:
            continue
        slug, title = a.group(1), strip_tags(a.group(2))
        meta = re.search(r'<p class="item-meta">(.*?)</p>', block, re.S)
        cat = re.search(r'<span class="item-cat">(.*?)</span>', block, re.S)
        area = re.search(r'<span class="item-area">(.*?)</span>', block, re.S)
        price = re.search(r'<p class="item-info">\s*<strong>(.*?)</strong>', block, re.S)
        spans = [strip_tags(x) for x in re.findall(r"<span>(.*?)</span>", (re.search(r'<p class="item-location">(.*?)</p>', block, re.S) or re.search("", "")).group(0))]
        div_date = re.search(r'<div class="item-date">(.*?)</div>', block, re.S)
        labels = [x for x in spans if x and x != ","] + ([strip_tags(div_date.group(1))] if div_date else [])
        label = labels[0] if labels else None
        posted, method = None, None
        dm = re.match(r"(\d{1,2})\s+([A-Za-z]{3})\b", label or "")
        if dm and dm.group(2).lower() in MONTHS:
            posted = date_without_year(int(dm.group(1)), MONTHS[dm.group(2).lower()], snap)
            method = "listed_date_no_year" if posted else None
        elif label:
            posted = relative_to_date(label, snap)
            method = "relative_time" if posted else None
        out.append(dict(
            ad_id=slug, url="https://ikman.lk/en/ad/" + slug, title=title,
            category=strip_tags(cat.group(1)) if cat else None, price_raw=strip_tags(price.group(1)) if price else None,
            mileage_raw=strip_tags(meta.group(1)) if meta else None, location=strip_tags(area.group(1)) if area else None,
            body_type_raw=None, condition_raw=None, is_dealer="is-member" in block, is_top_ad=bool(m.group(1)),
            posted_date=posted, posted_date_method=method, time_label=label,
            year_hint=None, listing_total=total))
    return out


# ------------------------------------------------------------------ riyasewana
RY_LIST = re.compile(r'<li class="item round[^"]*">(.*?)</li>', re.S)
RY_CARD = re.compile(r'<li class="v-card[^"]*">(.*?)</li>', re.S)


def _ry_total(page):
    return (listing_total(page, r"of\s+([\d,]+)\s+Search Results")
            or listing_total(page, r"Over\s+([\d,]+)\s+ads"))


def parse_riyasewana_list(page: str, snap: dt.datetime):
    total = _ry_total(page)
    out = []
    for m in RY_LIST.finditer(page):
        b = m.group(1)
        a = re.search(r'<a title="([^"]*)" href="([^"]+)"', b)
        if not a:
            continue
        title, url = html.unescape(a.group(1)), a.group(2)
        fields = [strip_tags(x) for x in re.findall(r'<div class="boxintxt[^"]*">(.*?)</div>', b, re.S)]
        loc = fields[0] if fields else None
        price = next((f for f in fields if f.startswith("Rs") or f.lower().startswith("negotiable")), None)
        mileage = next((f for f in fields if "(km)" in f), None)
        date = next((f for f in fields if re.fullmatch(r"\d{4}-\d{2}-\d{2}", f)), None)
        posted = dt.date.fromisoformat(date) if date else None
        out.append(dict(
            ad_id=re.search(r"-(\d+)$", url).group(1) if re.search(r"-(\d+)$", url) else url, url=url, title=title,
            category=None, price_raw=price, mileage_raw=mileage, location=loc, body_type_raw=None,
            condition_raw=("Unregistered" if " unregistered " in f" {title.lower()} " else
                           "Registered" if " registered " in f" {title.lower()} " else None),
            is_dealer=None, is_top_ad=False, posted_date=posted, posted_date_method="listed_date" if posted else None,
            time_label=date, year_hint=None, listing_total=total))
    return out


def parse_riyasewana_card(page: str, snap: dt.datetime):
    total = _ry_total(page)
    out = []
    for m in RY_CARD.finditer(page):
        b = m.group(1)
        a = re.search(r'<a title="([^"]*)" href="([^"]+)"', b)
        if not a:
            continue
        title, url = html.unescape(a.group(1)), a.group(2)
        g = lambda cls: (lambda x: strip_tags(x.group(1)) if x else None)(re.search(rf'<div class="{cls}">(.*?)</div>', b, re.S))
        meta = g("v-card-meta") or ""
        loc, _, mil = meta.partition("·")
        date_txt = g("v-card-date")
        posted, method = None, None
        dm = re.fullmatch(r"([A-Za-z]{3})\s+(\d{1,2})", date_txt or "")
        if dm:
            posted = date_without_year(int(dm.group(2)), MONTHS.get(dm.group(1).lower(), 1), snap)
            method = "listed_date_no_year"
        elif date_txt and re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_txt):
            posted, method = dt.date.fromisoformat(date_txt), "listed_date"
        elif date_txt:
            posted = relative_to_date(date_txt, snap)
            method = "relative_time" if posted else None
        out.append(dict(
            ad_id=re.search(r"-(\d+)$", url).group(1) if re.search(r"-(\d+)$", url) else url, url=url, title=title,
            category=None, price_raw=g("v-card-price"), mileage_raw=mil.strip() or None, location=loc.strip() or None,
            body_type_raw=None, condition_raw=None, is_dealer=None, is_top_ad="promoted" in m.group(0)[:40],
            posted_date=posted, posted_date_method=method, time_label=date_txt, year_hint=g("v-card-year"),
            listing_total=total))
    return out


def parse_page(site: str, page: str, snap: dt.datetime):
    """Return (layout, list of card dicts)."""
    if site.startswith("ikman"):
        if "window.initialData" in page:
            return "ikman_json", parse_ikman_json(page, snap)
        return "ikman_legacy", parse_ikman_legacy(page, snap)
    if 'class="v-card' in page:
        return "riyasewana_card", parse_riyasewana_card(page, snap)
    return "riyasewana_list", parse_riyasewana_list(page, snap)
