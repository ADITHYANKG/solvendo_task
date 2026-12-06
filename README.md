# Solvendo Internship 2026: Two Problems

| Folder | Problem | Answer | Expected score |
|---|---|---|---|
| [`problem_a/`](problem_a/) | The Reconciler: match company records across two registers | `matches.csv` | precision ≈ 0.98, recall ≈ 0.94, F1 ≈ 0.96 (`claims.json`) |
| [`problem_b/`](problem_b/) | The Verifier: check 30 statements against official sources | `answers.json` | 27 / 30 correct, Brier ≈ 0.17 (`claims_check.json`) |

Each folder has its own `README.md` (method, measurements, known weaknesses) and `PROMPT_HISTORY.md` (my AI conversation for that problem).

## Run Problem A

```bash
cd problem_a
./run.sh register_a.csv register_b.csv matches.csv   # Python 3 standard library only, about 34 s on one core
```

See [`problem_a/SETUP.md`](problem_a/SETUP.md) for details. The input data files are not in this repository: they are Solvendo's.

Both answer files pass the provided format checkers.
