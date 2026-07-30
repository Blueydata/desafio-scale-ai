"""Indice vetorial dos roteiros: fastembed (ONNX, sem torch) + ChromaDB local.

O indice ja vem construido em data/chroma/. Para reconstruir:
    uv run python scripts/build_index.py
"""

import argparse
import os
import threading
from functools import lru_cache
from pathlib import Path
from typing import Any

import chromadb
from chromadb.utils.embedding_functions import EmbeddingFunction

DATA = Path(__file__).resolve().parent.parent / "data"
CHROMA_DIR = DATA / "chroma"
COLECAO = "roteiros"
# Os roteiros estao em ingles e as consultas devem ser feitas em ingles (o
# agente traduz). bge-small-en-v1.5: 384d, ONNX, roda local sem GPU nem API.
MODELO_EMBEDDING = "BAAI/bge-small-en-v1.5"
# Os modelos bge-*-en-v1.5 sao treinados com instrucao APENAS do lado da query;
# os documentos vao crus. Sem esse prefixo a query fica fora da distribuicao de
# treino e o recall cai (ex.: "Voight-Kampff" sai do rank #8 para o #2 com ele).
PREFIXO_QUERY = "Represent this sentence for searching relevant passages: "


class FastEmbed(EmbeddingFunction):
    """Funcao de embedding do ChromaDB baseada em fastembed (ONNX, sem torch)."""

    def __init__(self, modelo: str = MODELO_EMBEDDING):
        from fastembed import TextEmbedding

        self._modelo = TextEmbedding(model_name=modelo)
        self._nome = modelo

    def __call__(self, input):  # noqa: A002 — assinatura exigida pelo Chroma
        return [e.tolist() for e in self._modelo.embed(list(input))]

    @staticmethod
    def name() -> str:
        return "fastembed"


_LOCK_COLECAO = threading.Lock()
_COLECOES: dict[str, Any] = {}


def _exigir_escrita(chroma_dir: Path) -> None:
    """Falha cedo e com mensagem util se o indice nao for gravavel.

    O PersistentClient do Chroma abre o SQLite em modo read-write (WAL, lock de
    escrita, drenagem da embeddings_queue para o HNSW). Sem permissao ele
    estoura "attempt to write a readonly database" e, pior, deixa o
    SharedSystemClient em estado quebrado: da chamada seguinte em diante o erro
    vira "'RustBindingsAPI' object has no attribute 'bindings'", que nao diz
    nada sobre a causa. Ja custou um benchmark inteiro rodando em 16%.
    """
    if not chroma_dir.exists():
        raise RuntimeError(
            f"indice nao encontrado em {chroma_dir}. Baixe a pasta data/ do "
            f"drive do desafio ou rode: uv run python scripts/build_index.py"
        )
    if not os.access(chroma_dir, os.W_OK) or not os.access(chroma_dir / "chroma.sqlite3", os.W_OK):
        raise RuntimeError(
            f"o indice em {chroma_dir} nao e gravavel (provavelmente foi criado "
            f"com sudo). O Chroma precisa escrever mesmo so para consultar. "
            f"Corrija com:\n    sudo chown -R $(id -un):staff {chroma_dir}"
        )


def colecao(chroma_dir: Path = CHROMA_DIR):
    """Retorna a colecao do ChromaDB em `chroma_dir`, criando se necessario.

    O cache e protegido por lock (e nao por lru_cache) de proposito: o
    pydantic-ai executa cada tool sincrona numa worker thread, entao duas
    buscas do mesmo turno chegam aqui em paralelo. O `SharedSystemClient` do
    Chroma guarda estado em dict de classe sem sincronizacao — duas criacoes
    simultaneas do PersistentClient corrompem esse dict e derrubam o cliente
    (KeyError no path, depois "RustBindingsAPI has no attribute bindings" em
    toda chamada seguinte). O lru_cache nao protege: ele memoiza o resultado,
    mas nao impede duas execucoes concorrentes do corpo da funcao.
    """
    chave = str(chroma_dir)
    col = _COLECOES.get(chave)
    if col is not None:
        return col
    with _LOCK_COLECAO:
        if chave not in _COLECOES:  # dupla checagem: outra thread pode ter criado
            _exigir_escrita(chroma_dir)
            cliente = chromadb.PersistentClient(path=chave)
            _COLECOES[chave] = cliente.get_or_create_collection(
                name=COLECAO,
                embedding_function=FastEmbed(),
                metadata={"hnsw:space": "cosine"},
            )
    return _COLECOES[chave]


