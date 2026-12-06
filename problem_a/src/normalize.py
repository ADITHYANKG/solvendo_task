"""Field normalisation for company records.

Everything here is pure standard-library Python so the program runs on a
clean machine with no internet and no pip install.
"""
import re
import unicodedata
from datetime import date

# ---------------------------------------------------------------- names

# Word-level abbreviation expansion. Applied to tokens after punctuation is
# stripped. These are generic English / company-register abbreviations, not
# anything specific to the sample data.
ABBREV = {
    "intl": "international", "int": "international", "internat": "international",
    "bros": "brothers", "bro": "brothers",
    "inds": "industries", "ind": "industries", "indus": "industries",
    "tech": "technologies", "techs": "technologies", "technology": "technologies",
    "pharma": "pharmaceuticals", "pharm": "pharmaceuticals",
    "ent": "enterprises", "ents": "enterprises",
    "engg": "engineering", "eng": "engineering", "engr": "engineering",
    "elec": "electronics", "electr": "electronics",
    "chem": "chemicals", "chems": "chemicals",
    "infra": "infrastructure",
    "os": "overseas", "o/s": "overseas",
    "natl": "national", "nat": "national",
    "grp": "group", "gp": "group",
    "hldgs": "holdings", "hldg": "holdings",
    "mfg": "manufacturing",
    "svcs": "services", "svc": "services",
    "sys": "systems",
    "tex": "textiles",
    "log": "logistics",
    "fin": "finance",
    "&": "and",
}

# Legal-form phrases, longest first, mapped to a canonical code. They are
# stripped from the END of the name (repeatedly) to leave the "core" name.
LEGAL_FORMS = [
    ("private limited", "PVTLTD"), ("pvt limited", "PVTLTD"), ("pvt ltd", "PVTLTD"),
    ("private ltd", "PVTLTD"), ("p ltd", "PVTLTD"), ("pvtltd", "PVTLTD"),
    ("pte limited", "PTELTD"), ("pte ltd", "PTELTD"), ("pteltd", "PTELTD"),
    ("co ltd", "COLTD"), ("company limited", "COLTD"), ("co limited", "COLTD"),
    ("coltd", "COLTD"),
    ("kabushiki kaisha", "KK"), ("kk", "KK"),
    ("aktiengesellschaft", "AG"), ("ag", "AG"),
    ("gesellschaft mit beschrankter haftung", "GMBH"), ("gmbh", "GMBH"),
    ("limited liability company", "LLC"), ("llc", "LLC"),
    ("public limited company", "PLC"), ("plc", "PLC"),
    ("limited", "LTD"), ("ltd", "LTD"),
    ("ltda", "LTDA"), ("limitada", "LTDA"),
    ("incorporated", "INC"), ("inc", "INC"),
    ("corporation", "CORP"), ("corp", "CORP"),
    ("sarl", "SARL"), ("sa", "SA"),
    ("bv", "BV"), ("nv", "NV"),
    ("fze", "FZE"), ("fzco", "FZE"), ("fzc", "FZE"),
    ("pte", "PTELTD"),
]
_LEGAL_SORTED = sorted(((p.split(), c) for p, c in LEGAL_FORMS), key=lambda x: -len(x[0]))
_LEGAL_LAST = {p[-1] for p, _ in _LEGAL_SORTED}

# Legal form -> the country it implies. Used as a soft signal when the
# jurisdiction column is empty.
LEGAL_COUNTRY = {
    "PVTLTD": "IN", "PTELTD": "SG", "KK": "JP", "AG": "DE", "GMBH": "DE",
    "LTDA": "BR", "SARL": "FR", "BV": "NL", "NV": "NL", "FZE": "AE",
}

# Connector words carry real meaning ("X Steel" and "X Group Steel" can be
# different companies) but are frequent, so they get low weight.
CONNECTORS = {
    "group", "allied", "imports", "exports", "united", "and", "sons", "global",
    "national", "brothers", "overseas", "international", "co", "company",
}


