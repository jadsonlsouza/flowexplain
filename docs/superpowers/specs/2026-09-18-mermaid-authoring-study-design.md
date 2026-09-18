# Estudo de Autoria Visual de Fluxogramas

## Objetivo

Medir como professores constroem manualmente um fluxograma a partir de um enunciado e de um código Python de referência. O estudo registra tempo, decisões de autoria e o diagrama final, sem alterar o fluxo atual de exercícios nem a avaliação de fluxogramas do Fluxograma Live.

## Limites

O módulo será independente do avaliador atual. Ele reutiliza apenas conceitos estáveis: questões aprovadas, sessões retomáveis, códigos de acesso, seleção manual e distribuição aleatória exclusiva. Não reutiliza tabelas de lotes, respostas ou revisões do avaliador atual.

O professor nunca vê o gabarito, métricas automáticas ou revisão humana. Não haverá chamada à IA durante a criação do fluxograma ou a comparação.

## Papéis e fluxos

### Administrador do estudo

1. Cria um estudo com nome-base.
2. Seleciona questões manualmente ou solicita distribuição aleatória exclusiva.
3. Na distribuição aleatória, informa número de professores e de questões por professor. O sistema exige `professores x questões` elegíveis e atribui cada questão a no máximo um professor no estudo.
4. O sistema cria um código de acesso por professor, nomeando os lotes como `<nome-base> - Professor <n>`.
5. Acompanha sessões, progresso e tempos na área administrativa.
6. Revisa cada submissão como uma questão inteira, com nota/decisão global e comentário opcional.
7. Exporta os dados em CSV.

### Professor participante

1. Abre o link público do estudo, informa código e nome; o mesmo nome normalizado retoma a sessão correspondente.
2. Navega livremente entre as questões atribuídas, preservando o estado de cada rascunho.
3. Vê enunciado, código de referência e uma legenda das formas de fluxograma.
4. Clica em `Iniciar` para iniciar o cronômetro daquela questão.
5. Cria e edita o fluxograma visualmente: adiciona formas, move nós, escreve rótulos, cria conexões, rotula setas e remove elementos.
6. Finaliza a questão. A resposta e a duração são persistidas, e a questão passa a concluída.

## Editor visual

O editor será implementado sobre uma biblioteca de grafos compatível com Vue, não sobre o editor textual do Mermaid. Mermaid permanece o formato de saída e o renderizador oficial do resultado.

O modelo de resposta é um grafo:

```json
{
  "nodes": [
    {"id": "n1", "kind": "terminal", "label": "Início", "x": 320, "y": 40},
    {"id": "n2", "kind": "input_output", "label": "Ler valor", "x": 320, "y": 140}
  ],
  "edges": [
    {"id": "e1", "source": "n1", "target": "n2", "label": ""}
  ]
}
```

Tipos disponíveis:

- `terminal`: início e fim;
- `input_output`: leitura, entrada, impressão, exibição e saída;
- `process`: cálculos, atribuições, inicializações e transformações;
- `decision`: condições e desvios.

Cada nó possui texto editável diretamente no bloco. O editor permite mover, excluir e conectar nós; as conexões podem receber texto como `Sim` e `Não`. O professor pode finalizar um diagrama incompleto ou estruturalmente incorreto: as inconsistências são dados do estudo, não bloqueios.

No salvamento, o backend converte o grafo para Mermaid, sempre com as formas obrigatórias por tipo. O Mermaid é guardado junto ao grafo fonte para visualização, exportação e reprodutibilidade.

## Cronometragem e persistência

O cronômetro não começa ao abrir a questão. O endpoint de início grava um timestamp do servidor quando o professor clica em `Iniciar`. O endpoint de finalização grava o timestamp de término e calcula a duração no servidor.

Rascunhos do grafo são salvos automaticamente com debounce, mas só se tornam submissões finalizadas quando o professor escolhe `Finalizar fluxograma`. A sessão mantém uma resposta por questão e pode ser retomada por código/nome.

## Comparação automática privada

Após a finalização, o backend calcula métricas sem IA contra o fluxograma de referência da questão:

- cobertura de passos: nós do gabarito pareados por tipo e similaridade de rótulo;
- fidelidade geométrica: proporção de nós com a forma correta;
- fidelidade estrutural: conexões do gabarito presentes entre passos pareados;
- cobertura de decisões e de rótulos de ramificação;
- percentual composto, armazenado como apoio à revisão humana.

Os rótulos são normalizados antes da comparação (caixa, acentos, espaços e pontuação). O resultado automático não é enviado para a interface do professor.

## Área administrativa

### Criar estudos

Uma tela separada da avaliação atual oferece criação manual e aleatória, exibe os códigos gerados e permite exportar ou excluir apenas os dados do estudo.

### Acompanhar respostas

Lista estudos, professores, quantidade de questões concluídas, status de cada questão e duração. O administrador consegue abrir uma submissão mesmo antes de revisar todas as demais.

### Revisar submissões

Mostra enunciado e código de referência ao lado do fluxograma montado. Abaixo ou em painel adjacente, apresenta o Mermaid gerado e as métricas privadas. O administrador registra uma decisão global (`correto` ou `incorreto`) e comentário opcional por questão. Essa revisão é distinta da avaliação por blocos do Fluxograma Live.

### Exportação

O CSV contém identificadores de estudo, lote e professor; questão; início; fim; duração; grafo serializado; Mermaid; métricas automáticas; decisão e comentário administrativo.

## Modelo de dados

Novas tabelas, com chaves estrangeiras e remoção em cascata dentro do módulo:

- `authoring_studies`: configuração e nome do estudo;
- `authoring_study_batches`: código de acesso e professor ordinal;
- `authoring_study_exercises`: snapshot ordenado de cada questão atribuída;
- `authoring_study_sessions`: identidade normalizada e retomada da sessão;
- `authoring_study_submissions`: estado do rascunho/finalização, timestamps, duração, grafo e Mermaid;
- `authoring_study_comparisons`: métricas privadas calculadas;
- `authoring_study_reviews`: decisão e comentário do administrador.

Uma operação de criação aleatória usa transação única. Falta de questões elegíveis ou qualquer erro faz rollback de todo o estudo, evitando códigos parcialmente criados.

## Rotas e componentes

O backend expõe um grupo isolado em `/api/authoring-studies`. O frontend possui:

- administração: `AuthoringStudyCampaignView`, `AuthoringStudyResultsView`, `AuthoringStudyReviewView`;
- acesso público: `AuthoringStudyAccessView`, `AuthoringStudyWorkspaceView`;
- editor reutilizável: `VisualFlowEditor` e conversor `visualFlowToMermaid`.

O link público usa uma rota/hash próprios, sem navegação administrativa e sem acesso à avaliação existente.

## Erros e validações

- códigos inválidos e sessões inexistentes retornam `404`;
- nome, contagens e seleção inválidos retornam `400` com mensagem legível;
- apenas questões aprovadas com referência Mermaid e explicações completas são elegíveis;
- o editor permite salvar rascunhos incompletos; a finalização requer ao menos um nó;
- falhas de salvamento preservam o grafo local e exibem opção de tentar novamente.

## Testes

- armazenamento SQLite e PostgreSQL: criação, distribuição exclusiva, rollback, retomada, duração, submissão e exclusão;
- API: autorização por código, início/finalização, comparação privada, exportação e revisão;
- frontend: editor de nós/conexões/texto, cronômetro iniciado por ação, rascunho retomado, navegação e não exposição de métricas;
- conversor: cada tipo visual gera a sintaxe Mermaid e forma correta;
- comparação: cobertura, formas, conexões e normalização de rótulos.
