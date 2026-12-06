#!/usr/bin/env python3
"""The Reconciler: match company records between two registers.

    python3 reconcile.py register_a.csv register_b.csv matches.csv

Pipeline
  1. load + normalise every record            (normalize.py)
  2. blocking: build cheap keys, only compare records sharing a key
  3. features: ~20 numbers describing how two records agree / disagree
  4. score: logistic model (weights in weights.json, learned from the
     sample key by train.py) -> probability that the pair is a match
  5. decide: keep pairs above a threshold, per-A best-first
"""
import csv
import json
import math
import os
import sys
import time
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from normalize import (CONNECTORS, LEGAL_COUNTRY, addr_key, addr_number,  # noqa: E402
                       city_key, name_parts, parse_date, ref_digits)

HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- records

class Rec:
    __slots__ = ("rid", "raw", "toks", "legal", "sq", "bigr", "tokset", "root",
                 "industry", "conn", "jur", "country", "city", "year", "dates",
                 "ref", "addr", "addrnum")


def _bigrams(s):
    return frozenset(s[i:i + 2] for i in range(len(s) - 1)) if len(s) > 1 else frozenset([s])


def make_rec(row):
    r = Rec()
    r.rid = row["record_id"].strip()
    r.raw = row.get("name", "") or ""
    city = (row.get("city") or "").strip()
    addr = (row.get("address_line") or "").strip()
    # Some rows put the street address in the city column, or vice versa.
    if any(ch.isdigit() for ch in city) or "," in city:
        if not addr:
            addr = city
        city = city.split(",")[-1].strip()
    if addr and not city and "," in addr:
        city = addr.split(",")[-1].strip()
    toks, legal, sq = name_parts(r.raw)
    r.toks, r.legal, r.sq = toks, legal, sq
    r.bigr = _bigrams(sq) if sq else frozenset()
    r.tokset = frozenset(toks)
    r.root = toks[0] if toks else ""
    r.industry = toks[-1] if len(toks) > 1 else ""
    r.conn = frozenset(t for t in toks[1:-1] if t in CONNECTORS)
    r.jur = (row.get("jurisdiction") or "").strip().upper()
    r.country = r.jur or LEGAL_COUNTRY.get(legal, "")
    r.city = city_key(city)
    r.year, r.dates = parse_date(row.get("incorporated") or "")
    r.ref = ref_digits(row.get("registry_ref") or "")
    r.addr = addr_key(addr) if any(ch.isdigit() for ch in addr) else ""
    r.addrnum = addr_number(addr)
    return r


