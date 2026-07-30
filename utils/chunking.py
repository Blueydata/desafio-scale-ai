"""Quebra um roteiro em blocos com overlap, para nao perder fatos na borda."""

from utils.personagens import extrair_personagens

# ~700 tokens; overlap de ~20% reduz cortes no meio de falas importantes.
TAMANHO_CHUNK = 2400
OVERLAP = 400


def chunk_roteiro(filme: str, ano: int, roteiro: str) -> list[dict]:
    """Corta o roteiro em janelas de TAMANHO_CHUNK com OVERLAP de caracteres.

    Preferencia: avancar o passo por tamanho fixo; se houver quebra de linha
    perto do fim do chunk, corta ali para nao partir no meio da palavra.
    """
    if OVERLAP >= TAMANHO_CHUNK:
        raise ValueError("OVERLAP deve ser menor que TAMANHO_CHUNK")

    passo = TAMANHO_CHUNK - OVERLAP
    chunks: list[dict] = []
    n = len(roteiro)
    i = 0
    n_cena = 0
    while i < n:
        fim = min(i + TAMANHO_CHUNK, n)
        # Tenta terminar em quebra de linha nos ultimos 200 chars do chunk
        if fim < n:
            janela = roteiro[i:fim]
            pos = janela.rfind("\n", max(0, len(janela) - 200))
            if pos > TAMANHO_CHUNK // 2:
                fim = i + pos + 1
        parte = roteiro[i:fim]
        if parte.strip():
            n_cena += 1
            chunks.append(
                {
                    "texto": parte,
                    "filme": filme,
                    "ano": ano,
                    "n_cena": n_cena,
                    "parte": 1,
                    "personagens": extrair_personagens(parte),
                }
            )
        if fim >= n:
            break
        i = max(fim - OVERLAP, i + 1)
    return chunks
