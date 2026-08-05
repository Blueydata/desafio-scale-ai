# 07 — Onde este benchmark para

## A aritmética

| Bloco | Perguntas | Alcançado | Teto | Por quê |
|---|---|---|---|---|
| Catálogo | 14 | 14 | 14 | Determinístico via SQL |
| Roteiro | 52 | 52 | 52 | recall@80 é 100%; a resposta é sempre recuperável |
| Bastidores | 18 | 8-10 | ~11 | Sem fonte local; limitado pelo conhecimento do modelo |
| **Total** | **84** | **74** | **~77 (92%)** | |

Os blocos de roteiro e de catálogo estão resolvidos. Tudo o que sobra está nas 18
perguntas de bastidores, e o limite delas não é um problema de engenharia.

## Por que o terceiro bloco é limitado

As respostas não existem em fonte local nenhuma. Isso foi verificado de três
formas independentes, incluindo uma varredura sobre um corpus de 120M de
caracteres com variantes de dígito, extenso e unidade
([03-roteamento.md](03-roteamento.md)). O único canal é a memória paramétrica do
modelo, e ela foi medida: amostrando o agente sem tools cinco vezes por pergunta
dá **pass@5 = 11/18**. Em sete das dezoito o modelo não produz a resposta correta
nem uma vez em cinco tentativas, e não há onde consultar.

Ou seja, 77/84 pressupõe um bloco de roteiro perfeito *e* um oráculo que escolha
a amostra certa entre cinco para toda pergunta de bastidores. Realisticamente a
faixa é de 74 a 77.

## Uma ressalva importante

`pass@5 = 11/18` é o teto **de um prompt amostrado cinco vezes**, não uma
propriedade do modelo. Um prompt de elicitação melhor eleva isso, e um elevou: o
enquadramento de historiador de produção moveu a média de 8,7 para 9,7 e o pior
caso de 7 para 9. Apresentar o `pass@5` como limite rígido do modelo seria
afirmar demais.

O que o número estabelece é que nenhum trabalho de *recuperação* toca esse bloco,
já que não há o que recuperar.

## O que 95% exigiria

95% são 80/84. Com os outros dois blocos perfeitos, isso pede 14/18 em
bastidores, o que supera o oráculo de cinco amostras medido em três perguntas.
Inalcançável a partir de dados locais e memória paramétrica.

Três caminhos pelos quais outra solução poderia furar o teto:

1. **Uma fonte externa.** As regras proíbem trocar o modelo e o contrato de
   saída; não proíbem adicionar uma ferramenta de busca web. Esses fatos são
   todos publicamente documentados, então isso resolveria boa parte do bloco. É o
   único caminho que plausivelmente chega a 95%. Não foi tomado: exige acesso à
   rede no momento da avaliação, e se a avaliação rodar offline as 18 perguntas
   falham todas, ficando pior que o estado atual.

2. **Elicitação melhor.** Legítimo, generaliza, e demonstravelmente vale 1-2
   perguntas. O prompt de reserva adotado é um passo nesse caminho; há mais
   disponível.

3. **Explorar o corretor.** O avaliador aceita a resposta se qualquer alias do
   gabarito aparecer como substring, então listar várias respostas candidatas por
   pergunta inflaria a nota. Isso foi deliberadamente não feito. É burlar o
   corretor em vez de responder, é frágil se a correção final for diferente, e
   não sobreviveria a um escrutínio numa comparação entre submissões.

A distinção mantida ao longo deste trabalho é entre formatar *uma* resposta para
que uma resposta correta case (adotado, ver [04-prompt.md](04-prompt.md)) e
fornecer várias respostas diferentes na esperança de que uma case (rejeitado).
