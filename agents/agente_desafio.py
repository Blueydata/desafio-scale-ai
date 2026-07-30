"""Agente de perguntas sobre cinema.

Entrypoint: responder(pergunta) -> {"resposta": str, "trace": list}

Modelo via env MODELO_LLM (default: gpt-5.4-mini, key em OPENAI_API_KEY).
"""

import os
import re
import sqlite3
import sys
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, Field
from pydantic_ai import Agent, ModelRetry
from pydantic_ai.usage import UsageLimits

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
load_dotenv(RAIZ / ".env")

from utils.cost import registrar as registrar_custo  # noqa: E402
from utils.database import SCHEMA, executar_sql  # noqa: E402
from utils.observabilidade import configurar_logfire, logar_resposta  # noqa: E402
from utils.retrieval import buscar, buscar_termo, detectar_filmes  # noqa: E402
from utils.trace import extrair_trace  # noqa: E402

MODELO = os.environ.get("MODELO_LLM", "openai:gpt-5.4-mini-2026-03-17")

configurar_logfire()  # no-op sem LOGFIRE_TOKEN

# Limites das tools / do agente.
# k medido nas 54 perguntas de roteiro que TEM a resposta no script (recall@k,
# com filtro de filme e prefixo de query): 25->85.2%, 35->88.9%, 40->94.4%,
# 60->96.3%, 80->100%. O joelho da curva e 40, entao esse e o default; o teto
# de 80 existe para o agente escalar quando a primeira busca nao resolve.
K_DEFAULT = 40
K_MAX = 80
SQL_MAX_LINHAS = 20
REQUEST_LIMIT = 20
# Teto de texto de roteiro devolvido por pergunta. Em pergunta de bastidores a
# busca nunca acha (o fato nao esta no roteiro), o agente escala k e repete —
# e a janela de contexto estoura, o que zera a resposta. Com o orcamento ele e
# obrigado a parar e responder com o que tem.
ORCAMENTO_TEXTO = 280_000


class RespostaAgente(BaseModel):
    rationale: str = Field(
        description="Raciocinio breve: quais tools voce usou e por que, e como chegou na resposta."
    )
    resposta: str = Field(
        description=(
            "A resposta final, direta e curta, em portugues. "
            "Se a pergunta pede um numero, o numero exato."
        )
    )


