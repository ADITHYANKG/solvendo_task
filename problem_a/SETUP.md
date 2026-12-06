# Setup

Nothing to install. The matcher uses only the Python 3 standard library.

Requirements: Linux with `bash` and `python3` (3.8 or newer). Tested on Ubuntu (WSL2) with Python 3.12 and on Windows with Python 3.13.

```bash
chmod +x run.sh          # only if the executable bit was lost when unzipping
./run.sh register_a.csv register_b.csv matches.csv
```

Run time: 34 s on one core (`taskset -c 0`) for 50,000 × 50,000 rows. Memory: under 1 GB.

`src/weights.json` holds the learned model weights and must stay next to `src/reconcile.py`.

Optional, not needed to produce matches: `src/train.py` re-learns the weights and re-measures accuracy from `sample_key.csv`. It needs `numpy`.

```bash
python3 src/train.py register_a.csv register_b.csv sample_key.csv          # measure only
python3 src/train.py register_a.csv register_b.csv sample_key.csv --write  # also rewrite weights.json
```