def load(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return [make_rec(row) for row in csv.DictReader(f)]


# ---------------------------------------------------------------- blocking

MAX_BLOCK = 300  # keys shared by more records than this carry no information


def block_keys(r):
    """Keys designed so that one typo anywhere in the name still leaves at
    least one shared key, plus non-name keys for renamed companies."""
    k = []
    root, ind = r.root, r.industry
    if root:
        # A typo in the root still leaves its first 4, last 4 or its sorted
        # letters (transpositions) intact; a typo in the industry word is
        # covered by the key that uses only the industry's first 3 letters.
        k.append(("ri3", root, ind[:3]))
        k.append(("r4i", root[:4], ind))
        k.append(("R4i", root[-4:], ind))
        k.append(("rsi", "".join(sorted(root)), ind))
        if len(r.toks) > 2:
            # names cut short ("YORYER UNIT") or words dropped: root + 2nd word
            k.append(("r2", root, r.toks[1][:3]))
        # glued words ("ULMAVIFORGINGS") and doubled letters ("CEERAMICS")
        k.append(("dd", _dedup(r.sq)))
    if r.ref:
        k.append(("ref", r.ref))
    if r.addr:
        k.append(("addr", r.addr))
    for d in r.dates:
        if r.jur:
            k.append(("dj", d, r.jur))
        if r.city:
            k.append(("dc", d, r.city))
    return k


def _dedup(s):
    out = []
    for ch in s:
        if not out or out[-1] != ch:
            out.append(ch)
    return "".join(out)


def candidates(A, B):
    index = defaultdict(list)
    for j, b in enumerate(B):
        for key in block_keys(b):
            index[key].append(j)
    pairs = set()
    for i, a in enumerate(A):
        for key in block_keys(a):
            lst = index.get(key)
            if lst and len(lst) <= MAX_BLOCK:
                for j in lst:
                    pairs.add((i, j))
    # Truncated names lose their legal form ("Torara See"). Only for such
    # records, look up every record whose name starts the same way.
    def prefix_pass(Q, I, flip):
        pidx = defaultdict(list)
        for j, r in enumerate(I):
            if len(r.sq) >= 6:
                pidx[r.sq[:6]].append(j)
        for i, q in enumerate(Q):
            if not q.legal and len(q.sq) >= 6:
                lst = pidx.get(q.sq[:6], ())
                if len(lst) <= MAX_BLOCK:
                    for j in lst:
                        if I[j].sq.startswith(q.sq):
                            pairs.add((j, i) if flip else (i, j))
    prefix_pass(A, B, False)
    prefix_pass(B, A, True)
    return {p for p in pairs if worth_scoring(A[p[0]], B[p[1]])}


PREFILTER_DICE = 0.75


def worth_scoring(a, b):
    """Cheap gate before the expensive features. A pair goes on if the names
    are close by bigram Dice (computed in C via frozenset intersection), or
    if some non-name field links the two records (renamed companies)."""
    if a.bigr and b.bigr:
        if 2.0 * len(a.bigr & b.bigr) / (len(a.bigr) + len(b.bigr)) >= PREFILTER_DICE:
            return True
        if a.sq.startswith(b.sq) or b.sq.startswith(a.sq):
            return True
    if (a.ref and a.ref == b.ref) or (a.addr and a.addr == b.addr) or (a.dates & b.dates):
        return True
    return False


# ---------------------------------------------------------------- features

def _lev(a, b, cap=6):
    """Levenshtein distance with early exit at cap."""
    if a == b:
        return 0
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i] + [0] * len(b)
        lo = i
        for j, cb in enumerate(b, 1):
            v = min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb))
            cur[j] = v
            if v < lo:
                lo = v
        if lo > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def _tok_close(t, s):
    return t in s or any(len(t) > 3 and _lev(t, u, 2) <= 2 for u in s)


FEATURES = [
    "bias", "dice", "dice2", "lev_sq_norm", "exact_core", "root_eq", "root_close",
    "ind_eq", "ind_conflict", "tok_cover", "conn_eq", "truncated", "dedup_eq",
    "legal_eq", "legal_diff", "jur_eq", "jur_conflict", "country_conflict",
    "city_eq", "city_conflict", "date_eq", "year_eq", "date_conflict",
    "ref_eq", "ref_conflict", "addr_eq", "addr_conflict", "empty_name",
    "rn_ref", "rn_addr", "rn_date_city",
]

# Legal forms that a typo or abbreviation can turn into each other
# ("Pte Ltd" written "Pet. Ltd." parses as plain LTD).
_LEGAL_FAMILY = {"PTELTD": "LTD", "PVTLTD": "LTD", "COLTD": "LTD", "CO": "LTD"}


def _legal_compatible(x, y):
    return x == y or _LEGAL_FAMILY.get(x, x) == _LEGAL_FAMILY.get(y, y)


