"""Standardisation rules shared by the parser: make/model spelling, prices, mileage,
fuel/transmission/engine lookups, town -> district, segment, non-car filter.

Every lookup table lives in config/ so the rules can be read and edited without code.
"""
import csv
import re
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config"

YEAR_RE = re.compile(r"(?<!\d)(19[5-9]\d|20[0-2]\d)(?!\d)")
CC_RE = re.compile(r"(?<!\d)(\d{3,4})\s?cc\b", re.I)


def norm_text(s: str) -> str:
    s = (s or "").lower().replace("_", " ")
    s = re.sub(r"[^\w\s\-/.]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


@lru_cache(maxsize=None)
def make_aliases():
    rows = list(csv.DictReader(open(CONFIG / "make_aliases.csv", encoding="utf-8")))
    # longest alias first so "maruti suzuki" wins over "maruti", "land rover" over "land"
    return sorted(((r["alias"], r["make"]) for r in rows), key=lambda x: -len(x[0]))


@lru_cache(maxsize=None)
def model_specs():
    specs = {}
    for r in csv.DictReader(open(CONFIG / "model_specs.csv", encoding="utf-8")):
        aliases = [a.strip() for a in r["aliases"].split("|") if a.strip()]
        specs.setdefault(r["make"], []).append((r, aliases))
    return specs


@lru_cache(maxsize=None)
def town_district():
    return {r["town"]: r["district"] for r in csv.DictReader(open(CONFIG / "town_district.csv", encoding="utf-8"))}


DISTRICTS = ["Colombo", "Gampaha", "Kalutara", "Kandy", "Matale", "Nuwara Eliya", "Galle", "Matara",
             "Hambantota", "Jaffna", "Kilinochchi", "Mannar", "Vavuniya", "Mullaitivu", "Batticaloa",
             "Ampara", "Trincomalee", "Kurunegala", "Puttalam", "Anuradhapura", "Polonnaruwa", "Badulla",
             "Monaragala", "Ratnapura", "Kegalle"]


def to_district(location: str):
    t = norm_text(location).replace("-", " ")
    if not t:
        return None
    for d in DISTRICTS:  # ikman 2019+ already gives the district
        if t == d.lower():
            return d
    td = town_district()
    if t in td:
        return td[t]
    first = t.split(",")[0].strip()
    return td.get(first)


def parse_title(title: str, year_hint=None):
    """Split a listing title into make / model / variant / year.

    Returns (make, model, variant, year). Anything not recognised stays None; the raw
    title is always kept in its own column.
    """
    t = norm_text(title)
    t = re.sub(r"([a-z])(\d{3,4}cc)", r"\1 \2", t)
    t = re.sub(r"\s(car|suv|jeep)$", " ", t)  # Riyasewana appends the category word
    t = re.sub(r"\b(for sale|registered|unregistered|brand new|reconditioned)\b", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    years = YEAR_RE.findall(t)
    hint = str(year_hint) if year_hint is not None else ""
    year = int(years[-1]) if years else (int(hint) if YEAR_RE.fullmatch(hint) else None)
    if years:
        t = re.sub(r"(?<!\d)" + years[-1] + r"(?!\d)", " ", t)
    make = None
    rest = t
    for alias, mk in make_aliases():
        if t == alias or t.startswith(alias + " ") or t.startswith(alias + "-"):
            make, rest = mk, t[len(alias):].strip(" -")
            break
    model = None
    if make and make in model_specs():
        best = None
        for r, aliases in model_specs()[make]:
            for a in aliases:
                if rest == a or rest.startswith(a + " ") or rest.startswith(a + "-"):
                    if best is None or len(a) > len(best[1]):
                        best = (r["model"], a)
        if best:
            model, rest = best[0], rest[len(best[1]):].strip(" -")
            if any(ch.isdigit() for ch in best[1]) and best[1] != model.lower():
                rest = (best[1] + " " + rest).strip()  # keep the model code (e.g. 320d, c200) as the variant
    if make == "BMW" and not model:
        m = re.match(r"(\d)(\d\d)([a-z]{0,2})\b", rest)
        if m:
            model = f"{m.group(1)} Series"  # 523i, 118d, 740li ... -> n Series; the code stays in the variant
    if make and not model and rest:
        model = rest.split(" ")[0].title()  # unknown model: first word, flagged by model_source
        rest = rest[len(rest.split(" ")[0]):].strip()
    variant = re.sub(r"\s+", " ", rest).strip() or None
    return make, model, variant, year


def lookup_spec(make, model):
    for r, _ in model_specs().get(make, []):
        if r["model"] == model:
            return r
    return None


FUEL_WORDS = [("plug-in hybrid", "hybrid"), ("phev", "hybrid"), ("hybrid", "hybrid"), ("e-power", "hybrid"),
              ("electric", "electric"), (" ev", "electric"), ("diesel", "diesel"), ("petrol", "petrol"),
              ("turbo diesel", "diesel")]
TRANS_WORDS = [(re.compile(r"\b(automatic|auto|tiptronic|cvt)\b(?!\s*biography)"), "automatic"),
               (re.compile(r"\bmanual\b"), "manual")]


DIESEL_CODE = re.compile(r"\b(\d{3}d|x\d ?\d{2}d|[a-z]?\d{3} ?(cdi|bluetec)|\d\.\d ?(tdi|crdi|d-4d|dci|vgt))\b")


def fuel_from(title, make, model):
    t = " " + norm_text(title) + " "
    for w, f in FUEL_WORDS:
        if w in t:
            return f, "title"
    if DIESEL_CODE.search(t):
        return "diesel", "title"
    s = lookup_spec(make, model)
    if s and s["fuel_typical"]:
        return s["fuel_typical"], ("lookup_exact" if s["fuel_exact"].upper() == "TRUE" else "lookup_typical")
    return None, None


def transmission_from(title, make, model):
    t = " " + norm_text(title) + " "
    for w, v in TRANS_WORDS:
        if w.search(t):
            return v, "title"
    s = lookup_spec(make, model)
    if s and s["transmission_typical"]:
        return s["transmission_typical"], "lookup_typical"
    return None, None


def engine_from(title, make, model):
    m = CC_RE.search(title or "")
    if m:
        return int(m.group(1)), "title"
    s = lookup_spec(make, model)
    if s and s["engine_cc_typical"]:
        return int(s["engine_cc_typical"]), "lookup_typical"
    return None, None


def body_from(make, model):
    s = lookup_spec(make, model)
    return (s["body_type_typical"], "lookup_typical") if s and s["body_type_typical"] else (None, None)


def parse_price(s):
    """'Rs 4,575,000' -> (4575000, negotiable=False, unit_flag). 'Negotiable' -> (None, True, None)."""
    raw = (s or "").strip()
    low = raw.lower()
    if not raw:
        return None, False, None
    if "negotiable" in low and not re.search(r"\d", low):
        return None, True, None
    digits = re.sub(r"[^\d]", "", raw.split("/")[0])
    if not digits:
        return None, False, None
    unit = "per_period" if re.search(r"/\s*(month|day|week)|per\s+(month|day)|monthly|lease", low) else None
    return int(digits), ("negotiable" in low), unit


def parse_mileage(s):
    if s is None:
        return None
    m = re.search(r"([\d,]+)\s*(\(km\)|km)", s, re.I)
    return int(m.group(1).replace(",", "")) if m else None


# --- segment rule ----------------------------------------------------------------------
# Applied in this order; the first rule that matches wins. Written down here because the
# price index and the exposure map both depend on it.
#   1. hybrid_ev : fuel_type is hybrid or electric
#   2. luxury    : make is in LUXURY_MAKES
#   3. suv       : body_type is suv (from the ad, the category page, or the model lookup)
#   4. economy   : everything else
LUXURY_MAKES = {"BMW", "Mercedes-Benz", "Audi", "Lexus", "Land Rover", "Jaguar", "Porsche", "Volvo",
                "Bentley", "Rolls-Royce", "Ferrari", "Lamborghini", "Maserati", "Cadillac", "Hummer", "Tesla",
                "Mini"}


def segment(fuel_type, make, body_type):
    if fuel_type in ("hybrid", "electric"):
        return "hybrid_ev"
    if make in LUXURY_MAKES:
        return "luxury"
    if body_type == "suv":
        return "suv"
    if make is None:
        return None
    return "economy"


NON_CAR = re.compile(r"\b(for rent|rent a car|rent-a-car|hire|wedding|tour|taxi service|spare|parts?|"
                     r"alloy wheel|tyres?|battery|engine for|gear box|gearbox|shell|buffer|bumper|"
                     r"headlight|tail ?light|mirror|seat cover|wanted|to buy|lease|leasing)\b", re.I)


def is_non_car(title, category=None):
    if category and category.lower() not in ("cars", "car", "suvs", "suv", "jeeps", "jeep"):
        return True
    return bool(NON_CAR.search(title or ""))
