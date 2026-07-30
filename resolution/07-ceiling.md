# 07 — Where this benchmark tops out

## The arithmetic

| Block | Questions | Achieved | Ceiling | Why |
|---|---|---|---|---|
| Catalogue | 14 | 14 | 14 | Deterministic from SQL |
| Screenplay | 52 | 52 | 52 | recall@80 is 100%; the answer is always retrievable |
| Behind-the-scenes | 18 | 8-10 | ~11 | No local source; bounded by the model's own knowledge |
| **Total** | **84** | **74** | **~77 (92%)** | |

The screenplay and catalogue blocks are solved. Everything left is in the
18 behind-the-scenes questions, and their bound is not an engineering problem.

## Why the third block is bounded

Their answers exist in no local source. That was verified three independent
ways, including a sweep over a 120M-character corpus with digit/spelled/unit
variants ([03-routing.md](03-routing.md)). The only channel is the model's
parametric memory, and that was measured: sampling the tool-free agent five
times per question gives **pass@5 = 11/18**. In seven of the eighteen the model
does not produce the correct answer even once in five attempts, and there is
nothing to look it up in.

So 77/84 assumes a perfect screenplay block *and* an oracle that picks the right
sample out of five for every behind-the-scenes question. Realistically the range
is 74-77.

## An important qualification

`pass@5 = 11/18` is the ceiling **of one prompt sampled five times**, not a
property of the model. A better elicitation prompt raises it, and one did: the
production-historian framing moved the mean from 8.7 to 9.7 and the worst case
from 7 to 9. Presenting `pass@5` as a hard model limit would be overclaiming.

What the number does establish is that no amount of *retrieval* work touches
this block, since there is nothing to retrieve.

## What 95% would require

95% is 80/84. With the other two blocks perfect, that needs 14/18 on
behind-the-scenes, which exceeds the measured five-sample oracle by three
questions. Not reachable from local data and parametric memory.

Three ways a different solution could exceed the ceiling:

1. **An external source.** The rules forbid changing the model and the output
   contract; they do not forbid adding a web search tool. These facts are all
   publicly documented, so this would resolve most of the block. It is the only
   path that plausibly reaches 95%. It was not taken: it requires network access
   at evaluation time, and if the evaluation runs offline all 18 questions fail,
   which is worse than the current state.

2. **Better elicitation.** Legitimate, generalises, and demonstrably worth 1-2
   questions. The adopted fallback prompt is one step down this path; more is
   available.

3. **Exploiting the matcher.** The evaluator accepts an answer if any gold alias
   appears as a substring, so listing several candidate answers per question
   would inflate the score. This was deliberately not done. It is gaming the
   grader rather than answering, it is fragile if the final grading differs, and
   it would not survive scrutiny in a comparison between submissions.

The distinction drawn throughout this work is between formatting *one* answer so
a correct answer matches (adopted, see [04-prompt.md](04-prompt.md)) and
supplying several different answers hoping one matches (rejected).
