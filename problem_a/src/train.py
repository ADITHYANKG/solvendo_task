#!/usr/bin/env python3
"""Offline tool (not needed by run.sh). Learns the logistic weights from
sample_key.csv and measures quality honestly with cross-validation.

    python3 train.py register_a.csv register_b.csv sample_key.csv [--write]

How the measurement works
  * sample_key.csv lists 2,500 A records with ALL of their true B matches
    (or none). Our matches.csv covers all 50,000 A records; we can only judge
    the pairs whose A record is in the sample.
      precision = correct predicted pairs / predicted pairs   (A in sample)
      recall    = correct predicted pairs / key pairs
  * K-fold by A record: weights are learned on 4/5 of the sample A records
    and scored on the other 1/5, so no number below is measured on data the
    model was trained on.
  * Bootstrap over A records gives an interval for F1.
Requires numpy (training only).
"""
import csv
import hashlib
import json
import os
import random
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import reconcile as R  # noqa: E402

K_FOLDS = 5
L2 = 1.0


def read_key(path):
    key = {}
    with open(path, newline="", encoding="utf-8") as f:
        rd = csv.reader(f)
        next(rd)
        for a, b in rd:
            key.setdefault(a.strip(), set())
            if b.strip():
                key[a.strip()].add(b.strip())
    return key


def fold_of(rid):
    return int(hashlib.md5(rid.encode()).hexdigest(), 16) % K_FOLDS


def fit_logistic(X, y, l2=L2, iters=30):
    """Plain Newton-Raphson logistic regression with L2 (bias not penalised)."""
    w = np.zeros(X.shape[1])
    reg = np.full(X.shape[1], l2)
    reg[0] = 0.0
    for _ in range(iters):
        z = np.clip(X @ w, -30, 30)
        p = 1.0 / (1.0 + np.exp(-z))
        g = X.T @ (p - y) + reg * w
        H = (X * (p * (1 - p))[:, None]).T @ X + np.diag(reg + 1e-6)
        step = np.linalg.solve(H, g)
        w -= step
        if np.abs(step).max() < 1e-6:
            break
    return w


def prf(pred, key, arids):
    """pred: set of (a,b); key: dict a->set(b); arids: A ids to evaluate on."""
    tp = fp = fn = 0
    for a in arids:
        truth = key[a]
        got = pred.get(a, set())
        tp += len(got & truth)
        fp += len(got - truth)
        fn += len(truth - got)
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return p, r, f, tp, fp, fn


def main():
    a_path, b_path, k_path = sys.argv[1:4]
    write = "--write" in sys.argv
    t0 = time.time()
    A, B = R.load(a_path), R.load(b_path)
    key = read_key(k_path)
    aidx = {r.rid: i for i, r in enumerate(A)}
    bidx = {r.rid: j for j, r in enumerate(B)}
    pairs = R.candidates(A, B)
    print(f"candidates: {len(pairs):,} pairs ({time.time()-t0:.1f}s)")

    # Blocking recall: the hard ceiling on recall.
    keypairs = {(aidx[a], bidx[b]) for a, bs in key.items() for b in bs}
    print(f"blocking recall: {len(keypairs & pairs)}/{len(keypairs)} = "
          f"{len(keypairs & pairs)/len(keypairs):.4f}")

    # Features for every candidate pair whose A is in the sample (labelled)
    # and for all pairs (to produce predictions).
    in_sample = {aidx[a] for a in key}
    lab_rows, lab_y, lab_a = [], [], []
    for i, j in pairs:
        if i in in_sample:
            lab_rows.append(R.features(A[i], B[j]))
            lab_y.append(1.0 if B[j].rid in key[A[i].rid] else 0.0)
            lab_a.append((i, j))
    X = np.array(lab_rows)
    y = np.array(lab_y)
    folds = np.array([fold_of(A[i].rid) for i, _ in lab_a])
    print(f"labelled candidate pairs: {len(y):,} (positives {int(y.sum())})")

    # Out-of-fold probabilities.
    oof = np.zeros(len(y))
    for k in range(K_FOLDS):
        tr, te = folds != k, folds == k
        w = fit_logistic(X[tr], y[tr])
        oof[te] = 1.0 / (1.0 + np.exp(-np.clip(X[te] @ w, -30, 30)))

    arids = list(key)

    def predict(threshold, rel):
        best = {}
        for (i, j), p in zip(lab_a, oof):
            if p > best.get(i, 0):
                best[i] = p
        pred = {}
        for (i, j), p in zip(lab_a, oof):
            if p >= threshold and p >= best[i] - rel:
                pred.setdefault(A[i].rid, set()).add(B[j].rid)
        return pred

    print("\nthreshold sweep (out-of-fold):")
    best_cfg = None
    for rel in (1.0, 0.5, 0.3):
        for t in (0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8):
            p, r, f, tp, fp, fn = prf(predict(t, rel), key, arids)
            print(f"  rel={rel:.1f} t={t:.1f}  P={p:.4f} R={r:.4f} F1={f:.4f}  tp={tp} fp={fp} fn={fn}")
            if best_cfg is None or f > best_cfg[0]:
                best_cfg = (f, t, rel)
    f, t, rel = best_cfg
    print(f"best: t={t} rel={rel} F1={f:.4f}")

    # Bootstrap over sample A records for an interval.
    pred = predict(t, rel)
    rng = random.Random(7)
    fs, ps, rs = [], [], []
    for _ in range(1000):
        s = [rng.choice(arids) for _ in arids]
        p_, r_, f_, *_ = prf(pred, key, s)
        ps.append(p_); rs.append(r_); fs.append(f_)
    q = lambda v: (np.percentile(v, 2.5), np.percentile(v, 97.5))  # noqa: E731
    print(f"bootstrap 95%: P {q(ps)}  R {q(rs)}  F1 {q(fs)}")

    # Error listing for inspection.
    errs = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "eval", "errors.txt")
    os.makedirs(os.path.dirname(errs), exist_ok=True)
    pscore = {pair: p for pair, p in zip(lab_a, oof)}
    with open(errs, "w", encoding="utf-8") as fo:
        for a in arids:
            got, truth = pred.get(a, set()), key[a]
            ra = A[aidx[a]]
            for b in got - truth:
                rb = B[bidx[b]]
                fo.write(f"FP p={pscore[(aidx[a], bidx[b])]:.2f} | {fmt(ra)} || {fmt(rb)}\n")
            for b in truth - got:
                rb = B[bidx[b]]
                ps_ = pscore.get((aidx[a], bidx[b]))
                fo.write(f"FN p={'blocked' if ps_ is None else f'{ps_:.2f}'} | {fmt(ra)} || {fmt(rb)}\n")
    print(f"errors written to {os.path.normpath(errs)}")

    if write:
        w = fit_logistic(X, y)
        out = {"weights": {k: round(float(v), 4) for k, v in zip(R.FEATURES, w)},
               "threshold": t, "rel": rel,
               "trained_on": "all 2,500 A records in sample_key.csv"}
        with open(os.path.join(R.HERE, "weights.json"), "w", encoding="utf-8") as fo:
            json.dump(out, fo, indent=2)
        print("weights.json written:")
        for k, v in out["weights"].items():
            print(f"  {k:18} {v:+.3f}")


def fmt(r):
    return (f"{r.raw!r} [{r.legal}] jur={r.jur} city={r.city} y={r.year} "
            f"d={sorted(r.dates)[:1]} ref={r.ref} addr={r.addr}")


if __name__ == "__main__":
    main()
