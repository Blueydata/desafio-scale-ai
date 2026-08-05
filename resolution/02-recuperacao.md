# 02 — Recuperação

Todos os números aqui vêm de um harness offline determinístico: para cada
pergunta de roteiro cuja resposta do gabarito aparece literalmente no script do
filme, verifica-se se algum dos k trechos recuperados a contém. Sem LLM no meio,
então as medições são repetíveis e gratuitas.

Dois denominadores aparecem abaixo. **70** é toda pergunta que cita um filme,
incluindo as de bastidores, cuja resposta não está em fonte nenhuma. **54** é o
subconjunto cuja resposta está de fato no roteiro, que é o único denominador
honesto para uma métrica de recuperação.

## A curva do k

Recall sobre as 54 perguntas respondíveis, com filtro de filme e prefixo de
query aplicados:

| k | recall | chars devolvidos por busca |
|---|---|---|
| 25 | 85,2% | ~60k |
| 35 | 88,9% | ~84k |
| **40** | **94,4%** | ~96k |
| 50 | 94,4% | ~120k |
| 60 | 96,3% | ~144k |
| 80 | 100% | ~192k |

O k efetivo do template era 1. O joelho da curva está em 40, que virou o default;
80 é o teto para escalar.

Um piso de 20 é imposto dentro da tool. Os traces mostram o modelo passando com
frequência um `k=5` ou `k=10` explícito apesar do default, e os fatos que decidem
essas perguntas ficam nos ranks 8-15. Abaixo de 20 o recall cai sem que o modelo
consiga perceber: quando a resposta não está no contexto não há do que raciocinar,
e a falha aparece como resposta confiante e errada, não como fonte ausente.

Esse único parâmetro é o que consertou as perguntas de duas partes. "O modelo do
carro E o valor" nunca foi falha de raciocínio; com k=25 o segundo fato
simplesmente não era recuperado.

## O filtro por filme

Restringir a busca ao filme da pergunta é a maior alavanca isolada medida, sobre
as 70 perguntas com k=8:

| configuração | recall@8 |
|---|---|
| sem filtro | 22/70 (31,4%) |
| com filtro | 33/70 (47,1%) |
| com filtro + prefixo de query | 35/70 (50,0%) |

O problema é que o ChromaDB casa metadado por igualdade exata. Um título com uma
letra fora (`Seven` no lugar de `Se7en`, `Matrix` no lugar de `The Matrix`)
devolve lista vazia em vez de erro, e o agente conclui que o fato não está no
roteiro. Pedir ao modelo a grafia exata é, portanto, um modo de falha silencioso.

O `resolver_filme` mapeia um título aproximado para o título exato do índice:
normaliza acentos e caixa, depois casamento exato, depois prefixo nos dois
sentidos, depois continência, desempatando pelo tamanho mais próximo.

```
'se7en'                -> 'Se7en'
'matrix'               -> 'The Matrix'
'Inception (A Origem)' -> 'Inception'
'Shawshank'            -> 'The Shawshank Redemption'
'xyz'                  -> None
```

O `detectar_filmes` extrai os títulos citados na pergunta por casamento de
palavra inteira contra o catálogo, do mais longo para o mais curto, pulando
títulos já cobertos por outro maior. Títulos cuja forma normalizada tem três
caracteres ou menos são ignorados porque dão falso positivo em palavras comuns
do português.

Medido sobre toda pergunta dos dois conjuntos que cita um filme: **100% de
precisão e 100% de cobertura** (77 títulos, 0 falsos positivos, 0 perdas). Os
títulos resolvidos são anexados à pergunta antes da execução, então o modelo
recebe a string exata em vez de ter que reproduzi-la.

O `buscar` também refaz a consulta sem filtro quando a filtrada não devolve nada,
de modo que um título fora do índice degrada para uma busca ampla em vez de lista
vazia.

## O prefixo de query do BGE

O `bge-*-en-v1.5` é assimétrico: treinado com um prefixo de instrução apenas do
lado da query, com as passagens embeddadas cruas. O template embeddava as queries
pela mesma função usada para documentos, então toda busca rodava um pouco fora da
distribuição de treino.

```python
PREFIXO_QUERY = "Represent this sentence for searching relevant passages: "
```

