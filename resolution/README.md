# Resolution write-up

Technical record of how the cinema QA agent was diagnosed and improved, and of
what was measured at every step, including the changes that were tried and
rejected.

## Result

| Block | Questions | Before | After |
|---|---|---|---|
| Catalogue (SQL) | 14 | 14/14 | **14/14** (100%) |
| Screenplay content | 52 | 0/52 | **52/52** (100%) |
| Behind-the-scenes | 18 | 0/18 | **8/18** (44%) |
| **Total** | **84** | **14/84 (16.7%)** | **74/84 (88.1%)** |

The "before" column is the first full run recorded in this work, on a machine
whose vector index had been built with `sudo` and was therefore unreadable by
the agent. That is an environment fault, not a property of the template, and it
is documented in [01-diagnosis.md](01-diagnosis.md) so the number is not read as
a like-for-like baseline. The template's own defaults were separately crippled
(a hardcoded `k=1`, SQL truncated to one row, a three-request budget), which is
what the early commits address.

Run-to-run variance on this benchmark is ±2 to 3 questions. Single runs are not
treated as evidence anywhere in this write-up; every adopted change is backed by
either a deterministic local measurement or a repeated sample.

## Contents

| Document | Covers |
|---|---|
| [01-diagnosis.md](01-diagnosis.md) | How each defect was found, with the evidence |
| [02-retrieval.md](02-retrieval.md) | Every change to the retrieval pipeline and its measured effect |
| [03-routing.md](03-routing.md) | Why some questions bypass retrieval entirely |
| [04-prompt.md](04-prompt.md) | Each prompt rule and the failure that produced it |
| [05-experiments.md](05-experiments.md) | All measurements, including the four rejected changes |
| [06-submission-audit.md](06-submission-audit.md) | Verifying the submission against the sources |
| [07-ceiling.md](07-ceiling.md) | Why this benchmark tops out near 92% |

## Constraints respected

- The LLM (`gpt-5.4-mini-2026-03-17`) is unchanged. The BGE query prefix is a
  text instruction the model was trained with, not a different model.
- The embedding model (`BAAI/bge-small-en-v1.5`) is unchanged. Documents are
  still embedded exactly as the prebuilt index has them.
- `responder(pergunta) -> {"resposta": str, "trace": list}` is unchanged.

## Reproducing the measurements

Everything under [05-experiments.md](05-experiments.md) that does not involve
the LLM is deterministic and runs offline against `data/`. Recall curves, index
coverage, chunking comparisons and the source sweeps cost nothing to re-run and
are the basis for the parameter choices; they should be preferred over full
benchmark runs when validating a change.