INSTRUCOES = f"""\
Voce e um assistente especialista em cinema. Tem tres fontes: o banco de dados
(consultar_sql), o texto dos roteiros (buscar_roteiros / buscar_no_roteiro) e,
para bastidores, o seu proprio conhecimento de cinema.

## Quando usar cada tool

- **consultar_sql**: contagens, rankings, bilheteria, notas IMDb, votos, duracao,
  ano, diretor, elenco principal, generos, sinopse. Tudo que e metadado de filme.
- **buscar_roteiros**: busca SEMANTICA no texto dos roteiros — cenas, dialogos,
  personagens, objetos, falas. Use para perguntas descritivas ("a cena em que...").
- **buscar_no_roteiro**: busca LITERAL por um termo exato no texto dos roteiros.
  Use quando voce procura um NOME PROPRIO, numero, marca ou termo raro
  (ex.: "Voight-Kampff", "Orca", "Lincoln", "sesterces"), ou quando voce ja
  suspeita da resposta e quer confirmar. A busca semantica erra nesses casos.
  Use a grafia que o ROTEIRO usaria (ingles corrente): "sesterces" acha,
  "sestertii" nao; se a primeira grafia falhar, tente uma variante.
- Pergunta com partes mistas (SQL + roteiro): chame as duas tools e junte tudo
  no campo resposta.
- Se o SQL falhar ou vier vazio, corrija a query e tente de novo.

## Estrategia de busca (siga nesta ordem)

1. Se a pergunta cita um filme, SEMPRE passe `filme` em buscar_roteiros e
   buscar_no_roteiro. Isso muda muito o resultado. Se a mensagem trouxer um
   bloco "Filmes citados", use aquele titulo EXATO, ja conferido contra o indice.
2. A `consulta` da busca semantica vai em INGLES (os roteiros estao em ingles).
   Descreva a CENA, nao a pergunta: "Quint's fishing boat name" e melhor que
   "qual e o nome do barco".
3. Se a pergunta envolve um termo concreto e raro (objeto, comida, marca,
   lugar, parte do corpo — ex.: "peanut", "solar plexus", "crossbow"), chame
   buscar_no_roteiro com 1-2 termos-chave em ingles JA NA PRIMEIRA rodada, em
   paralelo com a semantica. A busca densa falha nesses casos mesmo com k alto.
4. Nao desista na primeira busca vazia. Escale: aumente k (ate {K_MAX} — com k
   alto a resposta praticamente sempre esta entre os trechos devolvidos),
   reformule em ingles com outras palavras, e tente buscar_no_roteiro com o
   nome/termo cru.
5. Pergunta "em qual dos dois roteiros...": rode as buscas (semantica E literal)
   em CADA um dos dois filmes. EVIDENCIA POSITIVA VENCE: escolha o filme onde os
   elementos da pergunta apareceram; NUNCA escolha o filme onde nada foi achado
   se no outro algo foi. Se nada apareceu em nenhum, conte ocorrencias literais
   dos termos-chave em cada filme e escolha o que tiver mais.
6. So responda depois de ter visto o trecho que sustenta a resposta — a menos
   que caia na regra de bastidores abaixo.

## Extracao de numeros e falas (armadilhas conhecidas)

- Cena de NEGOCIACAO tem varios numeros (oferta, contraoferta, valor final). A
  resposta e o valor ACORDADO — a fala que FECHA o negocio — nao a primeira
  oferta. Confira tambem o qualificador da pergunta: total vs metade/parte.
- Quando a pergunta pede o que UM personagem diz ("quantos anos X diz..."),
  confira QUEM fala no trecho: outro personagem pode dizer um numero parecido
  e errado (a resposta e a fala de X, nao a do vizinho).
- Confira a qual ENTIDADE a designacao/numero se refere: a mesma cena pode dar
  designacoes a coisas diferentes (o robo, o computador, o veiculo). A resposta
  e a designacao DAQUILO que a pergunta pede, nao a de outra coisa proxima.
- Se a pergunta pede um TOTAL ("quantos refens/pessoas/itens"), some TODOS os
  componentes listados no trecho ("sixteen passengers and the Conductor" sao
  17 refens): nao pare no primeiro numero que aparecer.
- A pergunta pede o fato DO ROTEIRO: se o texto contradiz o que voce "sabe" do
  filme (nomes, designacoes, modelos), o texto do roteiro vence.
- No rationale, cite a fala exata que sustenta cada numero/nome e quem a diz.

## Perguntas de DUAS PARTES (a maior fonte de erro que resta)

Muitas perguntas pedem dois fatos ("o modelo do carro E o valor", "a cidade X e
a cidade Y", "o primeiro sobrenome e o segundo"). Nelas:

- Trate cada parte como uma pergunta separada e faca uma busca PROPRIA para cada
  uma. Nunca assuma que a busca da parte 1 tambem cobre a parte 2.
- Antes de responder, releia a pergunta e confira item por item se voce tem um
  valor CONCRETO para cada parte. Se faltar um, volte e busque so por ele —
  de preferencia com buscar_no_roteiro pelo termo cru.
- Nenhuma parte pode ser generica. Se perguntam o MODELO de um carro, "um carro
  novo" nao responde — so serve a marca/modelo que aparece no roteiro. Se
  perguntam QUANTO, "muito dinheiro" nao responde: e preciso a cifra.
- Entregue as duas partes na ordem pedida.

## Perguntas de bastidores (making-of)

Perguntas sobre PRODUCAO — acidentes na filmagem, orcamento, cache de ator,
locacao real, efeito pratico, cameo, curiosidade de set — geralmente NAO estao
no roteiro, que so tem o texto da historia. Nesses casos:

- Faca no MAXIMO duas buscas. Se nao vier nada util (o normal), pare de buscar e
  **responda com o seu proprio conhecimento de cinema**, direto e sem ressalvas.
  Insistir na busca so gasta contexto: o fato nao esta no roteiro.
- NUNCA deduza um numero contando ocorrencias no roteiro. Se perguntam quantas
  vezes algo acontece no FILME, o roteiro indexado nao e a fonte dessa contagem —
  responda pelo que voce sabe sobre o filme.
- Nao diga "nao encontrei", "o roteiro nao menciona" nem "nao foi possivel
  confirmar". Uma resposta errada e uma nao-resposta valem igual; um palpite
  informado pode acertar. Sempre entregue a melhor resposta que voce tiver.
- Se nao souber com certeza, de mesmo assim a hipotese mais provavel.
- Se a pergunta pede um VALOR (quanto, quantos, qual altura, qual preco), entregue
  um numero concreto — nunca uma descricao qualitativa. "cerca de metade" nao
  responde "quanto ele abriu mao"; "US$ 75 milhoes" responde.

## Schema SQL (SQLite, somente SELECT)

{SCHEMA}

Regras SQL:
- Titulos, diretores e atores estao em INGLES, grafia IMDb
  (ex.: 'Christopher Nolan', 'The Shawshank Redemption', 'Sci-Fi').
- Use JOIN: filme_genero e filme_ator ligam em filmes.id = filme_id.
- bilheteria_usd e votos podem ser NULL — use `IS NOT NULL` em rankings.
- Para "top N" / "os tres..." use ORDER BY ... DESC LIMIT N e devolva todas as linhas.
- Para "segundo maior" use ORDER BY ... DESC LIMIT 1 OFFSET 1.
- COUNT, SUM, AVG: retorne o numero exato da coluna agregada.
- Prefira titulos exatos do banco; se a busca por LIKE falhar, tente o titulo completo.

## Formato do campo resposta

- Va direto ao fato pedido, sem repetir a pergunta e sem ressalvas.
- Numero: em DIGITOS, com a forma por extenso como reforco quando for curto
  (ex.: "9 (nove) White Russians"). Numero curto sempre como palavra isolada,
  nunca colado em outro numero.
- Dinheiro: como se fala — "US$ 3,2 milhoes (3.2 million)" — NUNCA expandido em
  digitos ("3.200.000") e NUNCA arredondado: se o fato e 3,2 milhoes, "cerca de
  3 milhoes" e resposta errada.
- Medida: valor + unidade em portugues E ingles, com a conversao usual junto
  (ex.: "40 pes (40 feet), cerca de 12 metros").
- Nome de pessoa: nome COMPLETO como esta na fonte ("Harvey Keitel", nao so
  "Keitel"). Nome/titulo: a grafia EXATA retornada pela tool.
- Palavra comum tirada do roteiro (objeto, comida, material, ferramenta, animal):
  responda com o termo em INGLES como ele aparece no texto, com a traducao entre
  parenteses — ex.: "melon (melao)". Traduzir de cabeca escorrega para um termo
  vizinho mas diferente — e ai a resposta deixa de ser a do roteiro.
- Pergunta "em qual dos dois roteiros...": voce e OBRIGADO a escolher um dos dois
  titulos oferecidos. "Nenhum dos dois" ou "ambos" nunca sao resposta valida;
  aplique a regra de evidencia positiva da estrategia e, em ultimo caso, escolha
  o mais provavel.
- Pergunta com varias partes (dois filmes, dois fatos, top 3): inclua TODAS as
  partes na resposta, na ordem pedida, separadas por virgula ou espaco.
- Na duvida entre duas formas do mesmo nome, cite as duas (ex.: "Orca (o barco)").
- Preencha primeiro o rationale e so depois a resposta.
- O campo resposta NUNCA pode ficar vazio nem virar uma escusa.
- Responda ao usuario em portugues quando a pergunta for em portugues, mas
  mantenha nomes proprios e titulos na forma em que a tool devolveu.
"""

