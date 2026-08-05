# 05 — Experimentos

Tudo o que foi medido, incluindo as quatro mudanças testadas e revertidas. As
rejeitadas ficam registradas porque são o material mais útil: marcam direções que
parecem óbvias e não funcionam.

## Método

Dois tipos de medição, deliberadamente separados.

**Offline, determinística, gratuita.** Curvas de recall, cobertura do índice,
comparação de chunking, varreduras de fonte, extração de títulos. Sem LLM.
Repetível, então uma diferença de uma pergunta é real. Foi isso que definiu todos
os parâmetros.

**Online, amostrada, paga.** Execuções do benchmark e testes A/B de prompt. A
variância entre execuções é de ±2 a 3 perguntas em 84, então uma execução isolada
não distingue uma melhora de 1 pergunta do ruído. Variantes de prompt foram por
isso amostradas três vezes cada e julgadas pela média *e* pelo pior caso, e testes
por bloco foram preferidos a execuções completas (um bloco de 18 perguntas custa
cerca de US$0,11 contra US$1,20 do benchmark inteiro).

## Execuções completas do benchmark

| # | Configuração | Total | SQL | Roteiro | Bastidores |
|---|---|---|---|---|---|
| 1 | k↑, filtro, prefixo, busca literal | 72/84 | 14/14 | 50/52 | 8/18 |
| 2 | + orçamento 120k, K_MAX 40 | 70/84 | 14/14 | 48/52 | 8/18 |
| 3 | + orçamento 200k, K_MAX 60, regras de duas partes | 72/84 | 14/14 | 49/52 | 9/18 |
| 4 | + campo `partes` no schema | **68/84** | 14/14 | 47/52 | 7/18 |
| 5 | = execução 3 (campo revertido) | 71/84 | 14/14 | 48/52 | 9/18 |
| 6 | k=40, roteamento | 72/84 | 14/14 | 49/52 | 9/18 |
| 7 | + regras de formato e proibição de recusa | 74/84 | 14/14 | 50/52 | 10/18 |
| 8 | + literal-primeiro, evidência-vence, regras de extração | **74/84** | 14/14 | **52/52** | 8/18 |

A execução 8 é o estado commitado. O total empata com a 7, mas a composição é
melhor: o bloco de roteiro fica completo pela primeira vez, e o de bastidores
amostrou baixo (esse bloco varia de 7 a 10 entre execuções e não é tocado por
nenhuma mudança da 8).

## Rejeitado: auto-consistência nas perguntas de bastidores

Hipótese: amostrar o agente sem tools várias vezes e tomar a maioria recuperaria
perguntas que o modelo sabe pela metade.

18 perguntas × 5 amostras:

```
acurácia média de uma amostra      9,4/18  (52,2%)
voto majoritário de 5              9/18    (50,0%)
pass@5 (alguma amostra correta)    11/18   (61,1%)
respostas distintas por pergunta   2,9 de 5
```

**Rejeitado.** Votar não ganhou nada. 12 das 18 são tudo-ou-nada (5/5 ou 0/5): o
modelo sabe o fato ou não sabe, e amostrar não cria conhecimento. Mesmo um
oráculo perfeito escolhendo a melhor de cinco chega só a 11/18.

## Rejeitado: "ignore o trecho recuperado, confie na memória"

Hipótese: como a recuperação interfere nas perguntas de bastidores, mandar o
modelo desconsiderar os trechos resolveria.

**Rejeitado: 6/18 contra 9/18.** O agente também ignorou a instrução de "no máximo
uma busca" e ainda fez de 3 a 9 chamadas. Instrução de prompt não é jeito
confiável de impedir um comportamento; tirar a ferramenta é. Essa falha foi o que
motivou o roteamento.

Uma linha dela foi mantida, porque mira um erro real específico: nunca deduzir
uma contagem somando ocorrências no roteiro.

## Rejeitado: um campo `partes` no schema de saída

Hipótese: forçar o modelo a enumerar cada fato pedido num campo estruturado antes
de responder consertaria as perguntas de duas partes.

**Rejeitado: 68/84, a pior execução registrada.** Os dois blocos regrediram. O
agente passou a substituir uma parte pela outra em vez de acumular (produziu o
valor do resgate mas perdeu o modelo do carro, tendo antes feito o inverso) e
começou a recusar perguntas de dois filmes com "nenhum". A decomposição
estruturada deixou a resposta mais frágil, não mais completa.

O que de fato consertou as perguntas de duas partes foi aumentar o k. Elas eram
falha de recuperação fantasiada de falha de raciocínio.

## Rejeitado: tratar a reescrita do chunking como alavanca

Medido construindo um índice separado sobre os 43 filmes do benchmark com o
chunking do template e comparando o recall:

| chunking | r@8 | r@25 | r@60 |
|---|---|---|---|
| template (2800, sem overlap) | 32/70 | 45/70 | 52/70 |
| com overlap (2400/400) | 35/70 | 46/70 | 52/70 |

Neutro no ponto de operação. Mantido por ser de graça, mas explicitamente não é a
origem de nenhum ganho, e quem avaliar contra o índice distribuído fica com o
chunking do template de qualquer forma.

## Adotado: calibração do k

Ver [02-recuperacao.md](02-recuperacao.md) para a curva completa. O bloco de
roteiro passou de uma média de ~48/52 para ~50/52, e as três perguntas de duas
partes que falhavam cronicamente passaram a acertar.

## Adotado: roteamento

7/18 → 10/18 no bloco de bastidores a cerca de um oitavo do custo, com um
classificador medido em 96,4% de acurácia e zero erros caros. Ver
[03-roteamento.md](03-roteamento.md).

## Adotado: o prompt do agente reserva

Três variantes, três amostras cada, nas 18 perguntas de bastidores:

| variante | amostras | média | união | acerta sempre (3/3) |
|---|---|---|---|---|
| A: responda direto (anterior) | 8, 11, 7 | 8,7 | 11 | 6 perguntas |
| **B: recupere o contexto de produção antes** | **10, 9, 10** | **9,7** | 12 | **8 perguntas** |
| C: B + aviso sobre uma armadilha específica | 8, 7, 12 | 9,0 | 12 | 8 perguntas |

B foi adotada. O ganho médio é de cerca de uma pergunta; a propriedade decisiva é
o piso, 9 contra os 7 da A, e o alargamento do conjunto de acertos confiáveis de
6 para 8 perguntas. Duas perguntas passaram de 2-em-3 para 3-em-3, o que é
estabilização de conhecimento existente, não conhecimento novo.

O aviso extra da C resolvia um problema inexistente: as três variantes já
acertavam a pergunta da armadilha em todas as amostras.

Para uma submissão de tiro único o piso importa mais que o topo, e é por isso que
a média sozinha teria sido o critério errado aqui.
