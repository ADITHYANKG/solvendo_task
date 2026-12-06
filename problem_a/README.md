# Problem A: The Reconciler

```bash
./run.sh register_a.csv register_b.csv matches.csv     # about 34 s on one core, standard library only
```

Expected score (details in `claims.json`): **precision ≈ 0.98, recall ≈ 0.94, F1 ≈ 0.96**.

## What I found in the data first

I profiled the data and the sample key before writing the matcher. These findings shaped the design:

| Finding | Consequence |
|---|---|
| Names differ by case, spacing, punctuation, legal form (`Ltd`/`LIMITED`/`L.T.D.`), abbreviations (`Intl.`, `Bros.`, `Engg.`, `O/S`) and typos (`Gropu`, `Grantie`, `FisheriesA G`) | Normalise names first, then compare them in a typo-tolerant way |
| In every true pair where both rows have a jurisdiction, they agree (1,405 of 1,405) | A jurisdiction conflict is near-fatal evidence |
| `registry_ref` differs by its prefix letter but the digits agree (`A88648104` ↔ `B88648104`) | Compare digits only. This is the strongest single signal. |
| About 6% of true pairs are **renamed companies** with completely different names | They can only be found through registry ref, address or exact date |
| The same root name appears with a different industry word or country, and those are *different* companies | Name similarity alone produces false positives |
| `05/04/1990` can be read day-first or month-first | Keep both readings and count agreement if either reading matches |
| Some rows put the address in the city column | Detect the swap and repair it |
| 66 of 2,500 sample A records match 2–3 B records (duplicates inside B) | No forced one-to-one matching |

## How it works (`src/`)

1. **`normalize.py`**: for names, it expands abbreviations, splits off the legal form as a canonical code, and keeps a "squashed" string with no spaces, so broken spacing doesn't matter. It also handles dates (one or two possible readings), 3-letter city keys (`MUN` = `Munchen`), address keys and registry digits.
2. **Blocking**: we never compare all 50k × 50k pairs. A pair is considered only if it shares a key:
   - root + industry, with typo-tolerant variants of the root (first 4 letters, last 4 letters, sorted letters, which catches swapped letters) and of the industry (first 3 letters)
   - the name with doubled letters collapsed
   - a name prefix, used only when one name looks cut off
   - registry digits, address, and exact date + country/city, which catch renamed companies
3. **Cheap gate**: bigram Dice ≥ 0.75, a cut-off name, or an identifying field must agree. This shrinks the 1.0M candidates to 151k, so the slower features fit the time limit.
4. **Features + logistic model**: about 30 agree/disagree features per pair (name similarity, root and industry agreement, legal-form compatibility, jurisdiction, city, date, registry, address, renamed-company evidence). Weights are learned by `train.py` from the sample key and stored in `weights.json`.
5. **Decision**: keep a pair if its probability is ≥ 0.3 and within 0.3 of the best candidate for that A record.

## How I measured

`src/train.py` runs 5-fold cross-validation **split by A record**, so every number is measured on records the weights were not trained on. Precision is measured only on predicted pairs whose A record is in the sample. Because the key lists *all* matches for those records, that measurement is fair. A bootstrap over records gives the intervals. Every mistake goes to `eval/errors.txt`, and I read that file to choose each improvement.

| Version | Out-of-fold F1 | Runtime |
|---|---|---|
| Baseline (name + field features, wide blocking) | 0.963 | far too slow (5M pairs) |
| Tighter typo-tolerant blocking + cheap gate | 0.964 | 45 s on Windows, 34 s on Linux, one core |
| + compatible legal-form typos, industry conflict, rename features | **0.965** (0.958–0.971) | same |

## Known weaknesses

- **Renamed companies with no identifying field.** About 4% of true pairs share only country, city and legal form. I don't guess these, because guessing would cost more precision than it gains in recall. This sets recall's ceiling at about 0.96.
- **Look-alikes that differ only in industry** (`Varika International Metals` vs `Varika International Paper`) when other fields agree. These cause most of the remaining false positives.
- **One B record claimed by several A records.** A has internal duplicates too, so this happens legitimately, and I allow it. But when it happens our pairs are only about 89% correct (156 sample-checked pairs) against 98% overall. A "keep only the strongest claims on each B" rule could help, but the gain is at most about 0.003 F1, inside the noise, so I left it out and spent the time on Problem B.
- The abbreviation list is generic English, but I built it after reading this data. A test set with new abbreviations would lower recall somewhat.
- The weights are learned from 2,500 labelled records. If the hidden files come from a different noise process, the threshold may no longer be optimal.

## Use of AI

I used multiple AI tools during this assessment.

ChatGPT: Initially used to analyze the problem statement, explore possible approaches, and understand the technical requirements.

Claude Code (Opus 5.5): Used for implementation, using Plan Mode to plan the solution before coding.

I directed the problem-solving process, reviewed Claude's suggested solutions and generated code, and ran multiple tests and experiments. I independently executed the code, evaluated the outputs and matching results, and made adjustments based on the observed performance.

The AI conversation histories are included with the submission to provide transparency into the development process, including the iterations, corrections, experiments, and changes in approach.

The Claude Code prompt history is in [`PROMPT_HISTORY.md`](PROMPT_HISTORY.md) to show how the work developed, including the iterations, corrections and changes in approach. It contains every prompt I typed and Claude's replies, with each tool call summarised in one line.