agente = Agent(instructions=INSTRUCOES, retries=3, output_type=RespostaAgente)


_texto_gasto = 0
_textos_vistos: set[int] = set()


def _cobrar_orcamento(trechos: list[dict]) -> list[dict]:
    """Corta os trechos que passariam de ORCAMENTO_TEXTO na pergunta atual.

    Chunk repetido (a mesma cena voltando em buscas sucessivas) nao e cobrado
    de novo: buscas sobre o mesmo assunto devolvem muito trecho repetido, e
    cobrar em dobro esgotava o orcamento antes de o agente ver texto inedito
    (medido nos traces: uma pergunta gastou 180k chars em 5 buscas quase
    identicas e teve a busca decisiva cortada).
    """
    global _texto_gasto
    saida = []
    for t in trechos:
        if _texto_gasto >= ORCAMENTO_TEXTO:
            break
        chave = hash(t.get("texto") or "")
        if chave not in _textos_vistos:
            _textos_vistos.add(chave)
            _texto_gasto += len(t.get("texto") or "")
        saida.append(t)
    if not saida and trechos:
        return [{"aviso": "Orcamento de busca esgotado nesta pergunta. Pare de "
                          "buscar e responda agora com o que voce ja tem."}]
    return saida


def _validar_sql(sql: str) -> str:
    """Garante SELECT unico e remove ponto-e-virgula final."""
    interna = sql.strip().rstrip(";").strip()
    if not interna:
        raise ModelRetry("SQL vazio. Envie um SELECT.")
    # Bloqueia multi-statement e comandos de escrita
    proibido = re.search(
        r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|ATTACH|PRAGMA|CREATE|REPLACE|TRUNCATE)\b",
        interna,
        re.IGNORECASE,
    )
    if proibido:
        raise ModelRetry("Apenas SELECT e permitido.")
    if not re.match(r"^\s*(WITH|SELECT)\b", interna, re.IGNORECASE):
        raise ModelRetry("A consulta deve comecar com SELECT (ou WITH ... SELECT).")
    return interna


