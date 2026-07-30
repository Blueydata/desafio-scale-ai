# 01 — Diagnosis

Every defect below was found by reading the traces and the data, not by guessing
at the prompt. They are listed in the order they were blocking.

## 1. The template's tools discarded their own results

Three limits in `agents/agente_desafio.py` capped what the agent could ever see,
independently of how well it reasoned.

```python
def buscar_roteiros(consulta: str, k: int = 1) -> list[dict]:
    return buscar(consulta, k=1)        # k is accepted, then ignored

def consultar_sql(sql: str) -> list[dict]:
    return executar_sql(interna)[:1]    # every result set truncated to one row

UsageLimits(request_limit=3)            # no room to search, fix a query, answer
```

`buscar_roteiros` advertised a `k` parameter and hardcoded `k=1`, so every
semantic search returned a single chunk regardless of what the model asked for.
`consultar_sql` truncating to one row silently breaks every "top N" question.
Three requests leave no budget to search, correct a failed query and answer in
the same run.

Fixed in `fix(agent): stop the tools from discarding their own results`.

## 2. `eval.py` crashed before measuring anything

```python
print(f"[{i:3d}/...] {simbolo}  ({q['categoria']}) ...")
```

Neither `benchmark/test.json` nor `benchmark/val_participante.json` carries a
`categoria` field, so the harness raised `KeyError` on the first question. The
category is now derived from the fields that do exist (`sql`, `filmes`).
Scoring logic was not touched.

## 3. A thread race in the collection cache

pydantic-ai runs each synchronous tool in a worker thread. As soon as the model
issues two searches in one turn, both reach `colecao()` concurrently.
ChromaDB's `SharedSystemClient` keeps state in an unsynchronised class-level
dict, and two simultaneous `PersistentClient` constructions corrupt it:

```
KeyError: '<path>'                                        # first failure
AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'   # after
```

The second message is raised from ChromaDB's cleanup path while the original
exception is being handled, so it masks the cause entirely.

`lru_cache` does not prevent this. It memoises the *result*; it does not stop
two threads from running the function body at once. The cache is now an explicit
dict guarded by a lock with double-checked locking.

This defect is latent in the template: it needs the model to call two tools in
one turn to fire, which becomes common once retrieval is worth using.

## 4. Environment: an index built with `sudo`

On the development machine, `data/chroma/` was owned by `root` with mode
`755`/`644`. Every search failed with:

```
InternalError: error returned from database: (code: 8)
attempt to write a readonly database
```

ChromaDB's `PersistentClient` opens the SQLite file read-write even for pure
queries: it needs the WAL, the write lock, and it drains pending records from
`embeddings_queue` into the HNSW segment on load. Without write permission it
fails, and the half-constructed client then produces defect 3's `AttributeError`
on every subsequent call.

**This is not a defect of the challenge.** It was caused locally by running
`scripts/build_index.py` under `sudo`. Confirmed by chunk count: the shipped
index would contain 18,584 chunks under the template's chunking, the local one
contained 26,253, which matches the modified chunking exactly. A freshly
downloaded `data/` is owned by the user and never hits this.

It is documented because it produced the 16.7% figure, and because a guard was
added so the failure is legible if anyone else reproduces it:

```
o indice em <path> nao e gravavel (provavelmente foi criado com sudo).
O Chroma precisa escrever mesmo so para consultar. Corrija com:
    sudo chown -R $(id -un):staff <path>
```

On a correctly unpacked dataset the guard never fires.

## 5. `tools/q` was a symptom, not a strategy problem

The challenge suggests watching the `tools/q` column. It read 0.3, which looks
like an agent that refuses to use its tools. It was arithmetic from the crash:
the 14 catalogue questions used about two calls each and the other 70 used zero
because they raised before reaching a tool. Once retrieval worked the same agent
went to 3-4 calls per question with no prompt change.

The lesson recorded here: read the error column before interpreting the metrics.
Of 84 questions, 70 carried a populated `erro` field, which pointed straight at
the cause.
