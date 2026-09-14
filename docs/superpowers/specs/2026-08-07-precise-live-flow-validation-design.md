# Validacao estrutural precisa do fluxograma vivo

## Objetivo

Reduzir falsos positivos na coloracao ao vivo do fluxograma. Um bloco somente deve ficar verde quando o codigo do aluno implementar a estrutura e o comportamento exigidos pelo gabarito, mantendo liberdade para nomes de variaveis e formas sintaticas explicitamente equivalentes.

O caso de referencia e o exercicio de vendas: um `if` nao pode satisfazer um bloco que exige `while`; `==` nao pode satisfazer `!=`; e uma comparacao com zero so pode validar o bloco quando estiver ligada a variavel correta e no lugar correto da estrutura.

## Principios

- A validacao ao vivo continua local e deterministica, baseada no AST do Python.
- A IA gera a especificacao dos blocos a partir do codigo gabarito, mas nao decide a cada tecla se o aluno acertou.
- Requisitos obrigatorios sao cumulativos. Encontrar apenas uma evidencia nao completa o bloco.
- Alternativas so sao aceitas quando declaradas explicitamente.
- Operadores relacionais diferentes nunca sao considerados equivalentes.
- Nomes de variaveis podem variar, desde que as relacoes entre seus usos sejam preservadas.
- Evidencias precisam manter contexto estrutural e identidade, em vez de serem apenas contagens globais.

## Contrato das rubricas

Cada bloco passa a usar grupos de requisitos:

```json
{
  "allOf": [
    {"type": "ast_node", "node": "While", "bind": "loop"},
    {
      "type": "comparison",
      "name": "!=",
      "left": {"bindVariable": "sentinel"},
      "right": {"constant": 0},
      "inside": "loop.condition"
    },
    {
      "type": "same_variable",
      "variable": "sentinel",
      "roles": ["input_target", "condition_operand", "accumulation_source"]
    }
  ],
  "anyOf": []
}
```

`allOf` contem tudo que precisa existir ao mesmo tempo. `anyOf` contem alternativas completas e explicitamente permitidas. Uma rubrica sem requisitos validos falha fechada e deixa o bloco pendente.

As evidencias suportadas inicialmente serao:

- `ast_node`: exige um tipo estrutural exato, como `While`, `For` ou `If`.
- `comparison`: exige operador, operandos e constantes exatos.
- `call`: exige uma chamada, como `input`, `print` ou `append`, com contexto opcional.
- `assignment`: exige atribuicao e permite vincular a variavel de destino.
- `accumulation`: exige uma atualizacao acumulativa, vinculando destino e origem.
- `operator`: exige um operador aritmetico ou de atribuicao.
- `same_variable`: exige que papeis diferentes usem a mesma variavel, independentemente de seu nome.
- `output_text`: exige uma identidade textual de saida quando o enunciado determinar texto exato.

Os campos de contexto, como `inside`, `after`, `before`, `bind` e `bindVariable`, referenciam papeis estruturais da propria rubrica, nao nomes literais escolhidos pelo aluno.

## Analise local do AST

O analisador deixa de retornar somente listas globais de chamadas, operadores e comparacoes. Ele passa a produzir fatos estruturados com:

- tipo do no;
- linhas inicial e final;
- ancestralidade, incluindo funcao, condicao, ramo e laco;
- operador e operandos normalizados;
- variaveis lidas, escritas e atualizadas;
- chamadas e seus argumentos;
- relacoes de ordem e pertencimento.

Exemplo conceitual de um fato:

```json
{
  "type": "comparison",
  "operator": "!=",
  "left": {"type": "variable", "id": "valor"},
  "right": {"type": "constant", "value": 0},
  "ancestors": [{"type": "While", "role": "condition", "id": "N4"}],
  "lines": [3]
}
```

Isso impede que uma comparacao existente em qualquer parte do programa seja usada para completar um bloco sem relacao com ela.

## Correspondencia

Para cada bloco, o validador tenta satisfazer a rubrica como um pequeno padrao sobre o AST:

1. Encontra candidatos do tipo estrutural exigido.
2. Aplica todos os requisitos de `allOf` sobre o mesmo contexto e os mesmos vinculos.
3. Avalia as alternativas de `anyOf`, quando existirem.
4. Confirma relacoes de variavel, pertencimento e ordem.
5. Consome o conjunto correspondente para evitar reutilizar uma unica instrucao em varios blocos incompativeis.
6. Marca o bloco como concluido somente quando o padrao inteiro for satisfeito.