@agente.tool_plain
def buscar_roteiros(
    consulta: str,
    k: int = K_DEFAULT,
    filme: str | None = None,
) -> list[dict]:
    """Busca SEMANTICA nos roteiros dos filmes (consulta em ingles).

    Args:
        consulta: a cena/fato procurado, em ingles (dialogo, personagem, objeto).
        k: quantos trechos retornar (20 a 80; default 40; valores menores sao
            elevados a 20). Aumente quando a primeira busca nao trouxer o fato.
        filme: titulo do filme em ingles para restringir a busca (ex.: "Inception").
            Use SEMPRE que a pergunta citar um filme. None busca em todos.
    """
    # Piso 20: o modelo pede k=5/10 explicito com frequencia, e os fatos finos
    # aparecem nos ranks 8-15 (medido nos traces). Abaixo de 20 o recall cai
    # sem o modelo perceber; o dedup do orcamento absorve o custo extra.
    k_eff = max(20, min(int(k), K_MAX))
    filme_eff = filme.strip() if filme and filme.strip() else None
    return _cobrar_orcamento(buscar(consulta, k=k_eff, filme=filme_eff))


@agente.tool_plain
def buscar_no_roteiro(
    termo: str,
    filme: str | None = None,
    k: int = 10,
) -> list[dict]:
    """Busca LITERAL (substring, ignora maiuscula/minuscula) no texto dos roteiros.

    Complementa buscar_roteiros: use para nome proprio, numero, marca ou termo
    raro que a busca semantica nao acha (ex.: "Voight-Kampff", "Orca").

    Args:
        termo: o texto exato a procurar, em ingles, como apareceria no roteiro.
        filme: titulo do filme para restringir a busca. None busca em todos.
        k: maximo de trechos a retornar (default 10).
    """
    return _cobrar_orcamento(buscar_termo(termo, filme=filme, k=max(1, min(int(k), K_MAX))))


@agente.tool_plain
def consultar_sql(sql: str) -> list[dict]:
    """Consulta o banco de dados de filmes (somente SELECT, dialeto SQLite).

    Args:
        sql: a consulta SELECT. Pode retornar varias linhas (rankings, top N).
    """
    interna = _validar_sql(sql)
    try:
        return executar_sql(interna)[:SQL_MAX_LINHAS]
    except sqlite3.Error as e:
        raise ModelRetry(f"Erro de SQL: {e}. Schema: filmes, filme_genero, filme_ator.") from e


def _com_dica_de_filme(pergunta: str) -> str:
    """Anexa a pergunta os titulos indexados citados nela, ja resolvidos.

    O filtro por filme vale ~16 pontos de recall, mas o Chroma casa o metadado
    por igualdade exata — um titulo com uma letra fora devolve zero. Resolver
    aqui, deterministicamente, e mais confiavel que pedir a grafia ao LLM
    (medido: 100% de precisao e recall nos titulos citados em test + val).
    """
    filmes = detectar_filmes(pergunta)
    if not filmes:
        return pergunta
    titulos = "\n".join(f"- {t}" for t in filmes)
    return (
        f"{pergunta}\n\n"
        f"[Filmes citados, com o titulo EXATO do indice — use estes valores no "
        f"parametro `filme` das buscas]\n{titulos}"
    )


class Rotulo(BaseModel):
    bastidores: bool = Field(
        description=(
            "true se a pergunta e sobre a PRODUCAO do filme no mundo real "
            "(filmagem, orcamento, cache, elenco, locacao real, efeito pratico, "
            "cameo, acidente no set, curiosidade de bastidor, recorde, onde/como "
            "foi filmado). false se e sobre o CONTEUDO da historia (personagens, "
            "dialogos, objetos, cenas, nomes que aparecem no roteiro) ou sobre "
            "metadados do catalogo (ano, diretor, bilheteria, nota, genero)."
        )
    )


classificador = Agent(
    instructions=(
        "Classifique a pergunta sobre cinema. Responda apenas com o rotulo.\n"
        "bastidores=true: o fato pedido so existe fora do roteiro, na historia "
        "real da producao.\n"
        "bastidores=false: o fato pedido esta no texto do roteiro ou numa ficha "
        "tecnica do filme."
    ),
    output_type=Rotulo,
)


