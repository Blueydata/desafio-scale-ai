# 06 — Auditoria da submissão

O conjunto de submissão não tem gabarito, então a acurácia sobre ele não pode ser
medida. Mas a maior parte dele pode ser *verificada*: respostas de catálogo são
deriváveis do banco, e respostas de roteiro têm que aparecer no roteiro. Só o
bloco de bastidores é genuinamente inverificável.

Das 85 perguntas, **66 foram verificadas contra uma fonte**. Cinco estavam
erradas e foram corrigidas.

## Perguntas de catálogo: 14/14 verificadas corretas

Cada resposta foi rederivada de forma independente com SQL contra o
`data/filmes.sqlite` e comparada com a submissão. As 14 bateram. As armadilhas
foram checadas explicitamente:

- **NULLs.** 169 filmes têm `bilheteria_usd = NULL`, mas nenhum filme de Nolan ou
  de Tom Cruise tem, então as somas e médias não são afetadas.
- **"Segundo mais longo".** Pula corretamente Gangs of Wasseypur (321 min) para
  responder Hamlet (242 min).
- **Parte inteira vs arredondamento.** 140,25 → 140 e 129449287,857 → 129449287,
  ambos truncados, consistente com a formulação das perguntas.
- **Empates na fronteira dos rankings.** Verificado o item logo após o corte em
  todos os rankings (notas de Nolan, gêneros, diretores, votos). Sem empates,
  então nenhuma pergunta é ambígua.
- **Estrito vs inclusivo.** "Mais de 180 minutos" dá 40 filmes no estrito e 44 no
  inclusivo; foi usada a leitura estrita.
- **Conferência de diferença.** Inception 292.576.195 − Interstellar 188.020.017 =
  104.556.178, exatamente o valor submetido.

## Perguntas de roteiro: 47 confirmadas, 5 contraditas

Cada resposta foi conferida contra o script do filme citado. Nas perguntas "em
qual dos dois", os dois scripts foram checados; em todas elas o termo aparece no
filme respondido e zero vezes no outro.

As cinco respostas contraditas, com as palavras do próprio roteiro:

| Filme | Submetido | O roteiro diz |
|---|---|---|
| The Terminator | "T-800" | *"Cyber Dynamics Model 101"*. `T-800` ocorre zero vezes |
| Reservoir Dogs | "Freddy Newendyke" | Mr. Blonde é *Vic Vega*; Freddy Newendyke é o Mr. Orange |
| The Social Network | "Kirkland Facebook" | O site que Mark cria é o *Facemash*; o Kirkland facebook é o diretório que ele baixa |
| Pelham One Two Three | "16" | *"sixteen passengers and the Conductor"*, e depois *"the seventeen hostages"* |
| Fargo | "US$ 80 mil" | Os sequestradores ficam com o carro mais *"half the ransom, forty thousand"* |

O padrão é consistente: conhecimento paramétrico atropelando o texto (todo mundo
"sabe" que é T-800) e confusão entre total e parte numa negociação. Os dois agora
são regras de prompt; ver [04-prompt.md](04-prompt.md).

As cinco foram reexecutadas pelo agente corrigido e agora batem com o roteiro. A
do Terminator exigiu uma segunda passada: a primeira correção trocou uma resposta
errada por outra ("Series 4800", que é a designação da Skynet na mesma cena, não
do ciborgue), e foi isso que produziu a regra de atribuição de entidade.

As outras 80 respostas não foram tocadas. Regerar o arquivo inteiro teria
reamostrado 67 respostas verificadas como corretas sem ganho esperado, e a
variância entre execuções (±2-3) supera qualquer benefício plausível.

## Quatro verificações que voltaram limpas

- **`interstellar` não está indexado** (`tem_roteiro=0`), e é citado no conjunto
  de submissão. A pergunta é de bilheteria e sai por SQL, então nada se perde.
- **Uma pergunta que casava `\bher\b`** era *Hannah and Her Sisters*, que está
  indexado; a resposta ("shrimp puffs") ocorre cinco vezes no script.
- **Toda tabela e toda coluna do SQL** já estão expostas ao agente. Nada no schema
  está sem uso.
- **`roteiro_chunk`** no diagrama ER é a coleção do ChromaDB, como o
  `docs/diagrama-er.md` afirma, não uma quarta tabela.

## Acurácia esperada no conjunto de submissão

| Bloco | Quantidade | Situação |
|---|---|---|
| Catálogo | 14 | verificadas corretas |
| Roteiro | 52 | 47 confirmadas, 5 corrigidas e reverificadas |
| Bastidores | 19 | inverificáveis; ~10-11 esperadas pela taxa medida |

Algo em torno de **76-77 de 85, perto de 90%**. É um cálculo, não uma medição, e
toda a incerteza está concentrada na parcela de bastidores.
