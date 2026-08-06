# Fluxogramas do aluno e comparação com o gabarito

Data: 2026-08-06
Status: aprovado para planejamento de implementação

## Objetivo

Adicionar à tela de resolução duas formas de transformar o código Python atual do aluno em fluxograma: uma geração estrutural e local baseada em AST e uma geração abstrata e pedagógica feita por IA. Os fluxos do aluno devem ser comparados com o fluxograma abstrato do gabarito sem revelar o código de referência.

## Experiência da tela de prática

O fluxograma abstrato do gabarito permanece sempre visível na coluna esquerda. Ele conserva o comportamento existente: seus blocos ficam verdes ao vivo conforme o validador encontra evidências no código do aluno.

Na coluna direita, abaixo do editor Python, haverá dois comandos:

- `Gerar fluxo AST`, que cria um fluxograma local da versão atual do código;
- `Gerar fluxo abstrato`, que solicita à IA um fluxograma pedagógico semelhante ao estilo do gabarito.

Os resultados aparecem em um painel recolhível chamado `Análise do código do aluno`. Fechar o painel não apaga resultados nem provoca novas gerações. O painel contém as abas:

- `Meu AST`;
- `Abstrato`;
- `Comparação`.

Trocar de aba nunca executa AST nem chama a IA. Antes da primeira geração, a aba correspondente mostra seu estado vazio e o comando de gerar. Depois da primeira geração, ela mostra o diagrama preservado e o botão `Gerar novamente`.

Quando o aluno altera o código depois de gerar um fluxo, o resultado anterior continua visível com o selo `Desatualizado`. Uma nova geração só ocorre quando o aluno pressiona o botão novamente.

## Geração local por AST

O worker Pyodide continua responsável por analisar o Python sem executar o código. Uma nova ação explícita gera um modelo de fluxo estrutural a partir de `ast.parse`.

O gerador deve contemplar inicialmente:

- sequência de atribuições e expressões relevantes;
- chamadas de entrada e saída;
- condicionais `if`, `elif` e `else`;
- laços `for` e `while`, incluindo retorno visual ao ponto de repetição;
- chamadas e definições de funções introdutórias;
- `return`;
- operações de acumulação e inserção em listas.

Cada nó inclui a linha ou as linhas de origem para manter rastreabilidade. Entrada e saída usam paralelogramo, decisões usam losango, processos usam retângulo e início/fim usam terminador. Os textos do fluxo AST podem ser mais concretos que os do gabarito, pois representam a estrutura realmente escrita pelo aluno.

O worker retorna um modelo estruturado; a conversão para Mermaid ocorre em uma função isolada e testável no frontend. O Mermaid resultante segue as mesmas regras de segurança e forma já usadas pelo componente `MermaidChart`.

## Geração abstrata por IA

O frontend chama um novo endpoint somente quando o aluno pressiona `Gerar fluxo abstrato` ou `Gerar novamente`. O backend obtém o exercício pelo identificador e envia à IA:

- enunciado;
- Mermaid abstrato do gabarito;
- blocos pedagógicos do gabarito;
- código atual do aluno.

O código Python de referência não faz parte dessa solicitação. O resultado não é salvo no SQLite; ele permanece apenas no estado da tela de resolução.

A IA responde exclusivamente com JSON válido. O backend normaliza e valida o resultado antes de devolvê-lo ao frontend. A resposta deve usar abstração pedagógica, evitar código explícito nos rótulos e respeitar as regras Mermaid do gerador de exercícios, incluindo paralelogramos para entrada e saída.

## Contrato unificado

Os geradores local e remoto entregam um modelo compatível:

```json
{
  "mermaid": "flowchart TD\n...",
  "nodes": [
    {
      "id": "S1",
      "label": "Ler nota",
      "kind": "input",
      "lines": [1],
      "evidence": [{ "type": "call", "name": "input" }]
    }
  ],
  "edges": [
    { "from": "S1", "to": "S2", "label": "" }
  ],
  "comparison": {
    "matches": [
      {
        "studentNodeId": "S1",
        "referenceNodeId": "B",
        "reason": "Ambos representam a leitura da nota"
      }
    ],
    "missingReferenceNodeIds": [],
    "extraStudentNodeIds": [],
    "pathDifferences": [],
    "summary": ""
  }
}
```

Para a geração AST, `comparison` é calculado localmente usando evidências, tipos de nós, ordem e conexões. Para a geração abstrata, a IA propõe as correspondências, e o backend confirma que todos os identificadores citados existem nos modelos enviados e recebidos.

## Comparação

A aba `Comparação` permite alternar entre `AST` e `Abstrato`. Ela não usa uma porcentagem isolada como julgamento de correção. A interface apresenta:

