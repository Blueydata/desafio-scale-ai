# 06 — Auditing the submission

The submission set has no gold answers, so accuracy on it cannot be measured.
But most of it can be *verified*: catalogue answers are derivable from the
database, and screenplay answers must appear in the screenplay. Only the
behind-the-scenes block is genuinely unverifiable.

Of 85 questions, **66 were verified against a source**. Five were wrong and were
corrected.

## Catalogue questions: 14/14 verified correct

Each answer was re-derived independently with SQL against `data/filmes.sqlite`
and compared to the submission. All 14 matched. The traps were checked
explicitly:

- **NULLs.** 169 films have `bilheteria_usd = NULL`, but no Nolan or Tom Cruise
  film does, so the sums and averages are unaffected.
- **"Second longest".** Correctly skips Gangs of Wasseypur (321 min) for Hamlet
  (242 min).
- **Integer part vs rounding.** 140.25 → 140 and 129449287.857 → 129449287, both
  truncated, consistent with how the questions are phrased.
- **Ties at rank boundaries.** Checked the item just past the cut in every
  ranking (Nolan ratings, genres, directors, votes). No ties, so no question is
  ambiguous.
- **Strict vs inclusive.** "More than 180 minutes" yields 40 films strictly, 44
  inclusively; the strict reading was used.
- **Difference check.** Inception 292,576,195 − Interstellar 188,020,017 =
  104,556,178, matching the submitted figure exactly.

## Screenplay questions: 47 confirmed, 5 contradicted

Each answer was checked against the referenced film's script. For "which of the
two" questions both scripts were checked; in every one the term appears in the
answered film and zero times in the other.

The five contradicted answers, with the screenplay's own words:

| Film | Submitted | Screenplay says |
|---|---|---|
| The Terminator | "T-800" | *"Cyber Dynamics Model 101"*. `T-800` occurs zero times |
| Reservoir Dogs | "Freddy Newendyke" | Mr. Blonde is *Vic Vega*; Freddy Newendyke is Mr. Orange |
| The Social Network | "Kirkland Facebook" | The site Mark builds is *Facemash*; the Kirkland facebook is the directory he downloads |
| Pelham One Two Three | "16" | *"sixteen passengers and the Conductor"*, and later *"the seventeen hostages"* |
| Fargo | "US$ 80 mil" | The kidnappers get the car plus *"half the ransom, forty thousand"* |

The pattern is consistent: parametric knowledge overriding the text (everyone
"knows" T-800), and total-versus-share confusion in a negotiation. Both are now
prompt rules; see [04-prompt.md](04-prompt.md).

All five were re-run through the corrected agent and now match the screenplay.
The Terminator question needed a second pass: the first correction traded one
wrong answer for another ("Series 4800", which is the designation of Skynet in
the same scene, not of the cyborg), which is what produced the entity-attribution
rule.

The other 80 answers were left untouched. Regenerating the whole file would have
resampled 67 verified-correct answers for no expected gain, and run-to-run
variance (±2-3) exceeds any plausible benefit.

## Four spot-checks that came back clean

- **`interstellar` is not indexed** (`tem_roteiro=0`), and it is named in the
  submission set. The question asks about box office and is answered from SQL,
  so nothing is lost.
- **A question matching `\bher\b`** turned out to be *Hannah and Her Sisters*,
  which is indexed; its answer ("shrimp puffs") occurs five times in the script.
- **Every SQL table and column** is already exposed to the agent. Nothing in the
  schema is unused.
- **`roteiro_chunk`** in the ER diagram is the ChromaDB collection, as
  `docs/diagrama-er.md` states, not a fourth table.

## Expected accuracy on the submission set

| Block | Count | Status |
|---|---|---|
| Catalogue | 14 | verified correct |
| Screenplay | 52 | 47 confirmed, 5 corrected and re-verified |
| Behind-the-scenes | 19 | unverifiable; ~10-11 expected from the measured rate |

Roughly **76-77 of 85, near 90%**. This is a calculation, not a measurement, and
the behind-the-scenes portion carries all of the uncertainty.
