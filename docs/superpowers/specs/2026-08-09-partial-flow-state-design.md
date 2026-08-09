# Estado Parcial do Fluxograma Ao Vivo

## Objetivo

Mostrar em laranja os blocos do fluxograma para os quais o codigo do aluno apresenta evidencia relevante, mas ainda nao satisfaz todos os requisitos estruturais. Verde continua reservado para blocos totalmente corretos e cinza para blocos sem evidencia suficiente.

## Estados Visuais

- Verde: todos os requisitos obrigatorios do bloco e da alternativa selecionada foram satisfeitos.
- Laranja: existe pelo menos um requisito estrutural do bloco satisfeito, mas faltam requisitos ou ha divergencias de operador, constante, variavel, escopo, ordem ou tipo de estrutura.
- Cinza: nao existe requisito relevante satisfeito.

O contador de progresso contabiliza apenas blocos verdes.

## Arquitetura

`structuralMatcher` passara a retornar, para cada bloco pendente, uma pontuacao de evidencia parcial baseada nos mesmos fatos AST e nas mesmas regras de correspondencia usadas para o verde. A correspondencia parcial nao pode consumir fatos nem alterar o resultado dos blocos completos.

`liveValidator` transformara a saida do matcher em `partialBlockIds` e `partialNodeIds`, sem alterar `completedBlockIds` ou `completedNodeIds`.

`PracticeView` encaminhara ambos os conjuntos ao componente Mermaid. `MermaidChart` aplicara uma classe exclusiva para os nos parciais, sempre com prioridade inferior ao verde e superior ao estado neutro.

## Regra de Evidencia Parcial

Um bloco fica laranja quando pelo menos um requisito valido encontra um fato AST compatível por tipo e por uma caracteristica principal. Caracteristicas principais incluem o tipo de no AST, o nome de uma chamada, a forma de acumulacao, ou o operador de uma comparacao.

Uma comparacao com constante, operador, variavel ou proprietario divergente ainda conta como evidencia parcial quando a comparacao existe. Um `if` no lugar de um `while` tambem conta como parcial para um bloco de decisao/laco, pois ha uma estrutura de controle relacionada, mas nunca como completo.

Rubricas malformadas, legadas ou estruturalmente impossiveis permanecem cinza e continuam solicitando atualizacao de criterios; elas nao produzem laranja.

## Testes

- Matcher: bloco parcialmente satisfeito por comparacao com constante errada, estrutura de controle errada e acumulacao incompleta.
- Validador: IDs parciais retornados sem contaminar os IDs concluidos.
- Mermaid: classe laranja aplicada apenas a nos parciais e verde tem precedencia quando um no aparece nos dois conjuntos.
- Practice view: contador permanece baseado somente nos blocos verdes.
