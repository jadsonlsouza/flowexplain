# Plano de Implementação: Estudo de Autoria Visual de Fluxogramas

> **Objetivo:** criar um módulo independente para medir como professores constroem visualmente um fluxograma a partir de um enunciado e de um código Python de referência. O diagrama é criado por blocos, conexões e textos; Mermaid é produzido automaticamente como artefato de saída. Nenhuma chamada à IA ocorre nesse fluxo.

> **Limite de escopo:** não alterar as rotas, tabelas, telas, códigos de acesso, rubricas nem a avaliação por blocos já existentes do Fluxograma Live.

## Decisões de implementação

- O editor visual usará `@vue-flow/core`. A biblioteca controla posicionamento e conexões; o domínio da aplicação continua sendo um JSON simples de nós e arestas.
- O backend é a fonte de verdade para grafo normalizado, Mermaid gerado, timestamps, duração e métricas privadas.
- O professor poderá salvar rascunhos incompletos e finalizar qualquer diagrama que tenha ao menos um bloco.
- Um estudo contém vários lotes de professor. A criação manual inicialmente cria um lote com as questões selecionadas; a criação aleatória gera N lotes exclusivos, nomeados `<nome> - Professor <n>`.
- O retorno público nunca inclui `reference_mermaid`, métricas automáticas, Mermaid de referência ou revisão administrativa.

## Estrutura-alvo

### Backend

```text
backend/flow_live/
  authoring_flow.py                 # normalização, Mermaid e comparação privada
  storage.py                        # implementação SQLite do módulo
  postgres_storage.py               # implementação Postgres/Supabase do módulo
  store_factory.py                  # contrato ampliado
  app.py                            # endpoints /api/authoring-studies
backend/tests/
  test_authoring_flow.py
  test_authoring_study_storage.py
  test_authoring_study_api.py
```

### Frontend

```text
frontend/src/
  api/client.js
  lib/visualFlow.js
  components/VisualFlowEditor.vue
  components/VisualFlowNode.vue
  views/AuthoringStudyCampaignView.vue
  views/AuthoringStudyResultsView.vue
  views/AuthoringStudyReviewView.vue
  views/AuthoringStudyAccessView.vue
  views/AuthoringStudyWorkspaceView.vue
  tests/visual-flow.test.js
  tests/authoring-study-*.test.js
```

## Etapa 1: domínio puro do fluxograma visual

**Arquivos:**
- Criar `backend/flow_live/authoring_flow.py`
- Criar `backend/tests/test_authoring_flow.py`
- Criar `frontend/src/lib/visualFlow.js`
- Criar `frontend/src/tests/visual-flow.test.js`

1. Escrever primeiro testes para o contrato do grafo:
   - nó `terminal` gera `N(["texto"])`;
   - nó `input_output` gera `N[/"texto"/]`;
   - nó `process` gera `N["texto"]`;
   - nó `decision` gera `N{"texto"}`;
   - setas geram uma conexão por linha e rótulos de decisão usam `-- "Sim" -->`;
   - caracteres de rótulo são escapados sem permitir quebrar a sintaxe Mermaid;
   - nós sem id/tipo/posição válidos e arestas que apontam para nós ausentes são rejeitados pela normalização do servidor.
2. Implementar `normalize_authoring_graph(graph)` no backend. Ele devolve exatamente:

   ```python
   {
       "nodes": [{"id": "n1", "kind": "process", "label": "...", "x": 10, "y": 20}],
       "edges": [{"id": "e1", "source": "n1", "target": "n2", "label": "Sim"}],
   }
   ```

   Preservar ordem, limitar comprimentos razoáveis e eliminar propriedades não reconhecidas.
3. Implementar `authoring_graph_to_mermaid(graph)` no backend. Sempre iniciar com `flowchart TD`; produzir declarações antes de conexões; usar a forma geométrica determinada pelo `kind`; não inferir formas pelo texto.
4. Implementar o espelho local `graphToMermaid(graph)` em `frontend/src/lib/visualFlow.js`, exclusivamente para pré-visualização rápida. O Mermaid persistido pelo servidor substitui a prévia após um salvamento bem-sucedido.
5. Implementar `parse_reference_mermaid(mermaid)` apenas para os Mermaid já armazenados pelo sistema: extrair nós declarados, tipos de forma, rótulos e conexões. Não tentar suportar todo o dialeto Mermaid.
6. Implementar `compare_authoring_graph(student_graph, reference_mermaid)` com métricas determinísticas e testáveis:
   - normalizar texto com minúsculas, sem acentos, pontuação e espaços redundantes;
   - parear cada nó do aluno no máximo uma vez a um nó de referência, priorizando tipo igual e similaridade de rótulo;
   - calcular cobertura de passos, fidelidade de forma, conexões entre pares, decisões e rótulos de ramificação;
   - calcular `score` composto documentado no JSON de métricas;
   - devolver pares e itens ausentes para consulta administrativa, nunca para a rota pública.

