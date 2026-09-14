# Fluxograma Live - Design Do MVP

Data: 2026-07-03
Status: aprovado para planejamento de implementação

## Objetivo

Construir um app web local para criar e resolver exercícios de Python com apoio visual. O professor fornece enunciado e código gabarito. A IA gera um fluxograma Mermaid abstrato, blocos pedagógicos, rubricas de validação e dicas. O professor revisa e aprova o exercício. O aluno escolhe um exercício por assunto, escreve código Python e vê os blocos do fluxograma ficando verdes ao vivo conforme implementa as ideias corretas.

O MVP roda no computador do professor, sem login, sem turmas e sem histórico individual de alunos. O foco é validar a experiência principal: criar, aprovar, organizar e resolver exercícios com feedback visual.

## Base Técnica

O novo projeto deve usar o `Flow Explain System` como referência técnica e conceitual:

- Reaproveitar o padrão de backend Flask, API local e SQLite.
- Reaproveitar e evoluir os prompts de geração Mermaid didática.
- Reaproveitar a ideia de extrair um `step_map` dos nós Mermaid.
- Adaptar o componente Vue `MermaidChart` para aceitar blocos concluídos e pintar nós em verde.
- Aproveitar testes de API e geração como referência para a nova cobertura.

A stack do MVP será:

- Frontend: Vue + Vite.
- Backend: Flask.
- Banco local: SQLite.
- IA: OpenAI configurada por variável de ambiente.
- Fluxograma: Mermaid.
- Execução Python no navegador: Pyodide.

## Fluxo Principal

1. O professor abre a área de criação.
2. O professor informa assunto, enunciado, código gabarito e exemplos opcionais de entrada e saída.
3. O backend chama a IA para gerar uma estrutura JSON validável.
4. O app cria um rascunho com Mermaid, blocos, rubricas, dicas e exemplos sugeridos.
5. O professor revisa o rascunho e pode editar título, assunto, enunciado, Mermaid, blocos e exemplos.
6. O professor aprova o exercício.
7. O exercício aprovado aparece no catálogo, organizado por assunto.
8. O aluno escolhe assunto e exercício.
9. O aluno escreve Python em um editor.
10. O app valida o código ao vivo usando rubricas locais e pinta blocos do Mermaid em verde.
11. O aluno pode executar o código no navegador com entradas de teste.
12. O aluno pode pedir dica ou fazer verificação final com IA.

## Áreas Do App

### Área De Criação

A tela de criação recebe:

- assunto;
- título opcional;
- enunciado;
- código gabarito em Python;
- exemplos opcionais de entrada e saída.

A geração por IA deve produzir:

- título sugerido;
- assunto normalizado ou sugestão de assunto;
- Mermaid abstrato e didático;
- lista de blocos pedagógicos;
- rubricas de validação por bloco;
- dicas por bloco;
- exemplos de entrada e saída sugeridos, quando fizer sentido.

O professor sempre revisa antes de aprovar. Um exercício com Mermaid inválido, blocos sem nó correspondente ou JSON incompleto continua como rascunho.

### Banco De Questões

Os exercícios aprovados ficam salvos localmente e organizados por assunto. A navegação do aluno será simples:

1. Lista de assuntos.
2. Lista de exercícios aprovados daquele assunto.
3. Tela de prática.

O MVP não terá trilha, dificuldade obrigatória, ranking, login ou progresso persistente.

### Tela De Resolução

A tela de prática terá duas colunas:

- Esquerda: fluxograma Mermaid vivo.
- Direita: enunciado compacto, editor Python, painel de execução, exemplos de entrada e botões de ajuda/verificação.

Os nós do fluxograma começam em estado neutro. Quando o validador local encontra evidência suficiente de que o aluno implementou a ideia de um bloco, o nó correspondente fica verde. Uma barra discreta pode mostrar o progresso, por exemplo: "4 de 7 blocos concluídos".

O botão de ajuda usa IA para dar uma dica curta, baseada nos blocos pendentes e no código atual, sem entregar a resposta pronta.

O botão de verificação final usa IA para avaliar a solução inteira e retornar feedback pedagógico.

## Modelo De Dados

O banco local deve conter entidades equivalentes a:

### `subjects`

- `id`
- `name`
- `created_at`

### `exercises`

- `id`
- `subject_id`
- `status`: `draft` ou `approved`
- `title`
- `prompt`
- `reference_code`
- `mermaid`
- `generation_payload_json`
- `created_at`
- `updated_at`
- `approved_at`

### `flow_blocks`

- `id`
- `exercise_id`
- `mermaid_node_id`
- `label`
- `kind`
- `sort_order`
- `rubric_json`
- `hint`

### `test_examples`

- `id`
- `exercise_id`
- `label`
- `stdin`
- `expected_stdout`
- `is_suggested`
- `sort_order`

O JSON gerado pela IA deve ser validado antes de virar rascunho utilizável e novamente antes da aprovação. A validação deve garantir:

- Mermaid presente e começando como fluxograma válido.
- Cada bloco possui `id`, `mermaidNodeId`, `label`, `kind`, `rubric` e `hint`.
- Cada `mermaidNodeId` existe no Mermaid.
- IDs não são duplicados.
- Exemplos, quando existirem, têm entrada e saída em formato textual.

## Contrato Da IA

