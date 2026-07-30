# 05 — Experiments

Everything measured, including the four changes that were tried and reverted.
The rejected ones are kept because they are the more useful record: they mark
directions that look obvious and do not work.

## Method

Two kinds of measurement, deliberately separated.

**Offline, deterministic, free.** Recall curves, index coverage, chunking
comparison, source sweeps, title extraction. No LLM. Repeatable, so a difference
of one question is real. These drove every parameter choice.

**Online, sampled, paid.** Benchmark runs and prompt A/B tests. Run-to-run
variance is ±2 to 3 questions on 84, so a single run cannot distinguish a
1-question improvement from noise. Prompt variants were therefore sampled three
times each and judged on mean *and* worst case, and block-level tests were used
in preference to full runs (an 18-question block costs about US$0.11 against
US$1.20 for the full benchmark).

## Full benchmark runs

| # | Configuration | Total | SQL | Screenplay | Behind-scenes |
|---|---|---|---|---|---|
| 1 | k↑, filter, prefix, literal search | 72/84 | 14/14 | 50/52 | 8/18 |
| 2 | + budget 120k, K_MAX 40 | 70/84 | 14/14 | 48/52 | 8/18 |
| 3 | + budget 200k, K_MAX 60, two-part rules | 72/84 | 14/14 | 49/52 | 9/18 |
| 4 | + `partes` schema field | **68/84** | 14/14 | 47/52 | 7/18 |
| 5 | = run 3 (field reverted) | 71/84 | 14/14 | 48/52 | 9/18 |
| 6 | k=40, routing | 72/84 | 14/14 | 49/52 | 9/18 |
| 7 | + format and no-refusal rules | 74/84 | 14/14 | 50/52 | 10/18 |
| 8 | + literal-first, evidence-wins, extraction rules | **74/84** | 14/14 | **52/52** | 8/18 |

Run 8 is the committed state. Its total equals run 7 but its composition is
better: the screenplay block is complete for the first time, and the
behind-the-scenes block resampled low (that block ranges 7-10 across runs and is
untouched by any change in run 8).

## Rejected: self-consistency on behind-the-scenes questions

Hypothesis: sampling the tool-free agent several times and taking the majority
would recover questions the model half-knows.

18 questions × 5 samples:

```
mean accuracy of a single sample   9.4/18  (52.2%)
majority vote of 5                 9/18    (50.0%)
pass@5 (any sample correct)        11/18   (61.1%)
distinct answers per question      2.9 of 5
```

**Rejected.** Voting gained nothing. 12 of the 18 are all-or-nothing (5/5 or
0/5): the model either knows the fact or does not, and sampling cannot create
knowledge. Even a perfect oracle picking the best of five reaches only 11/18.

## Rejected: "ignore the retrieved passage, trust your memory"

Hypothesis: since retrieval interferes on behind-the-scenes questions, telling
the model to discount retrieved passages would fix it.

**Rejected: 6/18 against 9/18.** The agent also ignored the "at most one search"
instruction and still made 3-9 calls. Prompt instructions are not a reliable way
to stop a behaviour; removing the tool is. This failure is what motivated
routing.

One line from it was kept, because it targets a specific real error: never
deduce a count by tallying occurrences in a screenplay.

## Rejected: a `partes` field in the output schema

Hypothesis: forcing the model to enumerate each requested fact in a structured
field before answering would fix two-part questions.

**Rejected: 68/84, the worst run recorded.** Both blocks regressed. The agent
began substituting one part for the other rather than accumulating them (it
produced the ransom figure but dropped the car model, having previously done the
reverse) and started refusing two-film questions with "neither". Structured
decomposition made the answer more brittle, not more complete.

What actually fixed two-part questions was raising k. They were a retrieval
failure wearing a reasoning failure's clothes.

## Rejected: treating the chunking rewrite as load-bearing

Measured by building a separate index over the 43 benchmark films with the
template's chunking and comparing recall:

| chunking | r@8 | r@25 | r@60 |
|---|---|---|---|
| template (2800, no overlap) | 32/70 | 45/70 | 52/70 |
| overlapping (2400/400) | 35/70 | 46/70 | 52/70 |

Neutral at the operating point. Kept because it is free, but it is explicitly
not the source of any gain, and evaluators running against the shipped index get
the template chunking regardless.

## Adopted: k calibration

See [02-retrieval.md](02-retrieval.md) for the full curve. Screenplay block
moved from a ~48/52 average to ~50/52, and the three chronically failing
two-part questions became correct.

## Adopted: routing

7/18 → 10/18 on the behind-the-scenes block at roughly one eighth the cost, with
a classifier measured at 96.4% accuracy and zero costly errors. See
[03-routing.md](03-routing.md).

## Adopted: the fallback prompt

Three variants, three samples each, on the 18 behind-the-scenes questions:

| variant | samples | mean | union | always correct (3/3) |
|---|---|---|---|---|
| A: answer directly (previous) | 8, 11, 7 | 8.7 | 11 | 6 questions |
| **B: recall production context first** | **10, 9, 10** | **9.7** | 12 | **8 questions** |
| C: B + a warning about a specific trap | 8, 7, 12 | 9.0 | 12 | 8 questions |

B was adopted. The mean gain is about one question; the decisive property is the
floor, 9 against A's 7, and the widening of the reliably-correct set from 6 to 8
questions. Two questions moved from 2-of-3 to 3-of-3, which is stabilisation of
existing knowledge rather than new knowledge.

C's extra warning solved a problem that did not exist: all three variants already
answered the trap question correctly in every sample.

For a single-shot submission the floor matters more than the ceiling, which is
why the mean alone would have been the wrong criterion here.