Para o exercicio de vendas, a decisao do ciclo exige `While`, comparacao `!=` com zero e a variavel sentinela correta. Um `if nota != 0` falha pelo tipo estrutural e pela variavel; `while valor == 0` falha pelo operador; `while outro != 0` falha pelo vinculo com a entrada.

## Liberdade permitida

O aluno pode:

- escolher qualquer nome de variavel;
- escrever `total += valor` ou `total = total + valor` quando a rubrica declarar essas formas como alternativas equivalentes;
- usar ou omitir mensagens dentro de `input()` quando elas nao forem exigidas pelo enunciado;
- adicionar passos que nao contradigam o fluxo esperado.

O aluno nao pode substituir uma estrutura exigida por outra, trocar o operador ou a constante, usar uma variavel sem relacao com o dado correto, nem colocar uma operacao fora do escopo exigido.

## Geracao pela IA

O prompt de geracao recebe o codigo gabarito e deve criar cada bloco junto com sua rubrica estrutural. Ele deve:

- derivar requisitos do AST e da funcao pedagogica do bloco;
- usar `allOf` para requisitos simultaneos;
- usar `anyOf` apenas para equivalencias semanticamente autorizadas;
- informar operadores e constantes exatos;
- vincular variaveis por papeis;
- informar escopo e ordem quando forem relevantes;
- manter o Mermaid abstrato, mas alinhado a estrutura real do codigo;
- recusar rubricas vagas, objetos soltos e grupos vazios em blocos verificaveis.

A resposta da IA sera normalizada e validada no backend antes de salvar. Rubricas invalidas impedem a aprovacao do exercicio e apresentam uma mensagem clara ao criador.

## Compatibilidade com exercicios existentes

Rubricas antigas em `acceptedEvidence` permanecem legiveis apenas durante uma transicao controlada, mas nao devem continuar produzindo validacao permissiva. Elas serao convertidas para um formato conservador ou o exercicio sera sinalizado como necessitando regeneracao.

Os exercicios ja aprovados devem ter uma acao de regeneracao de rubricas a partir do codigo gabarito. A atualizacao nao altera automaticamente o enunciado nem o Mermaid aprovado sem confirmacao do professor.

## Erros e estado da interface

- Codigo com erro de sintaxe preserva o ultimo progresso valido e mostra o erro, como ocorre atualmente.
- Rubrica invalida deixa o bloco pendente; nunca o conclui por aproximacao.
- Evidencia ambigua deixa o bloco pendente e pode alimentar uma dica explicativa.
- A interface continua exibindo apenas verde para concluido e neutro para pendente nesta etapa.
- A comparacao detalhada pode explicar: estrutura incorreta, operador incorreto, constante incorreta, variavel desconectada ou operacao fora do laco.

## Testes e criterios de aceite

O conjunto minimo de regressao inclui:

- `if valor != 0` nao completa um bloco que exige `while`.
- `while valor == 0` nao completa um bloco que exige `!= 0`.
- `while valor != 1` nao completa um bloco que exige `!= 0`.
- `while outra != 0` nao completa o bloco quando `valor` e a entrada sentinela.
- Uma soma fora do `while` nao completa o bloco de acumulacao interna.
- Uma nova leitura fora do `while` nao completa a atualizacao da sentinela.
- Nomes diferentes de variaveis completam os blocos quando os vinculos sao coerentes.
- `total += venda` e `total = total + venda` podem completar o mesmo requisito quando ambas as alternativas forem declaradas.
- Uma unica chamada ou comparacao nao pode completar varios blocos que exigem ocorrencias distintas.
- Exercicios antigos nao ganham blocos verdes por rubricas vazias ou malformadas.

Testes unitarios cobrem extracao do AST, correspondencia dos grupos, vinculos e escopo. Testes de integracao cobrem a geracao, normalizacao, armazenamento e coloracao na tela. Um teste de interface reproduz o codigo incorreto mostrado pelo usuario e confirma que apenas a leitura fica verde.

## Fora do escopo

- Chamar a IA a cada alteracao do editor.
- Provar equivalencia formal entre programas arbitrarios.
- Aceitar automaticamente estruturas diferentes com comportamento parecido.
- Alterar o fluxo visual do gabarito sem aprovacao do professor.
