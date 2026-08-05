# 01 — Diagnóstico

Todo defeito abaixo foi encontrado lendo os traces e os dados, não chutando no
prompt. Estão na ordem em que bloqueavam.

## 1. As tools do template descartavam os próprios resultados

Três limites em `agents/agente_desafio.py` restringiam o que o agente podia ver,
independentemente de quão bem ele raciocinasse.

```python
def buscar_roteiros(consulta: str, k: int = 1) -> list[dict]:
    return buscar(consulta, k=1)        # k é aceito e depois ignorado

def consultar_sql(sql: str) -> list[dict]:
    return executar_sql(interna)[:1]    # todo resultado truncado em uma linha

UsageLimits(request_limit=3)            # sem espaço para buscar, corrigir e responder
```

`buscar_roteiros` anunciava um parâmetro `k` e fixava `k=1`, então toda busca
semântica devolvia um único trecho, não importava o que o modelo pedisse. O
`consultar_sql` truncando em uma linha quebra silenciosamente qualquer pergunta
de "top N". Três requisições não deixam orçamento para buscar, corrigir uma query
que falhou e responder na mesma execução.

Corrigido em `fix(agent): stop the tools from discarding their own results`.

## 2. O `eval.py` quebrava antes de medir qualquer coisa

```python
print(f"[{i:3d}/...] {simbolo}  ({q['categoria']}) ...")
```

Nem `benchmark/test.json` nem `benchmark/val_participante.json` trazem o campo
`categoria`, então o harness levantava `KeyError` na primeira pergunta. A
categoria passou a ser derivada dos campos que existem (`sql`, `filmes`). A
lógica de correção não foi tocada.

## 3. Uma corrida de threads no cache da coleção

O pydantic-ai roda cada tool síncrona numa worker thread. Assim que o modelo
dispara duas buscas no mesmo turno, as duas chegam a `colecao()` ao mesmo tempo.
O `SharedSystemClient` do ChromaDB guarda estado num dict de classe sem
sincronização, e duas construções simultâneas de `PersistentClient` corrompem
esse dict:

```
KeyError: '<path>'                                        # primeira falha
AttributeError: 'RustBindingsAPI' object has no attribute 'bindings'   # depois
```

A segunda mensagem é levantada no caminho de limpeza do ChromaDB enquanto a
exceção original está sendo tratada, o que mascara a causa por completo.

O `lru_cache` não protege disso. Ele memoiza o *resultado*; não impede duas
threads de executarem o corpo da função ao mesmo tempo. O cache virou um dict
explícito protegido por lock com dupla checagem.

Esse defeito é latente no template: precisa que o modelo chame duas tools no
mesmo turno para disparar, o que passa a ser comum assim que a busca vale a pena.

## 4. Ambiente: um índice construído com `sudo`

Na máquina de desenvolvimento, `data/chroma/` pertencia ao `root` com modo
`755`/`644`. Toda busca falhava com:

```
InternalError: error returned from database: (code: 8)
attempt to write a readonly database
```

O `PersistentClient` do ChromaDB abre o SQLite em modo leitura-escrita mesmo
para consultas puras: ele precisa do WAL, do lock de escrita, e drena registros
pendentes da `embeddings_queue` para o segmento HNSW no load. Sem permissão de
escrita ele falha, e o cliente meio-construído passa a produzir o `AttributeError`
do defeito 3 em toda chamada seguinte.

**Isso não é um defeito do desafio.** Foi causado localmente por rodar o
`scripts/build_index.py` sob `sudo`. Confirmado pela contagem de chunks: o índice
distribuído teria 18.584 chunks com o chunking do template, o local tinha 26.253,
que casa exatamente com o chunking modificado. Um `data/` recém-baixado pertence
ao usuário e nunca cai nisso.

Está documentado porque produziu o número de 16,7%, e porque uma guarda foi
adicionada para que a falha seja legível se alguém reproduzir:

```
o indice em <path> nao e gravavel (provavelmente foi criado com sudo).
O Chroma precisa escrever mesmo so para consultar. Corrija com:
    sudo chown -R $(id -un):staff <path>
```

Num dataset descompactado normalmente a guarda nunca dispara.

## 5. O `tools/q` era sintoma, não problema de estratégia

O desafio sugere olhar a coluna `tools/q`. Ela marcava 0,3, o que parece um
agente que se recusa a usar as ferramentas. Era aritmética do crash: as 14
perguntas de catálogo usavam cerca de duas chamadas cada e as outras 70 usavam
zero, porque estouravam antes de chegar a uma tool. Com a busca funcionando, o
mesmo agente foi para 3-4 chamadas por pergunta sem nenhuma mudança de prompt.

A lição registrada aqui: leia a coluna de erro antes de interpretar as métricas.
Das 84 perguntas, 70 tinham o campo `erro` preenchido, e ele apontava direto para
a causa.