def strip_accents(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


def _basic(s):
    s = strip_accents(s).lower()
    s = s.replace("o/s", " os ")
    s = s.replace("&", " and ")
    # drop dots so "p.l.c." -> "plc", "l.l.c." -> "llc", "co." -> "co"
    s = s.replace(".", "")
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.split()


def name_parts(raw):
    """Return (core_tokens, legal_code, squashed_string).

    core_tokens: list of normalised words without the legal form.
    legal_code:  canonical legal form or "".
    squashed:    core tokens joined with no spaces (robust to broken spacing
                 such as "FisheriesA G").
    """
    toks = _basic(raw)
    # Join a trailing run of single letters: "b v" -> "bv", "a g" -> "ag".
    i = len(toks)
    while i > 0 and len(toks[i - 1]) == 1 and toks[i - 1].isalpha():
        i -= 1
    if len(toks) - i >= 2:
        toks = toks[:i] + ["".join(toks[i:])]
    toks = [ABBREV.get(t, t) for t in toks]
    legal = ""
    changed = True
    while changed and toks and toks[-1] in _LEGAL_LAST:
        changed = False
        for p, code in _LEGAL_SORTED:
            if len(toks) > len(p) and toks[-len(p):] == p:
                toks = toks[:-len(p)]
                legal = legal or code
                changed = True
                break
    # "co" left at the end after stripping (e.g. "X Steel Co") is legal-ish
    if toks and toks[-1] == "co" and len(toks) > 1 and toks[-2] != "and":
        toks = toks[:-1]
        legal = legal or "CO"
    return toks, legal, "".join(toks)


# ---------------------------------------------------------------- cities

def city_key(raw):
    """Cities are sometimes cut to 3 letters ("SHA", "MUN", "CHI").
    Comparing on the first three letters handles that without a lookup table."""
    s = re.sub(r"[^a-z]", "", strip_accents(raw).lower())
    return s[:3]


# ---------------------------------------------------------------- dates

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _ok(y, m, d):
    try:
        date(y, m, d)
        return True
    except ValueError:
        return False


def parse_date(raw):
    """Return (year, set_of_(y,m,d)_candidates). An ambiguous 05/04/1990
    gives two candidates; a year-only value gives an empty set."""
    s = raw.strip()
    if not s:
        return None, frozenset()
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", s)
    if m:
        y, mo, d = map(int, m.groups())
        return y, frozenset({(y, mo, d)} if _ok(y, mo, d) else ())
    m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})", s)
    if m:
        a, b, y = map(int, m.groups())
        c = set()
        if _ok(y, b, a):
            c.add((y, b, a))  # dd/mm
        if _ok(y, a, b):
            c.add((y, a, b))  # mm/dd
        return y, frozenset(c)
    m = re.fullmatch(r"(\d{1,2})\s+([A-Za-z]{3})[a-z]*\.?\s+(\d{4})", s)
    if m:
        d, mon, y = m.groups()
        mo = _MONTHS.get(mon.lower())
        y, d = int(y), int(d)
        return y, frozenset({(y, mo, d)} if mo and _ok(y, mo, d) else ())
    m = re.fullmatch(r"([A-Za-z]{3})[a-z]*\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m:
        mon, d, y = m.groups()
        mo = _MONTHS.get(mon.lower())
        y, d = int(y), int(d)
        return y, frozenset({(y, mo, d)} if mo and _ok(y, mo, d) else ())
    m = re.fullmatch(r"(\d{4})", s)
    if m:
        return int(s), frozenset()
    m = re.search(r"(1[89]\d\d|20\d\d)", s)
    if m:
        return int(m.group(1)), frozenset()
    return None, frozenset()


# ---------------------------------------------------------------- address / ref

def addr_key(raw):
    s = strip_accents(raw).lower()
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    return s


def addr_number(raw):
    m = re.search(r"\d+", raw)
    return m.group(0) if m else ""


def ref_digits(raw):
    d = re.sub(r"\D", "", raw)
    return d if len(d) >= 5 else ""