As queries agora passam por `_embed_query` e vão como `query_embeddings=`, de
modo que a função de embedding da própria coleção continua cuidando dos
documentos sem alteração. Isso importa para compatibilidade: o índice
pré-construído tem os documentos embeddados *sem* prefixo, e assim deve
continuar.

Efeito no rank do trecho que responde a pergunta:

| consulta | sem prefixo | com prefixo |
|---|---|---|
| Voight-Kampff test replicant | 8 | **2** |
| fishing boat they hunt the shark with | 2 | **1** |
| hotel where the Torrance family stays | 2 | 2 |
| computerized defense system, war on humanity | 2 | 3 |

O recall@8 agregado vai de 33/70 para 35/70. Pouco na média, decisivo nos casos
de nome próprio raro.

## Busca literal

A busca densa com bge-small é fraca exatamente onde este benchmark vive: nomes de
barcos, hotéis, modelos de carro, preços, terminologia inventada. A identidade
emprestada em Gattaca não aparece no top-30 *mesmo com a busca já restrita a
Gattaca*.

O `buscar_termo` roda um regex sem distinção de caixa contra o índice full-text
do ChromaDB, opcionalmente restrito a um filme. Espaços viram `\s+` para que uma
expressão ainda case quando o roteiro a quebra em duas linhas; se a frase inteira
falhar, a palavra mais longa é tentada sozinha.

`$regex` foi escolhido em vez de `$contains` porque o `$contains` diferencia
maiúsculas:

```
$contains "Voight-Kampff"  -> 5 chunks
$contains "voight-kampff"  -> 0 chunks
$regex "(?i)voight.?kampff" -> 5 chunks
```

Um modelo que passe a query em minúsculas receberia silenciosamente nada.

Essa também é a única forma confiável de responder "em qual dos dois roteiros
aparece X". Na pergunta sobre o personagem que engasga com amendoins, o trecho
decisivo em `jurassic-park.txt` fica no rank 84-90 de 111 na busca densa, além
até de k=80. O diferencial literal resolve na hora: `peanut` devolve 2 ocorrências
em Jurassic Park e 0 em The Silence of the Lambs.

## Chunking

O template cortava os roteiros em janelas fixas de 2800 caracteres sem overlap,
então um fato na fronteira ficava partido entre dois chunks. As janelas agora têm
2400 caracteres com 400 de overlap, cortando na quebra de linha mais próxima nos
últimos 200 caracteres.

Efeito medido, recall sobre as 70 perguntas:

| k | chunking do template | chunking com overlap |
|---|---|---|
| 8 | 32/70 | 35/70 |
| 25 | 45/70 | 46/70 |
| 60 | 52/70 | 52/70 |

O ganho some no ponto de operação. Foi mantido porque é de graça e ajuda com k
baixo, mas não sustenta nada, e só passa a valer depois que o
`scripts/build_index.py` for reexecutado. **O índice distribuído com o dataset
foi construído com o chunking do template**, então quem avaliar contra o `data/`
baixado fica com a coluna do meio, e a acurácia medida do agente não depende de
qual dos dois está em uso.

Uma hipótese verificada e descartada: truncamento de chunk. O bge-small corta em
512 tokens, e 2400 caracteres de roteiro poderiam em tese exceder isso. Medido
sobre os 104 chunks de Blade Runner: de 233 a 493 tokens, mediana 371. Nada é
truncado.

## Integridade do índice

Verificada uma vez, offline, para que falhas posteriores pudessem ser atribuídas
corretamente:

- 26.253 chunks, 237 filmes distintos, 384 dimensões.
- O `filmes.sqlite` reporta 237 filmes com `tem_roteiro=1`; o índice contém
  exatamente esses 237.
- Os 43 filmes citados no benchmark estão todos presentes.
- Existem 255 arquivos de roteiro em disco contra 237 indexados. Os 18 de fora
  são filmes com `tem_roteiro=0`. Só um deles (`interstellar`) é citado no
  conjunto de submissão, numa pergunta de bilheteria respondida por SQL, então a
  lacuna não custa nada.
- 654 registros ficam permanentemente na `embeddings_queue`. O ChromaDB os
  reproduz no HNSW em memória durante o load, e `col.count()` devolve os 26.253
  completos, então as consultas enxergam tudo. É custo de inicialização, não
  perda de dado.
