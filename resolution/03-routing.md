# 03 — Routing behind-the-scenes questions away from retrieval

About a fifth of the benchmark asks about production facts rather than story
content: what a studio paid, where a scene was really shot, who was originally
cast, what a set accident cost. In `test.json` these are questions 15 to 32.

## The answers are in no local source

This was verified three times, each with a different method, because the whole
routing decision rests on it.

**Sweep 1** — normalised substring search for every gold alias across the 255
screenplays and the 1000 synopses. 16 of 18 had no match anywhere.

**Sweep 2** — the remaining apparent matches were checked in context. Every one
was coincidental, landing in an unrelated film:

| question | most specific alias | where it actually occurs |
|---|---|---|
| Shawshank maggot | "natural causes" | Dawn of the Dead, Godfather III |
| Inception corridor | "40 feet" | The Matrix, Frankenstein |
| Django glass | "crystal glass" | Hotel Rwanda, Godfather III |
| Predator's first actor | "van damme" | The Sixth Sense (a joke in dialogue) |
| Wilmington street | "keaton avenue" | nowhere |
| Se7en box | "shot bag" | nowhere |

Not one appears in the screenplay of the film its question is about.

**Sweep 3** — an independent audit over a 120M-character corpus: the 255
screenplays, a full dump of all three SQL tables including synopses, the 26,253
stored chunks with their metadata, and `docs/`. It searched digit and spelled
forms ("40 feet" / "forty feet"), converted units ("12 metros"), thousands
separators ("6333" / "6.333") and Portuguese/English variants. It confirmed
sweeps 1 and 2.

One genuine exception was found: the answer to the Reservoir Dogs budget
question is **Harvey Keitel**, who is in `filme_ator` as position 1 for that
film. So for a behind-the-scenes question whose answer is a credited actor or
the director, SQL *is* a local source. That is one question out of 18.

Also checked and cleared: the ER diagram shows a fourth entity, `roteiro_chunk`,
which is not an unused table. `docs/diagrama-er.md` states explicitly that it is
the ChromaDB collection. Every real table and every column is already exposed to
the agent through the schema in the prompt.

## Searching makes these questions worse

Not merely useless, actively harmful. The retrieved passage pulls the model away
from what it already knew.

| question | with search | without search |
|---|---|---|
| How many White Russians does the Dude drink? | 5 (counted occurrences in the script) | **9**, in 5 of 5 samples |
| Who originally played the Predator? | Kevin Peter Hall (the final actor) | **Jean-Claude Van Damme**, 5 of 5 |

Measured over all 18 questions:

| configuration | score |
|---|---|
| search at k=25 | 9/18 |
| search at k=40 | 7/18 |
| no search at all | 9/18 (mean 9.4 over 5 samples) |

Raising k, which helps screenplay questions substantially, *hurts* here: more
irrelevant context, more interference. The two regimes are opposed, and a single
k cannot serve both. That is what makes routing the right structure rather than
a parameter tweak.

## The classifier

A small agent labels each question as production-fact or story/catalogue, and
production facts go to the tool-free path.

Measured on all 84 benchmark questions against ground truth:

```
accuracy                              81/84  (96.4%)
behind-the-scenes correctly detected  15/18
story/catalogue correctly detected    66/66
false positives                        0     <- would cost retrieval
false negatives                        3     <- harmless, keeps current flow
```

**Zero false positives is what makes this safe to adopt.** The two error types
are not symmetric. Misrouting a behind-the-scenes question into the normal flow
just reproduces the previous behaviour. Misrouting a screenplay question away
from retrieval would destroy it. The classifier never made the expensive mistake
on either split, and `_e_bastidores` returns `False` on any exception, so an API
failure degrades to the old path rather than breaking the run.

Effect: the block went from 7/18 to 10/18, and cost dropped roughly eightfold
for those questions (US$0.11 versus US$0.94 for 18 questions) because they no
longer fire four to eight fruitless searches each.

## A caveat on the fallback's silence

`_e_bastidores` swallowing every exception is the right default, but it produced
one wrong conclusion during development. With the API quota exhausted, all 85
classification calls failed and returned `False`, which looked like "the
submission set contains no behind-the-scenes questions" rather than "the
classifier is down". The composition analysis built on it was invalid.

If this is extended, make that failure visible in a log line. The fallback
behaviour should stay as it is.
