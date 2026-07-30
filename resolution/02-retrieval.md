# 02 — Retrieval

All numbers here come from a deterministic offline harness: for each screenplay
question whose gold answer appears verbatim in the referenced film's script,
check whether any of the top-k retrieved chunks contains it. No LLM involved, so
the measurements are repeatable and free.

Two denominators appear below. **70** is every question that names a film,
including the behind-the-scenes ones whose answer is in no source. **54** is the
subset whose answer is actually present in the screenplay, which is the only
honest denominator for a retrieval metric.

## The k curve

Recall over the 54 answerable questions, with the film filter and query prefix
applied:

| k | recall | chars returned per search |
|---|---|---|
| 25 | 85.2% | ~60k |
| 35 | 88.9% | ~84k |
| **40** | **94.4%** | ~96k |
| 50 | 94.4% | ~120k |
| 60 | 96.3% | ~144k |
| 80 | 100% | ~192k |

The template's effective k was 1. The knee is at 40, which is the default;
80 is the ceiling for escalation.

A floor of 20 is enforced inside the tool. The traces show the model frequently
passing an explicit `k=5` or `k=10` despite the default, and the facts that
decide these questions sit at ranks 8-15. Below 20 recall drops without the
model being able to observe it: when the answer is absent from the context there
is nothing to reason from, and the failure looks like a confident wrong answer
rather than a missing source.

This single parameter is what fixed the two-part questions. "The car model AND
the amount" was never a reasoning failure; at k=25 the second fact was simply
not retrieved.

## The film filter

Restricting a search to the film the question is about is the largest single
lever measured, over the 70 questions at k=8:

| configuration | recall@8 |
|---|---|
| no filter | 22/70 (31.4%) |
| with filter | 33/70 (47.1%) |
| with filter + query prefix | 35/70 (50.0%) |

The problem is that ChromaDB matches metadata by exact equality. A title one
character off (`Seven` for `Se7en`, `Matrix` for `The Matrix`) returns an empty
result set rather than an error, and the agent concludes the fact is not in the
screenplay. Asking the model to produce the exact spelling is therefore a silent
failure mode.

`resolver_filme` maps an approximate title onto the exact indexed title:
normalise accents and case, then exact match, then prefix match in either
direction, then containment, resolving ties by closest length.

```
'se7en'                -> 'Se7en'
'matrix'               -> 'The Matrix'
'Inception (A Origem)' -> 'Inception'
'Shawshank'            -> 'The Shawshank Redemption'
'xyz'                  -> None
```

`detectar_filmes` extracts the titles a question mentions by whole-word match
against the catalogue, longest first, skipping titles already covered by a
longer match. Titles whose normalised form is three characters or fewer are
ignored because they false-positive on ordinary Portuguese words.

Measured over every question in both splits that names a film: **100% precision,
100% recall** (77 titles, 0 false positives, 0 misses). The resolved titles are
appended to the question before the run, so the model is given the exact string
rather than asked to reproduce it.

`buscar` also retries unfiltered when a filtered query returns nothing, so a
title outside the index degrades to a broad search instead of an empty list.

## The BGE query prefix

`bge-*-en-v1.5` is asymmetric: trained with an instruction prefix on the query
side only, passages embedded raw. The template embedded queries through the same
function used for documents, so every search ran slightly out of distribution.

```python
PREFIXO_QUERY = "Represent this sentence for searching relevant passages: "
```

Queries now go through `_embed_query` and are passed as `query_embeddings=`, so
the collection's own embedding function still handles documents untouched. This
matters for compatibility: the prebuilt index has documents embedded *without* a
prefix, and that remains correct.

Effect on the rank of the passage that answers the question:

| query | without prefix | with prefix |
|---|---|---|
| Voight-Kampff test replicant | 8 | **2** |
| fishing boat they hunt the shark with | 2 | **1** |
| hotel where the Torrance family stays | 2 | 2 |
| computerized defense system, war on humanity | 2 | 3 |

Aggregate recall@8 moves from 33/70 to 35/70. Small on average, decisive on the
rare-proper-noun cases.

## Literal search

Dense retrieval with bge-small is weak precisely where this benchmark lives:
names of boats, hotels, car models, prices, invented terminology. The borrowed
identity in Gattaca is not in the top 30 *even when the search is already
restricted to Gattaca*.

`buscar_termo` runs a case-insensitive regex against ChromaDB's full-text index,
optionally restricted to one film. Spaces become `\s+` so a phrase still matches
when the screenplay breaks it across lines; if the full phrase misses, the
longest word is retried alone.

`$regex` was chosen over `$contains` because `$contains` is case-sensitive:

```
$contains "Voight-Kampff"  -> 5 chunks
$contains "voight-kampff"  -> 0 chunks
$regex "(?i)voight.?kampff" -> 5 chunks
```

A model that lowercases its queries would silently get nothing.

This is also the only reliable way to answer "which of these two screenplays
contains X". For the question about a character choking on peanuts, the decisive
chunk in `jurassic-park.txt` ranks 84th-90th of 111 under dense search, beyond
even k=80. The literal differential settles it immediately: `peanut` returns 2
hits in Jurassic Park and 0 in The Silence of the Lambs.

## Chunking

The template cut screenplays into fixed 2800-character windows with no overlap,
so a fact on a boundary was split across two chunks. Windows are now 2400
characters with 400 of overlap, snapping to the nearest line break in the last
200 characters.

Measured effect, recall over the 70 questions:

| k | template chunking | overlapping chunking |
|---|---|---|
| 8 | 32/70 | 35/70 |
| 25 | 45/70 | 46/70 |
| 60 | 52/70 | 52/70 |

The gain shrinks to nothing at the operating point. It is kept because it is
free and helps at low k, but it is not load-bearing, and it only takes effect
after `scripts/build_index.py` is re-run. **The index shipped with the dataset
was built with the template chunking**, so evaluators running against the
downloaded `data/` get the middle column, and the agent's measured accuracy does
not depend on which of the two is in place.

A hypothesis that was checked and discarded: chunk truncation. bge-small caps at
512 tokens, and 2400 characters of screenplay could in principle exceed that.
Measured over Blade Runner's 104 chunks: 233 to 493 tokens, median 371. Nothing
is truncated.

## Index integrity

Verified once, offline, so that later failures could be attributed correctly:

- 26,253 chunks, 237 distinct films, 384 dimensions.
- `filmes.sqlite` reports 237 films with `tem_roteiro=1`; the index contains
  exactly those 237.
- All 43 films referenced by the benchmark are present.
- 255 screenplay files exist on disk against 237 indexed. The 18 unindexed ones
  are films with `tem_roteiro=0`. Only one of them (`interstellar`) is named in
  the submission set, by a box-office question answered from SQL, so the gap
  costs nothing.
- 654 records sit permanently in `embeddings_queue`. ChromaDB replays them into
  the in-memory HNSW on load, and `col.count()` returns the full 26,253, so
  queries see everything. It is a startup cost, not data loss.
