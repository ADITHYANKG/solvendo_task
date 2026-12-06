# Problem B: The Verifier

| File | What it is |
|---|---|
| `answers.json` | 30 verdicts with confidence, primary source and one-line reasoning. Passes `check_format.py`. |
| `claims_check.json` | Expected score: 27 correct, Brier ≈ 0.17 |
| `evidence.md` | Audit trail: for every claim, the official URL read, the quoted line(s) and the decision |
| `expected_score.py` | Computes the expected score from `answers.json`. It is checked against the scoring table in the problem PDF. |

## Method

1. **Group by authority.** I grouped the 30 statements by the body that has the authority to settle them:
   - UN Treaty Collection depositary records (13)
   - NATO (5)
   - WTO (3)
   - authentic treaty texts (2)
   - statements resting on private, anonymous or press-only material (6)
   - one statement citing an NGO press release, which I checked against the depositary record instead
2. **Read the live official pages, not memory.** Counts change: treaty parties, WTO members, withdrawals in 2025–26. The UN status pages showed "status as at 06-12-2026" and had no actions dated 4–6 December, so they match the `as_of` date.
3. **Check every part of each statement.** Most false statements are true in all but one detail:
   - signatories reported as parties (c-05, c-17, c-26)
   - wrong ordinal (c-07, c-21)
   - accession described as signature plus ratification (c-16)
   - 120 days written as 60 (c-19)
   - "once" when it happened twice (c-10)
   - two facts joined where only one is true (c-14)
   - an out-of-date count (c-02)
4. **Unverifiable is used only on purpose.** I used it where the statement rests on material that is, by its own description, private, confidential or unofficial, so no official public document can settle it.

## Confidence rubric

| Confidence | When |
|---|---|
| 0.95 | Official record read; its exact wording settles the statement |
| 0.88–0.93 | Official record settles it, but a quote came through a summarising tool, or the statement combines several facts |
| 0.70–0.90 | Unverifiable. Higher when the statement itself says the material is confidential; lower when some budget or procedural document might exist |
| 0.60 | Real doubt about how the grader reads the wording (c-09) |

## The hardest call: c-09

The statement says Article 126 *specifies* that the Statute entered into force on 1 July 2002.

- The date is correct.
- But Article 126 states only a rule: the first day of the month after the 60th day following the 60th deposit. The date itself appears only on the UN status page.
- The problem says a statement counts as supported only if the cited document says so.

I chose **contradicted at 0.60**, because the article doesn't say what the statement claims it says. I kept the confidence low because a grader could reasonably treat the claim as essentially true.

## Limits

- Quotes from the NATO and WTO pages came through a fetch tool that summarises pages. I confirmed the UN figures and footnotes directly in the raw HTML.
- "Unverifiable" means I found no public official document. That is harder to prove than a fact.

## Use of AI

I used multiple AI tools during this assessment.

ChatGPT: Used initially to understand the problem statement, explore verification strategies, and identify suitable approaches for evaluating the claims.

Claude Code (Opus 5.5): Used for research assistance, analyzing the claims, identifying relevant official primary sources, and developing preliminary verdicts.

I reviewed the AI-generated research and suggested answers, checked the supporting sources, and independently evaluated the evidence before finalizing the verdicts and confidence scores.

I also cross-checked the claims against available official documentation rather than relying solely on AI-generated summaries. I reviewed and adjusted the confidence scores based on the strength of the available evidence.

I used Claude Code with research sub-agents to fetch the official pages. The prompt history is in [`PROMPT_HISTORY.md`](PROMPT_HISTORY.md). It contains every prompt I typed, Claude's replies, each tool call, and each sub-agent's brief and report.