**Verificação:** `pytest backend/tests/test_authoring_flow.py` e `npm run test -- visual-flow.test.js`.

## Etapa 2: persistência isolada para SQLite e Postgres

**Arquivos:**
- Modificar `backend/flow_live/storage.py`
- Modificar `backend/flow_live/postgres_storage.py`
- Modificar `backend/flow_live/store_factory.py`
- Criar `backend/tests/test_authoring_study_storage.py`
- Atualizar `backend/tests/test_postgres_storage.py`

1. Escrever testes de armazenamento antes das tabelas/métodos para:
   - criar estudo manual com um lote e snapshots ordenados de questões aprovadas;
   - criar distribuição aleatória exclusiva em uma transação e rejeitar falta de questões sem criar registros parciais;
   - abrir a mesma sessão pelo mesmo código e nome normalizado;
   - iniciar uma questão uma única vez e usar timestamp do servidor;
   - salvar rascunho repetidamente sem reiniciar o cronômetro;
   - finalizar com um nó, guardar Mermaid e métricas privadas;
   - excluir estudo e remover somente seus lotes, sessões, submissões, comparações e revisões;
   - exportar dados de todos os estudos e de um estudo específico.
2. Criar as tabelas e índices equivalentes no schema SQLite e no schema Postgres:
   - `authoring_studies(id, name, created_at)`;
   - `authoring_study_batches(id, study_id, name, access_code, professor_ordinal, created_at)`;
   - `authoring_study_exercises(id, batch_id, exercise_id, position, title, prompt, reference_code, reference_mermaid)`;
   - `authoring_study_sessions(id, batch_id, professor_name, professor_name_normalized, created_at, updated_at)`;
   - `authoring_study_submissions(id, session_id, study_exercise_id, graph_json, mermaid, status, started_at, completed_at, duration_seconds, updated_at)`;
   - `authoring_study_comparisons(id, submission_id, metrics_json, created_at)`;
   - `authoring_study_reviews(id, submission_id, decision, comment, reviewed_at)`.
3. Definir índices para `access_code`, `(batch_id, professor_name_normalized)`, `(session_id, study_exercise_id)` e chaves únicas que impeçam sessões/submissões duplicadas.
4. Adicionar ao protocolo `ExerciseStoreProtocol` métodos explícitos, sem reaproveitar nomes de avaliação existente:

   ```python
   list_authoring_study_exercises()
   create_authoring_study(name, exercise_ids)
   create_random_authoring_study(name, professor_count, questions_per_professor)
   list_authoring_studies()
   delete_authoring_study(study_id)
   open_authoring_study_session(access_code, professor_name)
   get_authoring_study_session_progress(session_id)
   start_authoring_submission(session_id, study_exercise_id)
   save_authoring_submission_draft(session_id, study_exercise_id, graph)
   complete_authoring_submission(session_id, study_exercise_id, graph)
   list_authoring_study_results(study_id)
   get_authoring_submission_for_review(submission_id)
   save_authoring_submission_review(submission_id, decision, comment)
   export_authoring_study(study_id=None)
   ```

5. Ao criar o snapshot de `authoring_study_exercises`, selecionar apenas questões aprovadas com `reference_code` e `mermaid` presentes. O snapshot evita que mudanças posteriores no catálogo alterem um estudo em andamento.
6. Em `complete_authoring_submission`, normalizar o grafo, gerar Mermaid e chamar a comparação local uma única vez. Não chamar a OpenAI nem caminhos de reparo.
7. Garantir conversores de JSON e placeholders próprios para SQLite/Postgres, em vez de reutilizar SQL incompatível entre os dois armazenamentos.

**Verificação:** testes SQLite e Postgres existentes com os novos cenários, além de `pytest backend/tests/test_authoring_study_storage.py`.

## Etapa 3: API HTTP separada e segura

**Arquivos:**
- Modificar `backend/flow_live/app.py`
- Criar `backend/tests/test_authoring_study_api.py`

