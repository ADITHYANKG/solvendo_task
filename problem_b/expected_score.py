#!/usr/bin/env python3
"""Compute the expected score for claims_check.json from answers.json.

    python3 expected_score.py answers.json

Scoring (from the problem PDF): confidence c goes on the chosen verdict, and
(1-c)/2 on each of the other two. Brier = sum of squared errors over the 3
verdicts. That gives:
    right:  (1-c)^2 + 2*((1-c)/2)^2       = 1.5*(1-c)^2
    wrong:  c^2 + ((1+c)/2)^2 + ((1-c)/2)^2 = 1.5*c^2 + 0.5

If my confidence is honest (the verdict is right with probability c), the
expected score of one answer is
    c * 1.5*(1-c)^2 + (1-c) * (1.5*c^2 + 0.5)
and the expected number correct is the sum of c.
"""
import json
import sys


def brier(c, right):
    return 1.5 * (1 - c) ** 2 if right else 1.5 * c ** 2 + 0.5


def expected(c):
    return c * brier(c, True) + (1 - c) * brier(c, False)


def self_test():
    # Values from the table in the problem PDF.
    assert abs(brier(1.0, True) - 0.000) < 1e-9
    assert abs(brier(0.9, True) - 0.015) < 1e-9
    assert abs(brier(0.7, True) - 0.135) < 1e-9
    assert abs(brier(0.5, True) - 0.375) < 1e-9
    assert abs(brier(0.7, False) - 1.235) < 1e-9
    assert abs(brier(0.9, False) - 1.715) < 1e-9
    assert abs(brier(1.0, False) - 2.000) < 1e-9
    # "right 70 of 100, write 0.7 every time -> 0.465"
    assert abs(expected(0.7) - 0.465) < 1e-9


def main(path):
    self_test()
    answers = json.load(open(path, encoding="utf-8"))
    cs = [a["confidence"] for a in answers]
    n = len(cs)
    exp_correct = sum(cs)
    exp_brier = sum(expected(c) for c in cs) / n
    by = {}
    for a in answers:
        by.setdefault(a["verdict"], []).append(a["confidence"])
    print(f"answers: {n}")
    for v, l in sorted(by.items()):
        print(f"  {v:13} {len(l):2}  mean confidence {sum(l)/len(l):.3f}")
    print(f"expected_correct = {exp_correct:.2f}")
    print(f"expected_brier   = {exp_brier:.4f}")
    return exp_correct, exp_brier


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
