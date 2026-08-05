# 04 — Prompt

Cada regra em `INSTRUCOES` remete a uma falha observada. Nenhuma foi adicionada
por especulação, e as que mediram pior foram removidas (ver
[05-experimentos.md](05-experimentos.md)).

## Estratégia de busca

**Sempre passe o filtro de filme; prefira o título fornecido.** O filtro vale
cerca de 16 pontos de recall e o ChromaDB casa metadado exatamente, então uma
grafia quase certa devolve nada em silêncio. A pergunta chega com os títulos já
resolvidos anexados, então o modelo copia em vez de reconstruir.

**Descreva a cena em inglês, não a pergunta.** Os roteiros estão em inglês e o
modelo de embedding é só de inglês. `"Quint's fishing boat name"` recupera melhor
que uma tradução da pergunta.

**Dispare a busca literal em termos concretos e raros já na primeira rodada.**
Derivado da pergunta do amendoim/plexo solar, em que o trecho decisivo fica no
rank 84-90 de 111 na busca densa: nenhum k viável o alcança, só uma busca literal.
Rodar as duas em paralelo custa uma chamada a mais.

**"Em qual dos dois roteiros" — evidência positiva vence.** A instrução anterior
mandava escolher o filme mais provável quando a busca fosse inconclusiva, e o
agente usou essa licença para escolher o filme onde não tinha achado *nada*, em
vez daquele onde tinha achado parte da cena. A regra agora é explícita: nunca
escolha o filme onde nada foi achado se algo foi achado no outro; se os dois
estiverem vazios, conte ocorrências literais dos termos-chave e fique com o maior.

**Nunca responda "nenhum" ou "ambos".** Uma recusa pontua igual a uma resposta
errada, então a escolha forçada é valor esperado de graça. Isso transformou um
"Nenhum dos dois" observado numa escolha real (ainda que errada), e depois numa
correta, quando a regra de evidência entrou.

## Extração

Cada uma destas codifica um erro específico observado.

**Em negociação, a resposta é o valor acordado, não a oferta inicial.** A cena de
Gladiator contém 8.000 / 6.000 / 1.000 / 9.000 / 500 / 7.000. O agente tinha a
fala de fechamento no contexto (rank 2 de 20) e ainda assim respondeu 6.000, a
primeira contraoferta. A resolução no roteiro é *"I'll take the lions, the
panther, the Numidian and this one for 7,000"*.

**Confira o qualificador: total ou parte.** O acerto em Fargo é de "eighty
thousand bucks" de resgate, dos quais os sequestradores ficam com "half the
ransom, forty thousand". Os dois números estão no mesmo chunk; qual é o correto
depende inteiramente de como a pergunta foi formulada.

**Confira quem está falando.** Em Gran Torino, a nora de Walt diz que ele
trabalhou numa fábrica da Ford por *vinte e oito* anos e Walt diz *trinta*. A
busca literal devolve a fala dela primeiro. A pergunta pede o que Walt diz.

**Confira a que entidade a designação se refere.** Em The Terminator, a mesma
cena de interrogatório nomeia tanto o ciborgue (*"Cyber Dynamics Model 101"*)
quanto o sistema de defesa (*"a modified Series 4800"*). Uma correção inicial
trocou uma resposta errada pela outra antes de essa regra existir.

**Some todos os componentes de um total.** Os sequestradores de Pelham têm
*"sixteen passengers and the Conductor"*, o que dá dezessete reféns, e o roteiro
depois diz isso com todas as letras. Parar no primeiro número dá dezesseis.

**O roteiro vale mais que a memória do modelo.** Todo mundo "sabe" que o
Exterminador é um T-800; a string não ocorre no script. O nome verdadeiro do Mr.
Blonde é Vic Vega, não Freddy Newendyke, que é o Mr. Orange. Os dois estavam
errados na submissão até a auditoria. Quando a pergunta diz "no roteiro de X", o
texto é a autoridade.

**Cite no rationale a fala que sustenta a resposta e quem a diz.** Força o modelo
a localizar a evidência em vez de casar padrão.

## Formato da resposta

O avaliador normaliza (tira acento, caixa e pontuação, junta separador de milhar)
e depois verifica se algum alias do gabarito é substring da resposta. Estas
regras aumentam a chance de uma resposta *correta* casar. Elas não listam
respostas alternativas, o que seria burlar o corretor em vez de responder.

**Dígitos, com a forma por extenso como reforço.** Vários gabaritos aceitam só a
forma em dígito, então "oito" sozinho falha onde "8 (oito)" passa. Números curtos
precisam ficar isolados: o corretor rejeita `72` dentro de `1972`.

**Dinheiro como "3,2 milhões (3.2 million)", nunca expandido, nunca arredondado.**
Os aliases do gabarito são escritos como se fala; `3.200.000` normaliza para
`3200000` e não casa com nada. Uma pergunta foi perdida por responder "cerca de
US$ 3 milhões" contra um gabarito de 3,2 milhões.

**Medidas com as duas unidades.** Um gabarito aceita `40 pés`, `40 feet` e
`12 metros` — a mesma grandeza em três formas — mas não tem alias só de dígito,
então "40" sozinho falha.

**Nome de pessoa completo.** "Harvey Keitel" contém "Keitel", então o nome
completo casa tanto o alias completo quanto o de sobrenome; o contrário não vale.

**Termo tirado do roteiro citado em inglês, com a tradução ao lado.** Traduzir de
memória escorrega para uma palavra vizinha: a demonstração da besta em Braveheart
mira um *melon*, e o agente respondeu "melancia", perdendo uma pergunta cujo fato
tinha recuperado corretamente.

Essa última categoria é sobretudo seguro. Uma auditoria das 74 respostas corretas
de uma execução mostrou que **33 casaram por um único alias**, ou seja, uma
formulação ligeiramente diferente e igualmente correta teria falhado. No conjunto
de submissão, onde não há gabarito para conferir, essa fragilidade é o risco real.

## Política para bastidores

O prompt do template dizia *"Nao invente fatos: use sempre consultar_sql ou
buscar_roteiros"*. Como essas respostas não existem em fonte local nenhuma, essa
linha garantia 0 de 18. A política agora é: tente no máximo duas buscas, depois
responda pelo próprio conhecimento, direto e sem ressalvas; nunca deduza uma
contagem somando ocorrências no roteiro; e sempre dê um valor concreto quando um
valor for pedido, já que resposta qualitativa ("cerca de metade") pontua igual a
não responder.