1. Escrever testes HTTP para status, formato e isolamento de dados. Testar que as rotas públicas não retornam campo de referência nem métricas.
2. Adicionar rotas administrativas:

   ```text
   GET    /api/authoring-studies/exercises
   GET    /api/authoring-studies
   POST   /api/authoring-studies
   POST   /api/authoring-studies/random
   DELETE /api/authoring-studies/<study_id>
   GET    /api/authoring-studies/<study_id>/results
   GET    /api/authoring-studies/submissions/<submission_id>
   PUT    /api/authoring-studies/submissions/<submission_id>/review
   GET    /api/authoring-studies/export
   GET    /api/authoring-studies/<study_id>/export
   ```

3. Adicionar rotas públicas isoladas:

   ```text
   POST /api/authoring-studies/access
   GET  /api/authoring-studies/sessions/<session_id>
   POST /api/authoring-studies/sessions/<session_id>/questions/<study_exercise_id>/start
   PUT  /api/authoring-studies/sessions/<session_id>/questions/<study_exercise_id>/draft
   POST /api/authoring-studies/sessions/<session_id>/questions/<study_exercise_id>/complete
   ```

4. Validar IDs e JSON no limite HTTP. Retornar `400` para payload inválido, `404` para código/sessão/questão inexistentes e `409` quando se tentar alterar uma submissão já finalizada.
5. Montar o CSV no backend com colunas estáveis: estudo, lote, código, professor, questão, status, timestamps, duração, `graph_json`, Mermaid, métricas, decisão e comentário.
6. Manter todas as rotas atuais de `/api/evaluator` sem mudança de comportamento.

**Verificação:** `pytest backend/tests/test_authoring_study_api.py backend/tests/test_api.py`.

## Etapa 4: cliente de API e navegação administrativa

**Arquivos:**
- Modificar `frontend/src/api/client.js`
- Modificar `frontend/src/App.vue`
- Criar `frontend/src/views/AuthoringStudyCampaignView.vue`
- Criar `frontend/src/views/AuthoringStudyResultsView.vue`
- Criar `frontend/src/views/AuthoringStudyReviewView.vue`
- Criar `frontend/src/tests/authoring-study-campaign-view.test.js`
- Criar `frontend/src/tests/authoring-study-review-view.test.js`

1. Escrever testes do cliente para serialização de payloads, download CSV e tratamento de mensagens da API.
2. Adicionar métodos `ApiClient` para cada endpoint novo com nomenclatura `authoringStudy...`, mantendo os métodos de avaliador inalterados.
3. Criar a tela administrativa de estudos com duas abas:
   - **Criar estudo**: criação manual de um lote e criação aleatória exclusiva; seleção por lista paginada de questões; nome; totais e códigos exibidos após sucesso.
   - **Acompanhar**: lista de estudos, lotes, progresso e duração; exportar e excluir com confirmação explícita.
4. Criar tela de revisão administrativa de submissão: enunciado e código de referência, diagrama do professor, Mermaid salvo, métricas privadas, escolha exclusiva `Correto`/`Incorreto` e comentário opcional. A ação deve ser salva de imediato.
5. Adicionar uma entrada administrativa “Estudos de autoria” na barra superior sem modificar o fluxo de “Avaliações” atual.

**Verificação:** testes de componentes e `npm run build`.

## Etapa 5: editor visual de blocos e conversões Mermaid

**Arquivos:**
- Atualizar `frontend/package.json` e lockfile com `@vue-flow/core`
- Criar `frontend/src/components/VisualFlowEditor.vue`
- Criar `frontend/src/components/VisualFlowNode.vue`
- Criar `frontend/src/tests/visual-flow-editor.test.js`

1. Adicionar primeiro um teste mínimo para o contrato da interface: paleta contém quatro formas, inserir bloco produz nó do tipo correto, editar texto atualiza o grafo, conectar dois nós gera aresta, rotular conexão atualiza a aresta e remover elimina a seleção.
2. Instalar `@vue-flow/core` e confirmar a API oficial antes de implementar o componente.
3. Construir uma paleta com quatro itens arrastáveis e com rótulos claros:
   - Início/Fim (terminal);
   - Entrada/Saída (paralelogramo);
   - Processamento (retângulo);
   - Decisão (losango).
