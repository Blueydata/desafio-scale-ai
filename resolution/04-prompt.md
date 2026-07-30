# 04 — Prompt

Every rule in `INSTRUCOES` traces to an observed failure. None was added
speculatively, and rules that measured worse were removed (see
[05-experiments.md](05-experiments.md)).

## Search strategy

**Always pass the film filter; prefer the supplied title.** The filter is worth
about 16 points of recall and ChromaDB matches metadata exactly, so a near-miss
spelling returns nothing silently. The question arrives with the resolved titles
appended, so the model copies rather than reconstructs.

**Describe the scene in English, not the question.** The screenplays are in
English and the embedding model is English-only. `"Quint's fishing boat name"`
retrieves better than a translated restatement of the question.

**Fire the literal search on rare concrete terms in the first round.** Derived
from the peanut/solar-plexus question, where the decisive chunk ranks 84th-90th
of 111 under dense search: no viable k reaches it, and only a literal lookup
does. Running both searches in parallel costs one extra call.

**"Which of these two screenplays" — positive evidence wins.** The earlier
instruction said to pick the more likely film when search was inconclusive, and
the agent used that licence to choose the film where it had found *nothing* over
the one where it had found part of the scene. The rule is now explicit: never
choose the film where nothing was found if something was found in the other; if
both are empty, count literal occurrences of the key terms and take the larger.

**Never answer "neither" or "both".** A refusal scores identically to a wrong
answer, so a forced choice is free expected value. This changed an observed
"Nenhum dos dois" into a real (if wrong) pick, and later into a correct one once
the evidence rule landed.

## Extraction

Each of these encodes a specific observed error.

**In a negotiation, the answer is the agreed figure, not the opening offer.**
The Gladiator scene contains 8,000 / 6,000 / 1,000 / 9,000 / 500 / 7,000. The
agent had the closing line in context (rank 2 of 20) and still answered 6,000,
the first counter-offer. The screenplay's resolution is *"I'll take the lions,
the panther, the Numidian and this one for 7,000"*.

**Check the qualifier: total versus share.** The Fargo deal is "eighty thousand
bucks" of ransom of which the kidnappers keep "half the ransom, forty thousand".
Both numbers are in the same chunk; which one is correct depends entirely on how
the question is phrased.

**Check who is speaking.** In Gran Torino, Walt's daughter-in-law says he worked
at a Ford plant for *twenty-eight* years and Walt says *thirty*. The literal
search returns her line first. The question asks what Walt says.

**Check which entity a designation refers to.** In The Terminator, the same
interrogation scene names both the cyborg (*"Cyber Dynamics Model 101"*) and the
defence system (*"a modified Series 4800"*). An early fix traded one wrong
answer for the other before this rule was added.

**Sum all components of a total.** The Pelham hijackers hold *"sixteen
passengers and the Conductor"*, which is seventeen hostages, and the screenplay
later says so outright. Stopping at the first number gives sixteen.

**The screenplay outranks the model's memory.** Everyone "knows" the Terminator
is a T-800; the string does not occur in the script. Mr. Blonde's real name is
Vic Vega, not Freddy Newendyke, who is Mr. Orange. Both were wrong in the
submission until audited. When a question says "in the screenplay of X", the
text is the authority.

**Cite the supporting line and its speaker in the rationale.** Forces the model
to locate evidence rather than pattern-match.

## Answer format

The evaluator normalises (strips accents, case and punctuation, collapses
thousands separators) and then checks whether any gold alias is a substring of
the answer. These rules make a *correct* answer more likely to match. They do
not list alternative answers, which would be gaming the matcher rather than
answering.

**Digits, with the spelled form as backup.** Several gold sets accept only the
digit form, so "oito" alone fails where "8 (oito)" passes. Short numbers must
stand alone: the matcher rejects `72` inside `1972`.

**Money as "3,2 milhões (3.2 million)", never expanded, never rounded.** Gold
aliases are written the way people speak; `3.200.000` normalises to `3200000`
and matches nothing. One question was lost by answering "cerca de US$ 3 milhões"
against a gold of 3,2 million.

**Measurements with both units.** One gold set accepts `40 pés`, `40 feet` and
`12 metros` — the same quantity in three forms — but has no digit-only alias, so
"40" alone fails.

**Full personal names.** "Harvey Keitel" contains "Keitel", so the complete name
matches both the full and surname aliases; the reverse is not true.

**Terms taken from a screenplay quoted in English with a translation beside
them.** Translating from memory drifts to a neighbouring word: the Braveheart
crossbow demonstration targets a *melon*, and the agent answered "melancia"
(watermelon), losing a question whose fact it had retrieved correctly.

This last category is mostly insurance. An audit of the 74 correct answers in
one run found that **33 matched on a single alias**, meaning a slightly different
but equally correct phrasing would have failed. On the submission set, where
there is no gold to check against, that fragility is the real risk.

## Behind-the-scenes policy

The template's prompt said *"Nao invente fatos: use sempre consultar_sql ou
buscar_roteiros"*. Since those answers exist in no local source, that line
guaranteed 0 of 18. The policy is now: attempt at most two searches, then answer
from the model's own knowledge, directly and without hedging; never deduce a
count by tallying occurrences in a screenplay; and always give a concrete value
when a value is asked for, since a qualitative answer ("about half") scores the
same as no answer.
