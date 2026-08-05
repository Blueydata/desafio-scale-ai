# Documentação da resolução

Registro técnico de como o agente de perguntas sobre cinema foi diagnosticado e
melhorado, e do que foi medido em cada passo, incluindo as mudanças que foram
testadas e descartadas.

## Resultado

| Bloco | Perguntas | Antes | Depois |
|---|---|---|---|
| Catálogo (SQL) | 14 | 14/14 | **14/14** (100%) |
| Conteúdo de roteiro | 52 | 0/52 | **52/52** (100%) |
| Bastidores | 18 | 0/18 | **8/18** (44%) |
| **Total** | **84** | **14/84 (16,7%)** | **74/84 (88,1%)** |

A coluna "antes" é a primeira execução completa registrada neste trabalho, numa
máquina cujo índice vetorial havia sido construído com `sudo` e por isso estava
ilegível para o agente. Isso é falha de ambiente, não característica do
template, e está documentado em [01-diagnostico.md](01-diagnostico.md) para que
o número não seja lido como uma linha de base comparável. Os defaults do próprio
template eram limitados de forma independente (um `k=1` fixo, SQL truncado em uma
linha, orçamento de três requisições), e é isso que os primeiros commits atacam.

A variância entre execuções neste benchmark é de ±2 a 3 perguntas. Nenhuma
execução isolada é tratada como evidência aqui; toda mudança adotada tem por trás
ou uma medição local determinística ou uma amostragem repetida.

## Conteúdo

| Documento | Cobre |
|---|---|
| [01-diagnostico.md](01-diagnostico.md) | Como cada defeito foi encontrado, com a evidência |
| [02-recuperacao.md](02-recuperacao.md) | Cada mudança no pipeline de busca e seu efeito medido |
| [03-roteamento.md](03-roteamento.md) | Por que algumas perguntas não passam pela busca |
| [04-prompt.md](04-prompt.md) | Cada regra do prompt e a falha que a originou |
| [05-experimentos.md](05-experimentos.md) | Todas as medições, incluindo as quatro mudanças rejeitadas |
| [06-auditoria-submissao.md](06-auditoria-submissao.md) | Verificação da submissão contra as fontes |
| [07-teto.md](07-teto.md) | Por que este benchmark para perto de 92% |

## Regras do desafio respeitadas

- O LLM (`gpt-5.4-mini-2026-03-17`) não foi trocado. O prefixo de query do BGE é
  uma instrução de texto com a qual o modelo foi treinado, não outro modelo.
- O modelo de embedding (`BAAI/bge-small-en-v1.5`) não foi trocado. Os documentos
  continuam embeddados exatamente como estão no índice pré-construído.
- `responder(pergunta) -> {"resposta": str, "trace": list}` está intacto.

## Reproduzindo as medições

Tudo em [05-experimentos.md](05-experimentos.md) que não envolve o LLM é
determinístico e roda offline contra `data/`. Curvas de recall, cobertura do
índice, comparações de chunking e as varreduras de fonte não custam nada para
refazer e são a base das escolhas de parâmetro; devem ser preferidas a execuções
completas do benchmark quando se quer validar uma mudança.