A IA deve responder com JSON estruturado, não texto solto. O backend deve rejeitar ou marcar como rascunho inválido quando campos obrigatórios faltarem.

Formato conceitual:

```json
{
  "title": "Somar números pares",
  "subject": "Laços",
  "prompt": "Enunciado do exercício...",
  "mermaid": "flowchart TD\nA([\"Início\"])\n...",
  "blocks": [
    {
      "id": "loop_numbers",
      "mermaidNodeId": "D",
      "label": "Percorrer os números",
      "kind": "loop",
      "rubric": {
        "acceptedEvidence": [
          { "type": "ast_node", "node": "For" },
          { "type": "ast_node", "node": "While" }
        ],
        "semanticHints": [
          "repete uma ação para cada número ou enquanto houver números"
        ]
      },
      "hint": "Pense em como repetir uma ação para cada número informado."
    }
  ],
  "examples": [
    {
      "label": "Caso simples",
      "stdin": "3\n2\n4\n5\n",
      "expected_stdout": "6\n"
    }
  ]
}
```

## Validação Ao Vivo

A validação ao vivo será pedagógica e probabilística, não uma prova formal de correção. Ela deve aceitar soluções diferentes quando a estrutura do código indica a mesma intenção.

O frontend deve analisar o código enquanto o aluno digita:

- Se houver erro de sintaxe, mantém os blocos neutros e mostra estado de erro discreto.
- Se o código for analisável, gera ou usa uma AST para identificar estruturas.
- Procura evidências como `input`, `print`, atribuições, comparações, `if`, `for`, `while`, funções, retornos, acumuladores e atualizações de variáveis.
- Compara essas evidências com as rubricas dos blocos.
- Marca o bloco em verde quando houver evidência suficiente.

AST significa "árvore de sintaxe abstrata": uma representação estrutural do código. Em vez de comparar texto exato, o sistema identifica ideias como "existe um if", "existe um laço" ou "existe uma chamada de print".

A IA não será chamada a cada tecla. Ela entra em três momentos:

- geração do exercício;
- pedido de dica;
- verificação final.

## Execução Python No Navegador

A execução do código do aluno deve usar Pyodide no browser. O backend não executa código de aluno.

Requisitos da execução:

- suportar `input()` com linhas configuradas pelo aluno ou exemplos do exercício;
- capturar `print()` e stdout;
- capturar exceções e exibir mensagens úteis;
- aplicar timeout para evitar travamento por loop infinito;
- bloquear acesso a arquivos locais, rede e bibliotecas externas não previstas;
- atender Python introdutório: variáveis, condicionais, laços, listas, funções simples, entrada e saída.

A execução complementa a validação visual. Um bloco verde significa que o aluno provavelmente implementou aquela ideia. Os testes com entrada/saída e a verificação final ajudam a confirmar comportamento.

## Erros E Estados

O MVP deve tratar os seguintes casos:

- Sem chave OpenAI: o catálogo e a resolução continuam funcionando; criação, dica e verificação final mostram aviso.
- IA retorna JSON inválido: mostrar erro e não aprovar automaticamente.
- Mermaid inválido: manter rascunho e mostrar erro de renderização.
- Bloco aponta para nó inexistente: impedir aprovação até corrigir.
- Código do aluno com sintaxe inválida: manter blocos pendentes e mostrar erro leve.
- Execução com erro: mostrar exceção no painel de saída.
- Execução com loop infinito: interromper por timeout.
- Exercício sem exemplos: permitir prática normalmente, mas recomendar exemplos ao professor.

## Testes

Testes de backend:

- criar rascunho a partir de enunciado e gabarito;
- validar JSON gerado pela IA;
- rejeitar exercício com Mermaid ou blocos inconsistentes;
- aprovar exercício;
- listar assuntos e exercícios aprovados;
- buscar exercício por ID;
- salvar exemplos opcionais;
- lidar com ausência de chave OpenAI.

Testes de frontend:

- renderizar catálogo de assuntos;
- renderizar tela de prática;
- renderizar Mermaid;
- pintar nós em verde a partir de blocos concluídos;
- pedir dica com blocos pendentes;
- executar código via Pyodide com `input()` e `print()`;
- mostrar erro de sintaxe, exceção e timeout.

Testes do validador:

- detectar entrada com `input`;
- detectar saída com `print`;
- detectar `if`;
- detectar `for`;
- detectar `while`;
- detectar acumulador;
- detectar função simples;
- manter bloco pendente quando a evidência for insuficiente.

## Fora Do Escopo Do MVP

- Login.
- Turmas.
- Perfis de aluno.
- Histórico individual persistente.
- Deploy online.
- Ranking.
- Trilhas de aprendizagem.
- Correção formal perfeita.
- Instalação de bibliotecas Python extras pelo aluno.
- Execução de código Python no servidor.

## Critério De Sucesso

O MVP estará bem-sucedido quando for possível:

1. Criar um exercício a partir de enunciado e gabarito.
2. Revisar e aprovar esse exercício.
3. Encontrá-lo em uma lista por assunto.
4. Abrir a prática.
5. Ver Mermaid à esquerda e editor Python à direita.
6. Digitar uma solução alternativa correta e ver blocos relevantes ficarem verdes.
7. Rodar o código no navegador com exemplos de entrada.
8. Pedir uma dica sem receber a solução pronta.
9. Fazer uma verificação final com feedback pedagógico.