4. Implementar drop no canvas e converter posição do mouse para a posição do grafo. Cada nó nasce com id único, label editável e handles de entrada/saída.
5. Usar um componente de nó próprio para renderizar semanticamente as quatro geometrias e permitir edição de texto diretamente no bloco com input controlado. Não depender de texto para escolher forma.
6. Permitir conexão por handles e seleção de aresta. Quando uma aresta é selecionada, exibir campo curto para `Sim`, `Não` ou outro rótulo. Permitir exclusão por botão/teclado.
7. Expor `v-model:graph`, eventos de alteração e estado readonly para reutilização na revisão administrativa.
8. Abaixo do canvas, mostrar prévia Mermaid renderizada pelo componente já usado no projeto; a prévia não é um editor textual.
9. Garantir dimensões estáveis do canvas, suporte a telas menores e acessibilidade básica para a paleta e controles.

**Verificação:** teste de componente, testes do conversor e inspeção em navegador de um diagrama contendo cada forma e conexões rotuladas.

## Etapa 6: acesso público, cronômetro e retomada

**Arquivos:**
- Criar `frontend/src/views/AuthoringStudyAccessView.vue`
- Criar `frontend/src/views/AuthoringStudyWorkspaceView.vue`
- Modificar `frontend/src/App.vue`
- Criar `frontend/src/tests/authoring-study-access-view.test.js`
- Criar `frontend/src/tests/authoring-study-workspace.test.js`

1. Definir hash público exclusivo `#/estudo`. Quando ativo, ocultar toda navegação administrativa e o conteúdo de exercícios/avaliação existente.
2. Criar acesso público com código e nome. Ao reusar nome normalizado com mesmo código, chamar a rota de acesso e carregar exatamente a sessão já existente.
3. Criar workspace com:
   - navegação por bolhas numeradas e estado de rascunho/concluída;
   - enunciado e código de referência em painel de contexto;
   - legenda das quatro formas;
   - botão `Iniciar`, antes do editor, que chama o servidor e inicia cronômetro a partir de `started_at` devolvido;
   - `VisualFlowEditor` apenas após início;
   - `Finalizar fluxograma` disponível com pelo menos um nó.
4. Salvar alterações do grafo com debounce curto (por exemplo 700 ms), uma requisição por vez e recuperação local em memória se a persistência falhar. Não reiniciar `started_at` em carregamento, navegação ou repetição de clique.
5. Ao finalizar, enviar o grafo atual, receber o Mermaid persistido, alterar status da questão e impedir edição posterior. Não renderizar score, comparação, Mermaid de referência ou parecer em nenhuma resposta/estado público.
6. Escrever testes para início explícito do cronômetro, retomada de rascunho, navegação livre, conclusão com grafo imperfeito e ausência de campos privados no DOM e no estado exposto pela API.

**Verificação:** testes Vue, build de produção e teste manual com dois códigos, confirmando que uma questão atribuída a um professor não aparece no outro.

## Etapa 7: regressão, migração e publicação

**Arquivos:**
- Atualizar testes existentes somente quando a extensão de contrato for inevitável.
- Atualizar documentação operacional, se necessário, com as variáveis já existentes e sem incluir segredos.

1. Rodar a suíte backend completa em SQLite. Rodar os testes Postgres configurados para o ambiente de integração quando disponíveis.
2. Rodar a suíte frontend completa e `npm run build`.
3. Verificar migração idempotente iniciando uma base SQLite nova e uma base já existente; confirmar que as tabelas anteriores não são alteradas.
4. Conferir com `rg` que nenhuma rota pública de autoria inclui `reference_mermaid`, `metrics_json`, `score` ou `decision` na resposta.
5. Executar teste manual ponta a ponta:
   - criar estudo aleatório com dois professores;
   - entrar com ambos os códigos e criar diagramas com todas as formas;
   - interromper e retomar uma sessão;
   - finalizar; revisar como administrador; exportar CSV;
   - excluir o estudo e confirmar que outro estudo/evaluador continua intacto.
6. Só após essas verificações, criar commit, enviar ao GitHub e aguardar o deploy do Cloud Run. Publicar o frontend no Vercel e confirmar os caminhos administrativo e `#/estudo` em produção.

## Ordem de execução recomendada

1. Etapas 1 e 2, porque definem o contrato persistido e as métricas.
2. Etapa 3, para estabilizar a API antes de qualquer tela.
3. Etapa 4, para permitir criar e observar estudos.
4. Etapa 5, seguida da Etapa 6, para entregar o fluxo público completo.
5. Etapa 7, com regressão antes de publicar.

