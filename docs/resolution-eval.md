# Resolution evaluation

> Entity resolution is the product, so its quality is **measured**, not asserted.
> This is a hand-labeled evaluation on the `oklahoma-2024` sample slice. Regenerate
> with `civicgraph eval`; the same numbers are asserted in CI
> (`tests/test_eval.py`) so quality can't silently regress.

## Method

The gold set ([`samples/eval_labels.json`](../src/civicgraph/samples/eval_labels.json))
is 12 hand-labeled pairs: 8 true cross-source matches and 4 non-matches. Each pair
names a source record on both sides; the evaluator looks up the raw node in each
source and asks whether resolution placed them in the **same canonical entity**,
then compares to the label. "Predicted same" means they ended up merged — the
real end-to-end outcome, not just a pairwise score.

The non-matches deliberately include *adversarial* cases: the two different
"James Carter"s, and two colleagues at the **same firm** (Whitfield vs Begaye —
same employer, same state, different name) to stress that a strong corroboration
can't overcome a weak name.

## Results

| Metric | Value |
|---|---|
| Labeled pairs | 12 (8 positive, 4 negative) |
| True positives | 8 |
| False positives | 0 |
| False negatives | 0 |
| True negatives | 4 |
| **Precision** | **1.00** |
| **Recall** | **1.00** |
| **F1** | **1.00** |

### Per-pair detail

| Outcome | Confidence | Gold | Pair |
|---|---:|:---:|---|
| TP | 1.000 | same | `fec:REDBUD` ↔ `lda:Redbud` |
| TP | 0.900 | same | `fec:REDBUD` ↔ `usaspending:REDBUD` |
| TP | 0.900 | same | `lda:Redbud` ↔ `usaspending:REDBUD` |
| TP | 1.000 | same | `fec:HEARTLAND` ↔ `usaspending:HEARTLAND` |
| TP | 1.000 | same | `lda:Tallgrass` ↔ `usaspending:TALLGRASS` |
| TP | 1.000 | same | `fec:SOONER STATE GOVERNMENT` ↔ `lda:Sooner State Government` |
| TP | 0.970 | same | `fec:WHITFIELD` ↔ `lda:Whitfield` |
| TP | 0.970 | same | `fec:BEGAYE` ↔ `lda:Begaye` |
| TN | 0.624 | diff | `fec:WHITFIELD` ↔ `fec:BEGAYE` (same firm, different people) |
| TN | 0.434 | diff | `fec:REDBUD` ↔ `fec:HEARTLAND` (different orgs) |
| TN | 0.234 | diff | `fec:CARTER` ↔ `lda:Carter` (different James Carters) |
| TN | 0.000 | diff | `fec:SOONER STATE GOVERNMENT` ↔ `fec:SOONER VICTORY` |

## What the numbers mean

- **Separation, not luck.** The weakest true match scores **0.90**; the strongest
  non-match scores **0.624**. The whole point is the *gap*: at the auto-merge
  threshold of **0.85**, nothing is close to being misclassified.
- **The hard negatives behave.** The two "James Carter"s land at **0.234** — a
  conflicting state (OK vs DC) plus mismatched employer overwhelms the identical
  name. Two real colleagues at the same firm reach **0.624** on shared
  employer+state but are held below the **0.65** review threshold by name
  dissimilarity — they aren't even surfaced as candidates, let alone merged.
- **Thresholds are confirmed, not fitted.** The defaults (`HIGH=0.85`,
  `LOW=0.65`) cleanly bracket the observed scores: every true match is ≥0.90,
  every non-match ≤0.624. Lowering `LOW` toward 0.60 would start surfacing the
  same-firm colleagues as review candidates; raising `HIGH` toward 0.90 still
  merges every true match. The configured values sit in the safe middle.

## Honest limitations

- This is a **small, synthetic** slice built to exercise the resolver's failure
  modes (name variants, cross-source corroboration, same-name people, same-firm
  colleagues). Perfect P/R here means the *mechanism* is sound on the cases it was
  designed to face — not that it will be perfect on the full federal firehose.
- Real data will introduce harder cases (nicknames, married names, transliteration,
  shared P.O. boxes, mass-donor lists). The design response is built in and
  unchanged: bias toward **surfacing candidates with confidence** over silent
  merges, and grow this labeled set as real slices are ingested (`M7`).