def features(a, b):
    f = dict.fromkeys(FEATURES, 0.0)
    f["bias"] = 1.0
    if a.sq and b.sq:
        inter = len(a.bigr & b.bigr)
        dice = 2.0 * inter / (len(a.bigr) + len(b.bigr))
        f["dice"] = dice
        f["dice2"] = dice * dice
        if dice > 0.55:
            d = _lev(a.sq, b.sq, 8)
            f["lev_sq_norm"] = 1.0 - min(d, 9) / max(len(a.sq), len(b.sq))
        f["exact_core"] = 1.0 if a.sq == b.sq else 0.0
        f["root_eq"] = 1.0 if a.root == b.root else 0.0
        f["root_close"] = 1.0 if (a.root != b.root and _lev(a.root, b.root, 2) <= 2) else 0.0
        f["ind_eq"] = 1.0 if (a.industry and (a.industry == b.industry or
                                              _lev(a.industry, b.industry, 2) <= 2)) else 0.0
        if (a.industry and b.industry and not f["ind_eq"]
                and not (a.sq.startswith(b.sq) or b.sq.startswith(a.sq))):
            f["ind_conflict"] = 1.0
        sa, sb = a.tokset, b.tokset
        cov = (sum(_tok_close(t, sb) for t in sa) + sum(_tok_close(t, sa) for t in sb))
        f["tok_cover"] = cov / (len(sa) + len(sb))
        f["conn_eq"] = 1.0 if a.conn == b.conn else 0.0
        # one name looks like a cut-off copy of the other
        if a.sq != b.sq and min(len(a.sq), len(b.sq)) >= 6:
            short, long_ = (a, b) if len(a.sq) < len(b.sq) else (b, a)
            if not short.legal and long_.sq.startswith(short.sq):
                f["truncated"] = 1.0
        if _dedup(a.sq) == _dedup(b.sq):
            f["dedup_eq"] = 1.0
    else:
        f["empty_name"] = 1.0
    if a.legal and b.legal:
        if a.legal == b.legal:
            f["legal_eq"] = 1.0
        elif not _legal_compatible(a.legal, b.legal):
            f["legal_diff"] = 1.0
    if a.jur and b.jur:
        if a.jur == b.jur:
            f["jur_eq"] = 1.0
        else:
            f["jur_conflict"] = 1.0
    elif a.country and b.country and a.country != b.country:
        f["country_conflict"] = 1.0
    if a.city and b.city:
        if a.city == b.city:
            f["city_eq"] = 1.0
        else:
            f["city_conflict"] = 1.0
    if a.year and b.year:
        if a.dates and b.dates:
            if a.dates & b.dates:
                f["date_eq"] = 1.0
            else:
                f["date_conflict"] = 1.0
        elif a.year == b.year:
            f["year_eq"] = 1.0
        else:
            f["date_conflict"] = 1.0
    if a.ref and b.ref:
        if a.ref == b.ref:
            f["ref_eq"] = 1.0
        else:
            f["ref_conflict"] = 1.0
    if a.addr and b.addr:
        if a.addr == b.addr:
            f["addr_eq"] = 1.0
        else:
            f["addr_conflict"] = 1.0
    # Evidence for a renamed company: names differ, but an identifying field
    # agrees. Separate features so the model can weigh them on their own.
    if f["dice"] < 0.5:
        f["rn_ref"] = f["ref_eq"]
        f["rn_addr"] = f["addr_eq"]
        f["rn_date_city"] = f["date_eq"] * f["city_eq"]
    return [f[k] for k in FEATURES]


# ---------------------------------------------------------------- scoring

def load_weights(path=None):
    path = path or os.path.join(HERE, "weights.json")
    with open(path, encoding="utf-8") as f:
        w = json.load(f)
    return [w["weights"].get(k, 0.0) for k in FEATURES], w.get("threshold", 0.5), w


def prob(x, w):
    z = sum(xi * wi for xi, wi in zip(x, w))
    if z < -30:
        return 0.0
    return 1.0 / (1.0 + math.exp(-z))


def score_all(A, B, pairs, w):
    out = []
    for i, j in pairs:
        p = prob(features(A[i], B[j]), w)
        if p > 0.05:
            out.append((i, j, p))
    return out


def decide(A, B, scored, threshold, rel=0.0):
    """Keep every pair above threshold. `rel` optionally drops pairs much
    weaker than the best candidate of the same A record."""
    best = defaultdict(float)
    for i, j, p in scored:
        if p > best[i]:
            best[i] = p
    res = []
    for i, j, p in scored:
        if p >= threshold and p >= best[i] - rel:
            res.append((A[i].rid, B[j].rid))
    return res


def main(a_path, b_path, out_path):
    t0 = time.time()
    A, B = load(a_path), load(b_path)
    t1 = time.time()
    pairs = candidates(A, B)
    t2 = time.time()
    w, threshold, meta = load_weights()
    scored = score_all(A, B, pairs, w)
    t3 = time.time()
    matches = decide(A, B, scored, threshold, meta.get("rel", 1.0))
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n")
        for a, b in sorted(set(matches)):
            wr.writerow([a, b])
    t4 = time.time()
    sys.stderr.write(
        f"loaded {len(A)}+{len(B)} in {t1-t0:.1f}s; {len(pairs)} candidate pairs in {t2-t1:.1f}s; "
        f"scored in {t3-t2:.1f}s; wrote {len(set(matches))} matches; total {t4-t0:.1f}s\n")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(*sys.argv[1:])