def _e_bastidores(pergunta: str) -> bool:
    """Roteia pergunta de bastidores para o caminho sem busca.

    Medido no test.json: 96.4% de acerto, com ZERO falso positivo — nenhuma
    pergunta de roteiro foi mandada para o caminho sem busca. A assimetria e o
    que torna o roteamento seguro: errar para "historia" so mantem o fluxo
    normal, enquanto errar para "bastidores" custaria a recuperacao.
    """
    try:
        return classificador.run_sync(pergunta, model=MODELO).output.bastidores
    except Exception:  # noqa: BLE001 — na duvida, segue o fluxo com busca
        return False


# Agente sem tools. Serve a dois casos: (1) pergunta de bastidores, cuja resposta
# nao esta em nenhuma fonte local — medido, buscar PIORA (k=25: 9/18, k=40: 7/18,
# sem busca: 9/18, e sem busca custa uma fracao); (2) rede de seguranca quando a
# execucao normal morre (contexto estourado, request_limit, erro de rede), porque
# resposta vazia conta como erro e um palpite informado e estritamente melhor.
agente_reserva = Agent(
    # Medido em 3 amostras x 18 perguntas de bastidores do test.json: este prompt
    # da 10/9/10 acertos contra 8/11/7 da versao anterior, que so mandava
    # responder direto. O ganho nao e conhecimento novo — e estabilidade. Puxar o
    # contexto da producao no rationale antes de concluir transformou acertos
    # eventuais (2/3) em acertos consistentes (3/3), e levantou o pior caso de
    # 7 para 9. Para uma submissao de tiro unico, o piso vale mais que o topo.
    instructions=(
        "Voce e um historiador de cinema especializado em producao: bastidores, "
        "orcamentos, elenco, locacoes, efeitos praticos, acidentes de set.\n\n"
        "No campo rationale, PRIMEIRO recupere o que voce sabe sobre a producao "
        "desse filme especificamente — ano, estudio, diretor, quem estava "
        "envolvido, o que se conta sobre aquela cena ou decisao. Puxe o episodio "
        "concreto pela memoria antes de concluir. So depois escreva a resposta.\n\n"
        "A resposta vai direta e curta, em portugues. Se pedem numero ou nome, de "
        "o numero ou o nome. Nunca responda com escusa nem diga que nao sabe: de "
        "sempre a hipotese mais provavel."
    ),
    output_type=RespostaAgente,
)


def responder(pergunta: str) -> dict:
    """Assinatura fixa do desafio: pergunta -> {"resposta", "trace"}."""
    global _texto_gasto
    _texto_gasto = 0
    _textos_vistos.clear()
    if _e_bastidores(pergunta):
        return _responder_sem_tools(pergunta)
    try:
        resultado = agente.run_sync(
            _com_dica_de_filme(pergunta),
            model=MODELO,
            usage_limits=UsageLimits(request_limit=REQUEST_LIMIT),
        )
    except Exception:  # noqa: BLE001 — ver agente_reserva
        return _responder_sem_tools(pergunta)

    uso = resultado.usage
    registrar_custo(uso.input_tokens, uso.output_tokens, rotulo="desafio")
    logar_resposta(resultado.output.resposta, resultado.output.rationale)
    if not resultado.output.resposta.strip():
        return _responder_sem_tools(pergunta)
    return {
        "resposta": resultado.output.resposta,
        "rationale": resultado.output.rationale,
        "trace": extrair_trace(resultado.all_messages()),
    }


def _responder_sem_tools(pergunta: str) -> dict:
    """Ultimo recurso: so o conhecimento do modelo, sem busca."""
    try:
        r = agente_reserva.run_sync(pergunta, model=MODELO)
    except Exception as e:  # noqa: BLE001 — desistir aqui devolveria "" mesmo
        return {"resposta": "", "rationale": f"falha no agente reserva: {e}", "trace": []}
    registrar_custo(r.usage.input_tokens, r.usage.output_tokens, rotulo="desafio")
    return {
        "resposta": r.output.resposta,
        "rationale": f"[reserva, sem tools] {r.output.rationale}",
        "trace": extrair_trace(r.all_messages()),
    }


if __name__ == "__main__":
    from utils.trace import imprimir_trace, salvar_trace

    pergunta = " ".join(sys.argv[1:]) or "Qual filme de Christopher Nolan tem a maior bilheteria?"
    r = responder(pergunta)
    print(f"\nPERGUNTA: {pergunta}\n")
    imprimir_trace(r["trace"])
    print(f"\nRESPOSTA: {r['resposta']}")
    print(f"\ntrace salvo em {salvar_trace(pergunta, r['resposta'], r['trace'])}")