@lru_cache(maxsize=1)
def _embedder():
    from fastembed import TextEmbedding

    return TextEmbedding(model_name=MODELO_EMBEDDING)


@lru_cache(maxsize=1024)
def _embed_query(consulta: str) -> tuple[float, ...]:
    """Embedding da CONSULTA, com o prefixo de instrucao do bge (ver PREFIXO_QUERY)."""
    vetor = next(iter(_embedder().embed([PREFIXO_QUERY + consulta])))
    return tuple(vetor.tolist())


def _formatar(texto: str, meta: dict, score: float | None) -> dict:
    return {
        "texto": texto,
        "filme_id": meta.get("filme_id"),
        "filme": meta.get("filme", ""),
        "ano": meta.get("ano"),
        "cena": meta.get("cena"),
        "personagens": meta.get("personagens", ""),
        "score": score,
    }


def buscar(consulta: str, k: int = 5, filme: str | None = None,
           chroma_dir: Path = CHROMA_DIR) -> list[dict]:
    """Busca semantica nos roteiros. `filme` restringe a um titulo exato."""
    where = {"filme": filme} if filme else None
    emb = list(_embed_query(consulta))
    r = colecao(chroma_dir).query(query_embeddings=[emb], n_results=max(1, int(k)), where=where)
    return [
        _formatar(texto, meta, round(1 - dist, 4))
        for texto, meta, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0])
    ]


LARGURAS_TABELA = {
    "filme": 25,
    "filme_id": 8,
    "ano": 5,
    "cena": 5,
    "personagens": 30,
    "texto": 60,
}
ORDEM_TABELA = ("filme", "filme_id", "ano", "cena", "personagens", "texto")


def _linha_tabela(filme: str, filme_id: str, ano: int, personagens: str, cena: int, texto: str) -> str:
    campos = {
        "filme": str(filme)[: LARGURAS_TABELA["filme"]],
        "filme_id": str(filme_id)[: LARGURAS_TABELA["filme_id"]],
        "ano": str(ano)[: LARGURAS_TABELA["ano"]],
        "cena": str(cena)[: LARGURAS_TABELA["cena"]],
        "personagens": str(personagens)[: LARGURAS_TABELA["personagens"]],
        "texto": texto.replace("\n", " ")[: LARGURAS_TABELA["texto"]],
    }
    return " | ".join(campos[c].ljust(LARGURAS_TABELA[c]) for c in ORDEM_TABELA)


def imprimir_chunks(n: int = 15, busca: str | None = None, filme: str | None = None, chroma_dir: Path = CHROMA_DIR) -> None:
    """Mostra chunks do indice em formato de tabela. Sem `busca`, lista os
    primeiros do indice; com `busca`, faz busca semantica (em ingles)."""
    print(_linha_tabela("filme", "filme_id", "ano", "personagens", "cena", "texto"))
    print("-" * (sum(LARGURAS_TABELA.values()) + 3 * (len(LARGURAS_TABELA) - 1)))

    if busca:
        for r in buscar(busca, k=n, filme=filme, chroma_dir=chroma_dir):
            print(_linha_tabela(r["filme"], r["filme_id"], r["ano"], r["personagens"], r["cena"], r["texto"]))
        return

    where = {"filme": filme} if filme else None
    r = colecao(chroma_dir).get(limit=n, where=where, include=["documents", "metadatas"])
    for doc, meta in zip(r["documents"], r["metadatas"]):
        print(_linha_tabela(meta["filme"], meta["filme_id"], meta["ano"],meta["personagens"], meta["cena"], doc))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=15)
    p.add_argument("--busca", help="busca semantica (em ingles)")
    p.add_argument("--filme", help="restringe a um titulo exato")
    args = p.parse_args()
    imprimir_chunks(n=args.n, busca=args.busca, filme=args.filme)
