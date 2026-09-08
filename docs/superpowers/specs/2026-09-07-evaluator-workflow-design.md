# Avaliacao de Fluxogramas - Design

## Objetivo

Criar uma area independente para avaliadores revisarem fluxogramas e explicacoes geradas a partir de questoes Python, com importacao CSV, acesso por codigo, salvamento automatico e exportacao consolidada.

## Escopo

- A criacao de exercicio gera e persiste explicacoes canonicas para cada bloco do fluxograma.
- Cada explicacao contem resumo, trecho Python literal, linhas de origem e passos em ordem de execucao.
- O terminal `Fim` possui explicacao terminal com a resposta final completa extraida literalmente do gabarito.
- A area administrativa importa CSV com as colunas obrigatorias `enunciado` e `codigo`, processando falhas por linha sem interromper o lote.
- O administrador seleciona questoes e cria um lote de avaliacao com codigo curto de acesso.
- O avaliador informa codigo e nome; essa combinacao cria ou retoma sua sessao.
- A revisao mostra Mermaid, codigo gabarito, opiniao geral e uma avaliacao por bloco: correto/incorreto e observacao.
- A navegacao por blocos usa `Anterior` e `Proximo`; o ultimo bloco avanca para a proxima questao e ao final encerra a sessao.
- Cada alteracao e salva automaticamente no backend.
- O administrador exporta um CSV unico do lote, reunindo todos os avaliadores.

## Fora de Escopo

- Login, senha, permissao institucional ou contas persistentes.
- Alterar a experiencia atual do aluno em `PracticeView`.
- Edicao de um fluxograma depois que ele ja foi incluido em um lote de avaliacao.
- Processamento em fila externa; a importacao processa linhas sequencialmente com resultado por linha.

## Contrato de Explicacao

Cada `flow_block` passa a expor `explanation`:

```json
{
  "summary": "Este passo le o valor informado para a venda.",
  "pythonSnippet": "valor = int(input(\"Valor da venda:\"))",
  "sourceLines": [2],
  "steps": [
    "Solicita o valor ao usuario.",
    "Converte a entrada para numero inteiro.",
    "Guarda o valor para a proxima decisao."
  ]
}
```

O exercicio passa a expor `terminalExplanation` para `Fim`:

```json
{
  "summary": "O programa encerra depois de apresentar o resultado final.",
  "finalAnswer": "print('Total arrecadado:', total)",
  "sourceLines": [6],
  "steps": [
    "Exibe o resultado acumulado.",
    "Encerra sem novas leituras ou decisoes."
  ]
}
```

`pythonSnippet` e `finalAnswer` devem ser trechos literais e continuos do `referenceCode`. O backend verifica linhas e conteudo antes de salvar.

## Persistencia

- `flow_blocks.explanation_json` armazena a explicacao canonica do bloco.
- `exercises.terminal_explanation_json` armazena a explicacao do terminal Fim.
- `evaluator_batches` representa um lote, seu codigo e seu status.
- `evaluator_batch_exercises` preserva a ordem e a versao da questao avaliada no lote.
- `evaluator_sessions` identifica um avaliador por lote e nome normalizado.
- `evaluator_reviews` armazena opiniao geral, progresso e conclusao de uma questao por sessao.
- `evaluator_block_reviews` armazena decisao, observacao e horario de cada bloco.

Os snapshots de questao e blocos sao gravados no lote para proteger o historico de revisoes contra mudancas futuras.

## Fluxos

### Geracao

1. A IA gera Mermaid, blocos, rubricas e explicacoes estruturadas em uma unica resposta JSON.
2. O backend normaliza Mermaid e rubricas, valida os trechos de explicacao contra o gabarito e persiste o exercicio.
3. Exercicios legados podem receber explicacoes por uma rota administrativa explicita, sem modificar rubricas.

### Importacao CSV

1. O administrador envia um CSV UTF-8 com `enunciado` e `codigo`.
2. O backend le cada linha, chama a geracao existente e persiste um rascunho por linha valida.
3. A resposta retorna totais e resultado individual de cada linha.

### Avaliacao

1. O administrador cria um lote com exercicios selecionados e recebe um codigo.
2. O avaliador informa codigo e nome para abrir ou retomar a sessao.
3. O frontend carrega a primeira questao incompleta, seu snapshot e as respostas existentes.
4. Cada escolha ou texto faz `PUT` idempotente, com indicador de salvamento.
5. Ao concluir todos os blocos, a questao e marcada concluida e a proxima e aberta.
6. Ao concluir o lote, o administrador pode exportar os resultados em CSV.

## Interface

- `CsvImportView`: importacao, pre-visualizacao e relatorio por linha.
- `EvaluatorCampaignView`: selecao de questoes, criacao e listagem de lotes, exportacao.
- `EvaluatorAccessView`: codigo e nome do avaliador.
- `EvaluatorReviewView`: codigo e Mermaid a esquerda; opiniao geral e explicacao avaliada abaixo do fluxograma; navegacao consistente por blocos e questoes.
- `BlockExplanationNavigator`: painel reutilizavel de explicacao e botoes Anterior/Proximo.

## Qualidade

- Backend: pytest para validacao de explicacoes, storage, CSV, sessoes, autosave e exportacao.
- Frontend: Vitest para cliente HTTP, navegaçao e estado de avaliacao.
- O modo atual de pratica deve continuar coberto pela suite existente.
