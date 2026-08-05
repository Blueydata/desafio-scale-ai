# 03 — Desviar perguntas de bastidores da busca

Cerca de um quinto do benchmark pergunta sobre fatos de produção em vez de
conteúdo da história: quanto um estúdio pagou, onde uma cena foi realmente
filmada, quem foi originalmente escalado, quanto custou um acidente de set. No
`test.json` são as perguntas 15 a 32.

## As respostas não estão em nenhuma fonte local

Isso foi verificado três vezes, cada uma por um método diferente, porque toda a
decisão de roteamento se apoia nisso.

**Varredura 1** — busca de substring normalizada de cada alias do gabarito nos
255 roteiros e nas 1000 sinopses. 16 das 18 não tinham casamento em lugar nenhum.

**Varredura 2** — os casamentos aparentes restantes foram conferidos no contexto.
Todos eram coincidência, caindo em filmes sem relação:

| pergunta | alias mais específico | onde de fato ocorre |
|---|---|---|
| larva de Shawshank | "natural causes" | Dawn of the Dead, Godfather III |
| corredor de Inception | "40 feet" | The Matrix, Frankenstein |
| taça de Django | "crystal glass" | Hotel Rwanda, Godfather III |
| primeiro ator do Predador | "van damme" | The Sixth Sense (uma piada no diálogo) |
| rua em Wilmington | "keaton avenue" | lugar nenhum |
| caixa de Se7en | "shot bag" | lugar nenhum |

Nenhum aparece no roteiro do filme sobre o qual a pergunta trata.

**Varredura 3** — auditoria independente sobre um corpus de 120M de caracteres:
os 255 roteiros, um dump completo das três tabelas SQL incluindo sinopses, os
26.253 chunks armazenados com seus metadados, e `docs/`. Buscou formas em dígito
e por extenso ("40 feet" / "forty feet"), unidades convertidas ("12 metros"),
separadores de milhar ("6333" / "6.333") e variantes em português e inglês.
Confirmou as varreduras 1 e 2.

Uma exceção genuína apareceu: a resposta da pergunta sobre o orçamento de
Reservoir Dogs é **Harvey Keitel**, que está em `filme_ator` na posição 1 desse
filme. Ou seja, para uma pergunta de bastidores cuja resposta é um ator creditado
ou o diretor, o SQL *é* fonte local. Isso vale para uma pergunta em 18.

Também verificado e descartado: o diagrama ER mostra uma quarta entidade,
`roteiro_chunk`, que não é uma tabela sem uso. O `docs/diagrama-er.md` diz
explicitamente que é a coleção do ChromaDB. Toda tabela real e toda coluna já
estão expostas ao agente pelo schema no prompt.

## Buscar piora essas perguntas

Não apenas é inútil, é ativamente nocivo. O trecho recuperado afasta o modelo do
que ele já sabia.

| pergunta | com busca | sem busca |
|---|---|---|
| Quantos White Russians o Dude bebe? | 5 (contou ocorrências no roteiro) | **9**, em 5 de 5 amostras |
| Quem interpretou o Predador originalmente? | Kevin Peter Hall (o ator final) | **Jean-Claude Van Damme**, 5 de 5 |

Medido sobre as 18 perguntas:

| configuração | resultado |
|---|---|
| busca com k=25 | 9/18 |
| busca com k=40 | 7/18 |
| sem busca nenhuma | 9/18 (média 9,4 em 5 amostras) |

Aumentar o k, que ajuda bastante as perguntas de roteiro, *atrapalha* aqui: mais
contexto irrelevante, mais interferência. Os dois regimes são opostos, e um k
único não atende os dois. É isso que faz do roteamento a estrutura certa, e não
um ajuste de parâmetro.

## O classificador

Um agente pequeno rotula cada pergunta como fato-de-produção ou
história/catálogo, e os fatos de produção vão para o caminho sem tools.

Medido nas 84 perguntas do benchmark contra a verdade de referência:

```
acurácia                                 81/84  (96,4%)
bastidores detectados corretamente       15/18
história/catálogo detectados corretamente 66/66
falsos positivos                          0     <- custariam a recuperação
falsos negativos                          3     <- inofensivos, mantêm o fluxo atual
```

**Zero falso positivo é o que torna isso seguro de adotar.** Os dois tipos de
erro não são simétricos. Deixar uma pergunta de bastidores no fluxo normal apenas
reproduz o comportamento anterior. Tirar uma pergunta de roteiro da recuperação
a destruiria. O classificador nunca cometeu o erro caro em nenhum dos dois
conjuntos, e o `_e_bastidores` devolve `False` em qualquer exceção, então uma
falha de API degrada para o caminho antigo em vez de quebrar a execução.

Efeito: o bloco foi de 7/18 para 10/18, e o custo caiu cerca de oito vezes para
essas perguntas (US$0,11 contra US$0,94 para 18 perguntas) porque elas deixaram
de disparar de quatro a oito buscas infrutíferas cada.

## Uma ressalva sobre o silêncio do fallback

O `_e_bastidores` engolir toda exceção é o default correto, mas produziu uma
conclusão errada durante o desenvolvimento. Com a cota da API esgotada, as 85
chamadas de classificação falharam e retornaram `False`, o que pareceu "o
conjunto de submissão não tem perguntas de bastidores" em vez de "o classificador
está fora do ar". A análise de composição construída em cima disso era inválida.

Se isso for estendido, torne essa falha visível numa linha de log. O
comportamento de fallback deve continuar como está.