- etapas correspondentes;
- etapas esperadas ainda ausentes;
- etapas extras no fluxo do aluno;
- diferenças de ordem ou caminho de decisão;
- resumo pedagógico curto sem revelar código do gabarito.

As correspondências devem usar estados visuais distintos e uma legenda textual. Verde significa correspondência confirmada, amarelo indica diferença ou correspondência parcial e cinza indica etapa ainda não encontrada. Etapas extras recebem um estado informativo, não um erro automático, porque uma solução diferente pode continuar correta.

A comparação AST é determinística e baseada na estrutura disponível. A comparação da IA é uma avaliação pedagógica complementar. Nenhuma das duas substitui execução com exemplos ou verificação final da solução.

## Estado e atualização

Cada resultado guarda uma impressão digital da versão do código usada para gerá-lo. A impressão digital pode ser uma comparação direta com a string capturada, sem dependência criptográfica. Se o código atual divergir, o resultado fica `Desatualizado`.

O estado da tela mantém separadamente:

- fluxo AST e código de origem;
- fluxo abstrato e código de origem;
- carregamento e erro de cada gerador;
- aba ativa;
- painel aberto ou fechado;
- modo selecionado na comparação.

Uma resposta antiga de geração assíncrona deve ser ignorada quando uma solicitação posterior para o mesmo gerador já tiver sido iniciada.

## Validação e erros

- Código vazio não pode ser gerado e mostra uma orientação curta.
- Código com sintaxe inválida mantém o último resultado e mostra o erro devolvido pelo analisador.
- Falha ao carregar Pyodide mantém o último resultado AST.
- Ausência de chave OpenAI retorna aviso controlado sem afetar AST, gabarito ou validação ao vivo.
- Falha de rede mantém o último resultado abstrato.
- JSON da IA, nós, arestas ou Mermaid inválidos são rejeitados pelo backend com resposta `422`.
- Identificadores da comparação que não existem no gabarito ou no fluxo do aluno são rejeitados ou removidos durante a normalização; o endpoint nunca entrega referências órfãs.
- O frontend não renderiza HTML fornecido pela IA e continua usando a sanitização do `MermaidChart`.

## Componentes e responsabilidades

- Worker Pyodide: extrair AST e produzir o modelo estrutural do aluno.
- Conversor AST/Modelo para Mermaid: formatar nós, formas, textos e conexões.
- Comparador local: mapear o modelo AST para blocos do gabarito por evidência, tipo e ordem.
- Backend de análise abstrata: montar o prompt, chamar IA, validar e normalizar JSON.
- Cliente da API: solicitar a análise abstrata.
- Painel de análise: controlar geração, cache da sessão, abas, recolhimento, desatualização e mensagens.
- Tela de prática: manter o gabarito à esquerda e integrar o novo painel sem alterar a validação verde existente.

## Testes

Testes do frontend devem cobrir:

- conversão de sequência, entrada, saída, condicional, laço e função para Mermaid;
- comparação de nós correspondentes, ausentes, extras e caminhos divergentes;
- gabarito sempre presente na coluna esquerda;
- geração somente por clique;
- ausência de nova geração ao trocar de aba ou abrir o painel;
- mudança do botão para `Gerar novamente`;
- preservação do resultado ao recolher o painel;
- selo `Desatualizado` após mudança no código;
- independência entre erros e carregamentos de AST e IA;
- descarte de respostas assíncronas antigas.

Testes do backend devem cobrir:

- prompt abstrato sem código de referência;
- endpoint para exercício existente e inexistente;
- código vazio;
- ausência de configuração OpenAI;
- JSON inválido da IA;
- Mermaid inválido;
- arestas e correspondências com IDs inexistentes;
- resposta válida normalizada.

Ao final, a suíte completa do frontend, a suíte do backend e o build de produção devem ser executados.

## Fora do escopo

- Persistir fluxogramas do aluno no banco;
- chamar a IA automaticamente enquanto o aluno digita;
- substituir os testes de entrada e saída pela comparação visual;
- executar código do aluno no backend;
- garantir equivalência formal entre quaisquer dois programas Python;
- suportar inicialmente classes, programação assíncrona, tratamento complexo de exceções e metaprogramação.

## Critérios de sucesso

1. O gabarito abstrato permanece à esquerda e continua reagindo ao código ao vivo.
2. O aluno gera um fluxo AST apenas ao pressionar o botão correspondente.
3. O aluno gera um fluxo abstrato apenas ao pressionar o botão correspondente.
4. Resultados permanecem ao trocar de aba e ao recolher o painel.
5. Alterar o código marca resultados anteriores como desatualizados.
6. A aba de comparação apresenta correspondências, ausências, extras e diferenças de caminho para AST e IA.
7. O código de referência não é enviado no pedido de análise abstrata nem revelado na interface.
8. Erros de um gerador não interrompem o outro nem a validação ao vivo existente.
