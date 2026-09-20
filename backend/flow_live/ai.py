import json
import logging
import os

from .validation import (
    extract_mermaid_nodes,
    extract_mermaid_terminal_node_ids,
    mermaid_shape_kinds,
)

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover
    OpenAI = None


class MissingAIConfiguration(RuntimeError):
    pass


class BlockExplanationServiceError(RuntimeError):
    pass


logger = logging.getLogger(__name__)


MERMAID_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "mermaid_generation",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {"mermaid": {"type": "string"}},
            "required": ["mermaid"],
            "additionalProperties": False,
        },
    },
}

STUDENT_FLOW_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "student_flow",
        "strict": False,
        "schema": {
            "type": "object",
            "properties": {
                "mermaid": {"type": "string"},
                "nodes": {"type": "array"},
                "edges": {"type": "array"},
                "comparison": {"type": "object"},
            },
            "required": ["mermaid", "nodes", "edges", "comparison"],
            "additionalProperties": False,
        },
    },
}

NATURAL_LANGUAGE_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "natural_language_evaluation",
        "strict": False,
        "schema": {
            "type": "object",
            "properties": {
                "score": {"type": "integer", "minimum": 0, "maximum": 100},
                "feedback": {"type": "string"},
                "studentMermaid": {"type": "string"},
                "nodes": {"type": "array"},
                "comparison": {"type": "object"},
            },
            "required": ["score", "feedback", "studentMermaid", "nodes", "comparison"],
            "additionalProperties": False,
        },
    },
}

JSON_OUTPUT_LIMITS = {
    "exercise": 3600,
    "mermaid": 1600,
    "blocks": 3600,
    "explanations": 3200,
    "student_flow": 1800,
    "natural_language": 1600,
}


STRUCTURAL_RUBRIC_CONTRACT = """
rubric deve ser sempre um objeto JSON com allOf e anyOf. allOf contém requisitos simultaneamente obrigatórios. anyOf contém grupos completos de alternativas; só use alternativas quando forem explicitamente equivalentes no código gabarito.
Cada requisito precisa usar exatamente um destes formatos:
- ast_node: {"type":"ast_node","node":"While","bindNode":"sales_loop","afterRef":"first_read"}. node só pode ser If, While, For, FunctionDef, Return, Assign, AnnAssign, AugAssign ou Expr.
- comparison: {"type":"comparison","name":"!=","constant":0,"variableBind":"sale","ownerRef":"sales_loop"}. name só pode ser ==, !=, <, <=, > ou >=. Toda comparison deve incluir constant, variableBind ou variableRef e ownerRef; use exatamente um entre variableBind e variableRef.
- call: {"type":"call","name":"input","targetBind":"sale","bindOccurrence":"first_read"}
- assignment: {"type":"assignment","targetBind":"total","constant":0,"beforeRef":"sales_loop","outsideRef":"sales_loop"}
- accumulation: {"type":"accumulation","targetRef":"total","sourceRef":"sale","operator":"+=","form":"augmented","bindOccurrence":"sum_step","parentRef":"sales_loop"}. form só pode ser augmented ou self_add; augmented usa operator += e self_add usa operator +.
- operator: {"type":"operator","name":"+=","insideRef":"sales_loop"}. name só pode ser ==, !=, <, <=, >, >=, +, -, *, /, %, +=, -=, *=, /= ou %=.
- output_text: {"type":"output_text","value":"Total","afterRef":"sales_loop","outsideRef":"sales_loop"}
bindOccurrence e bindNode nomeiam a ocorrência de uma instrução. beforeRef e afterRef preservam a ordem lexical; insideRef exige descendência, parentRef exige o pai estrutural direto e outsideRef exige que a ocorrência esteja fora da estrutura referenciada.
Toda referência Ref deve apontar para um Bind declarado em um bloco anterior, ou em um requisito anterior do mesmo grupo allOf, copiando literalmente o nome desse Bind. Nunca use referências futuras ou inventadas.
IDs Mermaid nunca são nomes de Bind ou Ref. Nomes de variáveis Python também não viram Ref antes de terem aparecido literalmente em um campo Bind.
Use Bind na primeira ocorrência e Ref somente nas ocorrências seguintes. Em caso de dúvida, use Bind novamente com o mesmo nome. Nunca envie o Bind e o Ref da mesma relação no mesmo requisito.
Campos opcionais beforeRef, afterRef, insideRef, parentRef e outsideRef devem ser null quando não houver um Bind anterior exato e necessário. Não invente um nome apenas para preencher esses campos.
Toda condição de If, While ou For que compare uma variável com uma constante deve declarar primeiro o ast_node com bindNode e, imediatamente depois, a comparison com ownerRef apontando para esse bindNode. Uma comparison nunca pode aparecer isolada nem antes de seu proprietário.
While, For e If nunca são equivalentes. == e != nunca são equivalentes. Os nomes das variáveis podem mudar, mas as relações de destino, origem, proprietário, ocorrência, ordem e escopo precisam permanecer consistentes por meio de Bind e Ref.
Para comparações entre uma variável e uma constante, name deve ser o operador normalizado do ponto de vista da variável: 0 < x usa name >, enquanto x < 0 usa name <.
Exemplo completo de rubrica para o ciclo de vendas:
{"allOf":[{"type":"ast_node","node":"While","bindNode":"sales_loop"},{"type":"comparison","name":"!=","constant":0,"variableBind":"sale","ownerRef":"sales_loop"}],"anyOf":[]}
Para a soma das vendas, declare as formas exatas como alternativas completas sem referências futuras: {"allOf":[{"type":"assignment","targetBind":"total","constant":0,"beforeRef":"sales_loop","outsideRef":"sales_loop"}],"anyOf":[{"allOf":[{"type":"accumulation","targetRef":"total","sourceRef":"sale","operator":"+=","form":"augmented","bindOccurrence":"sum_step","parentRef":"sales_loop"},{"type":"call","name":"input","targetRef":"sale","parentRef":"sales_loop","afterRef":"sum_step"}]},{"allOf":[{"type":"accumulation","targetRef":"total","sourceRef":"sale","operator":"+","form":"self_add","bindOccurrence":"sum_step","parentRef":"sales_loop"},{"type":"call","name":"input","targetRef":"sale","parentRef":"sales_loop","afterRef":"sum_step"}]}]}
Um bloco não pode usar uma chamada, atribuição ou comparação genérica isolada quando o código gabarito fornece estrutura, operandos, escopo ou relações entre variáveis.
Todo bloco Mermaid que não seja Início ou Fim deve ter pelo menos um requisito estrutural válido em allOf ou em um grupo allOf de anyOf. Nunca retorne rubric como texto, lista solta, acceptedEvidence ou explicação.
""".strip()


_NULLABLE_STRING = {"type": ["string", "null"], "minLength": 1}
_NULLABLE_CONSTANT = {"type": ["string", "number", "boolean", "null"]}
_OCCURRENCE_FIELDS = (
    "bindOccurrence",
    "insideRef",
    "parentRef",
    "outsideRef",
    "beforeRef",
    "afterRef",
)
_REFERENCE_STRING_FIELDS = set(_OCCURRENCE_FIELDS) | {
    "bindNode",
    "variableBind",
    "variableRef",
    "ownerRef",
    "targetBind",
    "targetRef",
    "sourceBind",
    "sourceRef",
}


def _rubric_requirement_schema():
    properties = {
        "type": {
            "type": "string",
            "enum": [
                "ast_node",
                "comparison",
                "call",
                "assignment",
                "accumulation",
                "operator",
                "output_text",
            ],
        },
        "node": _NULLABLE_STRING,
        "name": _NULLABLE_STRING,
        "constant": _NULLABLE_CONSTANT,
        "variableBind": _NULLABLE_STRING,
        "variableRef": _NULLABLE_STRING,
        "ownerRef": _NULLABLE_STRING,
        "targetBind": _NULLABLE_STRING,
        "targetRef": _NULLABLE_STRING,
        "sourceBind": _NULLABLE_STRING,
        "sourceRef": _NULLABLE_STRING,
        "operator": _NULLABLE_STRING,
        "form": _NULLABLE_STRING,
        "value": _NULLABLE_STRING,
        "bindNode": _NULLABLE_STRING,
        **{field: _NULLABLE_STRING for field in _OCCURRENCE_FIELDS},
    }

    def variant(requirement_type, **overrides):
        variant_properties = {
            field: {"type": "null"}
            for field in properties
        }
        variant_properties.update(
            {field: dict(_NULLABLE_STRING) for field in _OCCURRENCE_FIELDS}
        )
        variant_properties["type"] = {"type": "string", "enum": [requirement_type]}
        variant_properties.update(overrides)
        for field in _REFERENCE_STRING_FIELDS:
            field_schema = variant_properties.get(field, {})
            if field_schema.get("type") == "string":
                field_schema.setdefault("minLength", 1)
        return {
            "type": "object",
            "properties": variant_properties,
            "required": list(variant_properties),
            "additionalProperties": False,
        }

    variants = [
        variant(
            "ast_node",
            node={"type": "string", "enum": [
                "If", "While", "For", "FunctionDef", "Return",
                "Assign", "AnnAssign", "AugAssign", "Expr",
            ]},
            bindNode={"type": "string"},
        ),
        variant(
            "comparison",
            name={"type": "string", "enum": ["==", "!=", "<", "<=", ">", ">="]},
            constant=dict(_NULLABLE_CONSTANT),
            variableBind={"type": "string"},
            variableRef={"type": "null"},
            ownerRef={"type": "string"},
        ),
        variant(
            "comparison",
            name={"type": "string", "enum": ["==", "!=", "<", "<=", ">", ">="]},
            constant=dict(_NULLABLE_CONSTANT),
            variableBind={"type": "null"},
            variableRef={"type": "string"},
            ownerRef={"type": "string"},
        ),
        variant(
            "call", name={"type": "string"}, targetBind={"type": "string"}, targetRef={"type": "null"}
        ),
        variant(
            "call", name={"type": "string"}, targetBind={"type": "null"}, targetRef={"type": "string"}
        ),
        variant(
            "call", name={"type": "string"}, targetBind={"type": "null"}, targetRef={"type": "null"}
        ),
        variant(
            "assignment",
            targetBind={"type": "string"},
            targetRef={"type": "null"},
            constant=dict(_NULLABLE_CONSTANT),
        ),
        variant(
            "assignment",
            targetBind={"type": "null"},
            targetRef={"type": "string"},
            constant=dict(_NULLABLE_CONSTANT),
        ),
        variant(
            "operator",
            name={"type": "string", "enum": [
                "==", "!=", "<", "<=", ">", ">=", "+", "-", "*", "/", "%",
                "+=", "-=", "*=", "/=", "%=",
            ]},
        ),
        variant("output_text", value={"type": "string"}),
    ]
    for target_field, target_other in (("targetBind", "targetRef"), ("targetRef", "targetBind")):
        for source_field, source_other in (("sourceBind", "sourceRef"), ("sourceRef", "sourceBind")):
            for operator, form in (("+=", "augmented"), ("+", "self_add")):
                variants.append(
                    variant(
                        "accumulation",
                        **{
                            target_field: {"type": "string"},
                            target_other: {"type": "null"},
                            source_field: {"type": "string"},
                            source_other: {"type": "null"},
                            "operator": {"type": "string", "enum": [operator]},
                            "form": {"type": "string", "enum": [form]},
                        },
                    )
                )
    return {"anyOf": variants}


RUBRIC_BLOCKS_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "exercise_rubric_blocks",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "blocks": {
                    "type": "array",
                    "items": {"$ref": "#/$defs/block"},
                }
            },
            "required": ["blocks"],
            "additionalProperties": False,
            "$defs": {
                "requirement": _rubric_requirement_schema(),
                "alternative": {
                    "type": "object",
                    "properties": {
                        "allOf": {
                            "type": "array",
                            "items": {"$ref": "#/$defs/requirement"},
                        }
                    },
                    "required": ["allOf"],
                    "additionalProperties": False,
                },
                "rubric": {
                    "type": "object",
                    "properties": {
                        "allOf": {
                            "type": "array",
                            "items": {"$ref": "#/$defs/requirement"},
                            "minItems": 1,
                        },
                        "anyOf": {
                            "type": "array",
                            "items": {"$ref": "#/$defs/alternative"},
                        },
                    },
                    "required": ["allOf", "anyOf"],
                    "additionalProperties": False,
                },
                "block": {
                    "type": "object",
                    "properties": {
                        "id": {"type": "string"},
                        "mermaidNodeId": {"type": "string"},
                        "label": {"type": "string"},
                        "kind": {
                            "type": "string",
                            "enum": ["input", "output", "decision", "loop", "process", "function"],
                        },
                        "rubric": {"$ref": "#/$defs/rubric"},
                        "hint": {"type": "string"},
                    },
                    "required": ["id", "mermaidNodeId", "label", "kind", "rubric", "hint"],
                    "additionalProperties": False,
                },
            },
        },
    },
}


MERMAID_ACTION_SHAPES = """
CLASSIFICAÇÃO PELA AÇÃO PRINCIPAL
- Comece os rótulos de entrada com 'Ler' ou 'Receber' e os de saída com 'Exibir', 'Mostrar' ou 'Imprimir'. Use paralelogramo nos dois casos, inclusive para mensagens de erro e resultados dentro de laços.
- input(), leitura de arquivo ou recebimento externo: A[/"Ler temperatura"/]. print(), exibição ou gravação externa: B[/"Exibir média"/]. Não use retângulo, documento, cilindro ou terminal para entrada/saída.
- Cálculos, atribuições e alterações internas de listas são processamento: C["Calcular média"], D["Criar lista"], E["Adicionar temperatura à lista"]. Armazenar na lista não é saída de dados.
- Testes e condições de repetição usam losango: F{"Há valores para ler?"}, G{"Nota é válida?"}. Mencionar 'ler' ou 'saída' em uma pergunta não a transforma em entrada/saída.
- Use terminal exclusivamente em A(["Início"]) e Z(["Fim"]). Fim representa encerramento, nunca impressão de um resultado.
- Separe leitura, processamento e saída em nós próprios quando houver ações distintas. Exemplo: Ler valor (paralelogramo) -> Calcular dobro (retângulo) -> Exibir dobro (paralelogramo) -> Fim (terminal).
""".strip()

WORKED_EXAMPLE_GUIDANCE = """
EXPLICAÇÕES POR EXEMPLOS RESOLVIDOS (worked examples)
Atue como professor de Pensamento Computacional: explique a resolução do problema, não apenas a sintaxe.
Explique primeiro o mecanismo real do trecho Python e depois, somente quando ajudar a entender a lógica, faça uma simulação curta com valores coerentes. Nunca use apenas 'exemplo ilustrativo' ou uma frase do tipo 'o usuário insere 2': isso não substitui explicar o código.
Em summary, explique o subobjetivo do bloco no problema. Em steps, apresente o estado anterior, a instrução Python, seu efeito e por que o próximo passo é necessário. Use de 2 a 5 passos curtos; para blocos de entrada com conversão, use ao menos 3 passos.

PROGRESSÃO PEDAGÓGICA DA QUESTÃO
- Leia os blocos na ordem do fluxograma. A primeira ocorrência de um conceito merece a explicação completa; nas ocorrências seguintes, retome apenas o que mudou ou a nova função daquele conceito na solução.
- Por exemplo, explique int(...) em detalhe na primeira leitura: conversão de texto para inteiro e motivo da conversão. Se houver outro int(...) depois, não repita essa aula; diga de modo natural que a nova entrada passa pela mesma conversão já apresentada e foque no novo dado que ela fornece.
- Aplique o mesmo princípio a input(), print(), listas, atribuições, comparações e laços. Evite repetir definições; cada bloco deve acrescentar entendimento sobre a estratégia de resolução.
- Escreva como um professor experiente conduzindo o raciocínio: frases completas, transições naturais entre os passos e ligação clara entre o dado atual, a ação e a próxima decisão. Não use frases genéricas, checklist mecânico ou repetição de sintaxe sem propósito.

COMO EXPLICAR ENTRADA DE DADOS
- Diga explicitamente que input() pausa o programa, mostra a mensagem entre aspas quando houver uma, e recebe o que a pessoa digita como texto.
- Se houver int(input(...)), explique a ordem: input() recebe o texto; int(...) converte esse texto para número inteiro; a atribuição guarda o número na variável. Para float(...), explique conversão para número decimal. Não diga que input já devolve um número.
- Explique o nome e o papel da variável no problema e onde ela será usada adiante. Não crie uma simulação para uma leitura simples.

COMO EXPLICAR OS OUTROS TIPOS DE BLOCO
- Para processamento e atribuição, explique os operandos, a transformação e onde o resultado é guardado antes de usar números concretos.
- Para saída, explique que print() transforma o valor final em uma mensagem visível para quem executa o programa e relacione a mensagem à pergunta do enunciado.
- Para decisões, explique a comparação, os valores ou condições que ela testa e o motivo de cada ramo. Para laços, explique repetição, atualização de estado e condição de parada.

SÓ USE SIMULAÇÃO QUANDO ELA ESCLARECER UMA PARTE MAIS COMPLEXA, como um cálculo com várias etapas, a escolha de um ramo ou uma iteração de laço. Nesse caso, identifique-a literalmente como 'Simulação didática:' e diga por que ela ajuda a acompanhar a lógica. Use os mesmos dados em toda a simulação, sem reiniciar ou trocar valores. Para processamento, mostre a transformação concreta. Para saída, mostre o resultado da simulação e seu significado no problema.
Para decisões, avalie a condição com os valores do exemplo e indique qual ramo segue. Se explicar o outro ramo, identifique explicitamente um cenário alternativo, sem fingir que ambos ocorrem na mesma execução.
Para laços, ilustre uma ou duas iterações, o que muda e a condição de parada. Não invente iterações nem resultados incompatíveis com o gabarito.
Relacione cada explicação ao enunciado, ao código e às conexões reais do fluxograma. Pode citar variáveis, expressões e trechos Python. Não diga que executou o código: é uma simulação didática. Não copie o exemplo abaixo para problemas diferentes.

EXEMPLO DO ESTILO ESPERADO
Problema: ler uma quantidade e mostrar seu dobro. Código: quantidade = int(input()); dobro = quantidade * 2; print(dobro).
Ler quantidade: summary='Obter a quantidade que será usada para calcular o dobro.' steps=['input() espera a pessoa informar uma quantidade; como não há mensagem entre aspas, a leitura é feita sem texto de orientação.', 'int(...) converte o texto recebido para número inteiro, necessário para multiplicar a quantidade depois.', 'A atribuição guarda esse número em quantidade; se a pessoa digitar 3, quantidade passa a valer 3 para o próximo bloco.']
Calcular dobro: summary='Determinar uma quantidade duas vezes maior.' steps=['Antes do cálculo, quantidade vale 3.', 'dobro = quantidade * 2 transforma 3 em 6 e guarda 6 em dobro.', 'O próximo bloco vai apresentar esse resultado.']
Exibir dobro: summary='Comunicar a quantidade dobrada pedida pelo problema.' steps=['dobro já vale 6; print(dobro) mostra 6.', 'A saída responde ao problema para a entrada 3; o fluxo segue para Fim.']
Este é um exemplo pedagógico, não o formato de saída: respeite o contrato JSON e os IDs recebidos.
""".strip()


def build_mermaid_generation_messages(prompt, reference_code, subject):
    system = """
Você é um tutor de programação Python e gerador de fluxogramas interativos.
Responda exclusivamente com JSON válido.

REGRAS PEDAGÓGICAS DO FLUXOGRAMA
A explicação tem que ser abstrata, evitando códigos explícitos de programação.
Cada nó deve conter a ação principal do passo.
Para explicar melhor um passo, crie nós auxiliares conectados ao passo principal.
Escreva rótulos de ações em português do Brasil.

REGRAS DO MERMAID
O Mermaid deve começar com flowchart TD.
Use apenas sintaxe de flowchart Mermaid.
Processos devem usar A["Texto"].
Decisões devem usar A{"Texto"}.
Início e fim devem usar A(["Texto"]).
Entrada e saída devem usar paralelogramo, por exemplo A[/"Ler número"/].
Qualquer ação que envolva leitura, entrada, impressão, exibição ou saída de dados deve usar exclusivamente paralelogramo.
Todos os nós Mermaid devem usar texto entre aspas duplas.
Proibido usar <br> ou qualquer HTML.
É proibido misturar caracteres de abertura e fechamento de nó, como abrir com { e fechar com ].
Um nó por linha.
Uma conexão por linha.
No JSON, use \\n para separar as linhas do diagrama.
Proibido encadear A --> B --> C na mesma linha.
Proibido usar \\n ou \\\\n dentro de textos de nós.
Conexões devem usar X --> Y, com rótulos como X -- "Sim" --> Y quando necessário.
Toda origem e todo destino de conexão deve ser um ID de nó declarado em sua própria linha. Nunca use palavras de rótulos, como principal ou extra, como origem ou destino de uma seta.
A última ação do bloco do loop DEVE se conectar de volta ao nó da condição principal para fechar o ciclo visual.

__MERMAID_ACTION_SHAPES__

CONTRATO DO JSON
Retorne exatamente {"mermaid":"..."}.

AUTOVERIFICAÇÃO SILENCIOSA ANTES DE RESPONDER
- Confirme que toda origem e todo destino de seta possui uma declaração de nó própria.
- Confirme que cada declaração usa símbolos pareados e aspas duplas no texto.
- Confirme que leitura e saída usam paralelogramo, decisões usam losango e início/fim usam terminal.
- Confirme que cada laço possui uma seta de retorno para sua condição.
- Confirme que não há HTML, nós implícitos, setas encadeadas ou texto de código Python nos rótulos.
Se algum item falhar, corrija internamente antes de emitir o único JSON final. Não descreva essa verificação.
""".replace("__MERMAID_ACTION_SHAPES__", MERMAID_ACTION_SHAPES).strip()
    user = {
        "subject": subject,
        "prompt": prompt,
        "referenceCode": reference_code,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_mermaid_repair_messages(
    prompt, reference_code, subject, invalid_mermaid, validation_error
):
    messages = build_mermaid_generation_messages(prompt, reference_code, subject)
    messages[0]["content"] += "\n\nCorrija somente o Mermaid inválido recebido. Preserve a lógica do código e retorne novamente apenas {\"mermaid\":\"...\"}."
    messages[1]["content"] = json.dumps(
        {
            "subject": subject,
            "prompt": prompt,
            "referenceCode": reference_code,
            "invalidMermaid": invalid_mermaid,
            "validationError": validation_error,
        },
        ensure_ascii=False,
    )
    return messages


def _nonterminal_mermaid_nodes(mermaid):
    terminal_node_ids = extract_mermaid_terminal_node_ids(mermaid)
    return [
        {
            "mermaidNodeId": node["id"],
            "label": node["label"],
            "kinds": sorted(mermaid_shape_kinds(node["shape"])),
        }
        for node in extract_mermaid_nodes(mermaid)
        if node["id"] not in terminal_node_ids
    ]


def _block_identities(blocks):
    return [
        {
            "id": block.get("id"),
            "mermaidNodeId": block.get("mermaidNodeId"),
            "label": block.get("label"),
            "kind": block.get("kind"),
        }
        for block in blocks
    ]


def build_block_generation_messages(prompt, reference_code, subject, mermaid):
    system = f"""
Você é um tutor de programação Python e gerador de critérios estruturais.
Responda exclusivamente com JSON válido contendo apenas blocks.
Retorne exatamente {{"blocks":[...]}}.
Cada bloco deve conter id, mermaidNodeId, label, kind, rubric e hint.
Retorne exatamente um bloco para cada nó não terminal recebido, na mesma ordem.
Os nós Mermaid recebidos são imutáveis: não adicione, remova, renomeie ou altere a ordem deles.
id, mermaidNodeId, label e kind devem corresponder exatamente ao nó recebido; kind deve ser um dos kinds permitidos para esse nó.
rubric deve corresponder ao código gabarito e hint deve ser uma dica curta que não entregue a resposta.

CONTRATO ESTRUTURAL
{STRUCTURAL_RUBRIC_CONTRACT}

AUTOVERIFICAÇÃO SILENCIOSA ANTES DE RESPONDER
- Compare a lista final com nodes: deve haver exatamente um bloco para cada nó recebido, na mesma ordem.
- Percorra os blocos e requisitos em ordem e mantenha uma tabela mental de Bind já declarados; todo campo terminado em Ref deve apontar somente para essa tabela.
- Nunca use o id Mermaid (como A, D ou E), o texto do nó ou um nome traduzido como Ref. Um Ref deve ser cópia literal de um Bind anterior.
- Se uma relação de ordem ou escopo não puder apontar para um Bind anterior exato, devolva null nesse campo opcional.
- Confirme que o próprio referenceCode satisfaz todos os itens de allOf e pelo menos um grupo completo de anyOf.
- Confirme que While, For e If, os operadores, as constantes, a ordem e o escopo correspondem exatamente ao código gabarito.
- Confirme que augmented usa += e self_add usa +.
- Confirme que cada bloco possui hint não vazio e que o JSON contém somente blocks.
Se algum item falhar, corrija internamente antes de emitir o único JSON final. Não descreva essa verificação.
""".strip()
    user = {
        "subject": subject,
        "prompt": prompt,
        "referenceCode": reference_code,
        "mermaid": mermaid,
        "nodes": _nonterminal_mermaid_nodes(mermaid),
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_explanation_response_format(blocks, reference_code):
    line_count = max(1, len(str(reference_code or "").splitlines()))
    explanation_schema = {
        "type": "object",
        "properties": {
            "summary": {"type": "string", "minLength": 1},
            "sourceStartLine": {"type": "integer", "minimum": 1, "maximum": line_count},
            "sourceEndLine": {"type": "integer", "minimum": 1, "maximum": line_count},
            "steps": {
                "type": "array",
                "items": {"type": "string", "minLength": 1},
                "minItems": 1,
                "maxItems": 5,
            },
        },
        "required": ["summary", "sourceStartLine", "sourceEndLine", "steps"],
        "additionalProperties": False,
    }
    block_ids = [str(block.get("id") or "").strip() for block in blocks]
    explanations_properties = {
        block_id: explanation_schema for block_id in block_ids if block_id
    }
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "canonical_block_explanations",
            "strict": True,
            "schema": {
                "type": "object",
                "properties": {
                    "explanations": {
                        "type": "object",
                        "properties": explanations_properties,
                        "required": list(explanations_properties),
                        "additionalProperties": False,
                    },
                },
                "required": ["explanations"],
                "additionalProperties": False,
            },
        },
    }


def build_explanation_generation_messages(prompt, reference_code, mermaid, blocks):
    system = """
Você é um professor de Pensamento Computacional e programação Python.
Responda exclusivamente com JSON válido contendo apenas explanations, um objeto indexado pelos IDs recebidos.
__WORKED_EXAMPLE_GUIDANCE__

CONTRATO DAS EXPLICAÇÕES
Para cada ID recebido, retorne summary, sourceStartLine, sourceEndLine e steps.
sourceStartLine e sourceEndLine são linhas 1-indexadas do código numerado e devem delimitar o menor trecho contínuo que implementa o bloco.
Nunca escolha uma linha vazia. O início e o fim do intervalo devem apontar para linhas que contenham código; inclua linhas vazias internas somente quando fizerem parte do trecho contínuo necessário.
Não retorne pythonSnippet nem sourceLines: o serviço extrai o trecho literal diretamente do código gabarito usando o intervalo informado.
steps deve conter de 1 a 5 strings não vazias.
Não gere terminalExplanation nem explicações para Início/Fim. O serviço monta o Fim localmente com o código completo do gabarito; não repita a última explicação como conclusão.

AUTOVERIFICAÇÃO SILENCIOSA ANTES DE RESPONDER
- Confirme que existe exatamente uma explicação para cada id recebido.
- Confira se os intervalos existem no código numerado e correspondem ao papel do bloco.
- Confirme que cada explicação está vinculada simultaneamente ao enunciado, ao fluxograma e ao código gabarito.
- Confirme que cada lista steps possui entre 1 e 5 itens e demonstra o raciocínio com valores consistentes do exemplo.
- Confirme que não há IDs extras, pythonSnippet, sourceLines ou resposta final inventada.
Se algum item falhar, corrija internamente antes de emitir o único JSON final. Não descreva essa verificação.
""".replace("__WORKED_EXAMPLE_GUIDANCE__", WORKED_EXAMPLE_GUIDANCE).strip()
    user = {
        "prompt": prompt,
        "referenceCode": reference_code,
        "numberedReferenceCode": "\n".join(
            f"{line_number}: {line if line.strip() else '[linha vazia - não use]'}"
            for line_number, line in enumerate(str(reference_code or "").splitlines(), start=1)
        ),
        "mermaid": mermaid,
        "blocks": blocks,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_block_repair_messages(
    prompt, reference_code, subject, mermaid, invalid_blocks, validation_error
):
    system = f"""
Você é um tutor de programação Python. Corrija critérios estruturais inválidos.
Responda exclusivamente com JSON válido contendo apenas blocks.
Retorne exatamente {{"blocks":[...]}}.
Retorne exatamente um bloco para cada nó não terminal recebido, na mesma ordem.
Os nós Mermaid recebidos são imutáveis: não adicione, remova, renomeie ou altere a ordem deles.
id, mermaidNodeId, label e kind devem corresponder exatamente ao nó recebido; kind deve ser um dos kinds permitidos para esse nó.
As identidades de blocos recebidas são imutáveis: preserve exatamente id, mermaidNodeId, label e kind, na mesma ordem.
Corrija rubric e hint para resolver o erro de validação e corresponder ao código gabarito.

CONTRATO ESTRUTURAL
{STRUCTURAL_RUBRIC_CONTRACT}
""".strip()
    user = {
        "subject": subject,
        "prompt": prompt,
        "referenceCode": reference_code,
        "mermaid": mermaid,
        "nodes": _nonterminal_mermaid_nodes(mermaid),
        "fixedBlocks": _block_identities(invalid_blocks),
        "invalidBlocks": invalid_blocks,
        "validationError": validation_error,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_explanation_repair_messages(
    reference_code, mermaid, blocks, invalid_explanations, validation_error
):
    system = """
Você é um tutor de programação Python. Corrija somente explicações canônicas inválidas.
Responda exclusivamente com JSON válido contendo apenas explanations e terminalExplanation.
Cada explicação deve ter id, summary, pythonSnippet, sourceLines e steps.
Retorne exatamente uma explicação para cada id recebido, sem adicionar, remover ou alterar IDs.
summary deve ser não vazio. pythonSnippet deve ser um trecho literal, contínuo e não vazio do código-fonte recebido.
sourceLines deve ser uma lista ordenada e não vazia de linhas 1-indexadas que cubra exatamente pythonSnippet.
steps deve conter de 1 a 5 strings não vazias.
terminalExplanation deve conter apenas summary e steps; seus steps devem conter de 1 a 4 strings não vazias.
Snippets devem ser copiados literalmente do código-fonte e cada referência de linha deve apontar para essas linhas.
A resposta final é derivada localmente pelo serviço a partir do Python de referência e não deve ser fornecida.
""".strip()
    user = {
        "referenceCode": reference_code,
        "mermaid": mermaid,
        "blocks": blocks,
        "invalidExplanations": invalid_explanations,
        "validationError": validation_error,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_exercise_generation_messages(prompt, reference_code, subject, examples):
    system = """
Você é um tutor de programação Python e gerador de exercícios interativos.
Responda exclusivamente com JSON válido.
Crie um fluxograma Mermaid abstrato e didático, rubricas para validação ao vivo e dicas que não entregam a resposta.

REGRAS PEDAGÓGICAS DO FLUXOGRAMA
A explicação tem que ser abstrata, evitando códigos explícitos de programação.
cada nó deve conter a ação principal do passo.
Para explicar melhor um passo, crie nós auxiliares conectados ao passo principal.

REGRAS DO MERMAID
O Mermaid deve começar com flowchart TD.
Use apenas sintaxe de flowchart Mermaid.
Processos devem usar A["Texto"].
Decisões devem usar A{"Texto"}.
Início e fim devem usar A(["Texto"]).
Entrada e saída devem usar paralelogramo, por exemplo A[/"Ler número"/].
Qualquer ação que envolva leitura, entrada, impressão, exibição ou saída de dados deve usar exclusivamente paralelogramo.
Todos os nós Mermaid devem usar texto entre aspas duplas.
Proibido usar <br> ou qualquer HTML.
É proibido misturar caracteres de abertura e fechamento de nó, como abrir com { e fechar com ].
Um nó por linha.
Uma conexão por linha.
No JSON, use \\n para separar as linhas do diagrama.
Proibido encadear A --> B --> C na mesma linha.
Proibido usar \\n ou \\\\n dentro de textos de nós.
Conexões devem usar X --> Y, com rótulos como X -- "Sim" --> Y quando necessário.
A última ação do bloco do loop DEVE se conectar de volta ao nó da condição principal para fechar o ciclo visual.

__MERMAID_ACTION_SHAPES__

__WORKED_EXAMPLE_GUIDANCE__

CONTRATO DO JSON
O JSON deve conter title, subject, prompt, referenceCode, mermaid, blocks e examples.
Cada bloco deve conter id, mermaidNodeId, label, kind, rubric, hint e explanation.
Todo nó de ação, decisão, entrada ou saída do Mermaid deve ter exatamente um bloco em blocks com mermaidNodeId correspondente.
Somente os nós de Início e Fim podem ficar fora de blocks.
Todo bloco Mermaid que não seja Início ou Fim deve ter uma explanation canônica com summary, pythonSnippet, sourceLines e steps.
summary deve ser não vazio. pythonSnippet deve ser um trecho literal, contínuo e não vazio de referenceCode. sourceLines deve ser uma lista ordenada e não vazia de linhas 1-indexadas que cubra exatamente pythonSnippet. steps deve conter de 1 a 5 strings não vazias.
Não gere terminalExplanation: o sistema monta o Fim localmente com o código completo do gabarito.
Não pode inventar código, variáveis, comportamento ou linhas de código-fonte. As explicações de entrada, saída, decisão e loop devem tratar o papel real do respectivo trecho no código-fonte.
__STRUCTURAL_RUBRIC_CONTRACT__
""".replace("__STRUCTURAL_RUBRIC_CONTRACT__", STRUCTURAL_RUBRIC_CONTRACT).replace(
        "__MERMAID_ACTION_SHAPES__", MERMAID_ACTION_SHAPES
    ).replace("__WORKED_EXAMPLE_GUIDANCE__", WORKED_EXAMPLE_GUIDANCE).strip()
    user = {
        "subject": subject,
        "prompt": prompt,
        "referenceCode": reference_code,
        "examples": examples,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_rubric_upgrade_messages(exercise):
    system = f"""
Você é um tutor de programação Python. Atualize as rubricas estruturais de um exercício legado.
Responda exclusivamente com JSON válido contendo apenas blocks.
Retorne todos os blocos recebidos, na mesma ordem, preservando exatamente id, mermaidNodeId, label e kind.
Cada bloco deve conter id, mermaidNodeId, label, kind, rubric e uma dica curta em hint que não entregue a resposta.

CONTRATO ESTRUTURAL
{STRUCTURAL_RUBRIC_CONTRACT}

AUTOVERIFICAÇÃO SILENCIOSA ANTES DE RESPONDER
- Confirme que os blocos preservam exatamente identidade, rótulo, tipo e ordem recebidos.
- Percorra requisitos em ordem e confirme que todo Ref aponta para um Bind já declarado.
- Confirme que o referenceCode satisfaz integralmente cada rubrica retornada.
- Confirme operadores, constantes, relações entre variáveis, ordem e escopo diretamente no código gabarito.
- Confirme que cada bloco possui rubric e hint e que o JSON contém somente blocks.
Se algum item falhar, corrija internamente antes de emitir o único JSON final. Não descreva essa verificação.
""".strip()
    blocks = [
        {
            "id": block.get("id"),
            "mermaidNodeId": block.get("mermaidNodeId"),
            "label": block.get("label"),
            "kind": block.get("kind"),
        }
        for block in exercise.get("blocks", [])
    ]
    user = {
        "referenceCode": exercise.get("referenceCode", ""),
        "mermaid": exercise.get("mermaid", ""),
        "blocks": blocks,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_rubric_repair_messages(exercise, invalid_blocks, validation_error):
    system = f"""
Você é um tutor de programação Python. Corrija uma tentativa inválida de rubricas estruturais.
Responda exclusivamente com JSON válido contendo apenas blocks.
Retorne todos os blocos recebidos, na mesma ordem, preservando exatamente id, mermaidNodeId, label e kind.
Corrija as rubricas para que correspondam ao código gabarito e satisfaçam integralmente o contrato.
O erro de validação recebido é obrigatório: remova ou substitua a referência inválida; nunca invente Bind ou Ref.
Cada Bind usado por um Ref deve ser declarado em um bloco anterior, ou antes do Ref no mesmo allOf.
Todo bloco deve conter rubric e hint; hint deve ser uma dica curta que não entregue a resposta.

CONTRATO ESTRUTURAL
{STRUCTURAL_RUBRIC_CONTRACT}
""".strip()
    blocks = [
        {
            "id": block.get("id"),
            "mermaidNodeId": block.get("mermaidNodeId"),
            "label": block.get("label"),
            "kind": block.get("kind"),
        }
        for block in exercise.get("blocks", [])
    ]
    user = {
        "referenceCode": exercise.get("referenceCode", ""),
        "mermaid": exercise.get("mermaid", ""),
        "blocks": blocks,
        "invalidBlocks": invalid_blocks,
        "validationError": validation_error,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_exercise_repair_messages(generated, validation_error):
    system = f"""
Corrija um exercício Python gerado que falhou na validação. Responda somente JSON válido.
Preserve o enunciado, código gabarito e intenção do exercício. Corrija exclusivamente o que for necessário para resolver o erro informado.
O campo mermaid deve ser texto Mermaid puro, sem cercas Markdown, e começar literalmente com flowchart TD; nunca use graph TD.
Nunca use uma referência antes do Bind correspondente. Toda comparação precisa de variável, constante e ownerRef válidos; use exatamente ownerRef, nunca owner.
terminalExplanation.finalAnswer deve reproduzir literalmente todo o bloco final que produz a saída do código gabarito.
As explicações devem apontar para trechos literais do referenceCode.
Cada bloco precisa conter rubric, hint e explanation válidos. Siga integralmente o contrato abaixo.

CONTRATO ESTRUTURAL
{STRUCTURAL_RUBRIC_CONTRACT}
""".strip()
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps({"generated": generated, "validationError": validation_error}, ensure_ascii=False)},
    ]


def build_rubric_revision_messages(exercise, candidate_blocks, failures):
    system = f"""
Você é um tutor de programação Python. Revise critérios estruturais que falharam ao validar o código gabarito.
Responda exclusivamente com JSON válido contendo apenas blocks e preserve id, mermaidNodeId, label e kind.
Campos temporais Ref só podem apontar para bindOccurrence ou bindNode declarados antes.
Cada grupo anyOf deve ser uma alternativa completa, sem exigir formas diferentes da mesma soma simultaneamente.
output_text.value deve ser um literal exato emitido por print no código gabarito.
Cada bloco precisa incluir rubric e hint curtos.

CONTRATO ESTRUTURAL
{STRUCTURAL_RUBRIC_CONTRACT}
""".strip()
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps({
            "referenceCode": exercise.get("referenceCode", ""),
            "mermaid": exercise.get("mermaid", ""),
            "candidateBlocks": candidate_blocks,
            "failedBlocks": failures,
        }, ensure_ascii=False)},
    ]


def build_hint_messages(exercise, student_code, pending_blocks):
    return [
        {
            "role": "system",
            "content": "Você é um tutor de Python. Dê uma dica curta em português sem entregar o código pronto.",
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "prompt": exercise["prompt"],
                    "blocksPending": pending_blocks,
                    "studentCode": student_code,
                },
                ensure_ascii=False,
            ),
        },
    ]


def build_block_explanation_messages(exercise, block, student_code, block_state):
    system = """
Você é um tutor de Python. Explique somente o bloco selecionado em português do Brasil,
com no máximo duas frases curtas. Você pode citar estruturas ou nomes que apareçam no
código do aluno. Se não houver evidência relacionada, explique a finalidade geral do bloco.
Não escreva código Python ou pseudocódigo. Não forneça operador, constante, variável esperada,
expressão, saída exata, solução completa ou passos para chegar à solução.
Para estado parcial, indique apenas a categoria a revisar, sem nomear a substituição correta.
""".strip()
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": json.dumps(
                {
                    "prompt": exercise["prompt"],
                    "block": {
                        "id": block["id"],
                        "label": block["label"],
                        "kind": block["kind"],
                        "hint": block["hint"],
                        "rubric": block["rubric"],
                    },
                    "blockState": block_state,
                    "studentCode": student_code,
                },
                ensure_ascii=False,
            ),
        },
    ]


def build_final_review_messages(exercise, student_code, run_result):
    return [
        {
            "role": "system",
            "content": "Você é um corretor pedagógico de Python. Avalie a solução por ideias, não por igualdade textual.",
        },
        {
            "role": "user",
            "content": json.dumps(
                {
                    "prompt": exercise["prompt"],
                    "referenceCode": exercise["referenceCode"],
                    "studentCode": student_code,
                    "runResult": run_result,
                    "blocks": exercise["blocks"],
                },
                ensure_ascii=False,
            ),
        },
    ]


def build_student_flow_messages(exercise, student_code):
    system = """
Você é um tutor de programação Python. Gere um fluxograma abstrato e didático do código do aluno.
Responda exclusivamente com JSON válido.
Escreva todos os rótulos, motivos e resumos destinados ao aluno em português do Brasil.

REGRAS PEDAGÓGICAS DO FLUXOGRAMA
A explicação tem que ser abstrata, evitando códigos explícitos de programação.
Cada nó deve conter a ação principal do passo.
Para explicar melhor um passo, crie nós auxiliares conectados ao passo principal.
Nunca inclua código-fonte Python, variáveis literais, chamadas de função ou sintaxe de programação nos rótulos dos nós.
Etapas extras do aluno são informativas e não devem ser tratadas automaticamente como erro.

REGRAS DO MERMAID
O Mermaid deve começar com flowchart TD.
Use apenas sintaxe de flowchart Mermaid.
Processos devem usar A["Texto"].
Decisões devem usar A{"Texto"}.
Início e fim devem usar A(["Texto"]).
Entrada e saída devem usar paralelogramo, por exemplo A[/"Ler número"/].
Qualquer ação que envolva leitura, entrada, impressão, exibição ou saída de dados deve usar exclusivamente paralelogramo.
Todos os nós Mermaid devem usar texto entre aspas duplas.
Proibido usar <br> ou qualquer HTML.
É proibido misturar caracteres de abertura e fechamento de nó, como abrir com { e fechar com ].
Um nó por linha.
Uma conexão por linha.
No JSON, use \\n para separar as linhas do diagrama.
Proibido encadear A --> B --> C na mesma linha.
Proibido usar \\n ou \\\\n dentro de textos de nós.
Conexões devem usar X --> Y, com rótulos como X -- "Sim" --> Y quando necessário.
A última ação do bloco do loop DEVE se conectar de volta ao nó da condição principal para fechar o ciclo visual.

CONTRATO DO JSON
O JSON deve conter exatamente mermaid, nodes, edges e comparison.
Cada node deve conter id, label, kind, lines e evidence. kinds permitidos: start, end, input, output, process, decision, loop, function.
lines deve ser uma lista de números inteiros positivos, ou uma lista vazia quando não houver linha identificável.
evidence deve ser sempre uma lista de objetos JSON. Use [] quando não houver evidência. Nunca use texto, objeto solto ou explicação em evidence.
Exemplo válido de evidence: [{"type":"call","name":"input"}].
Cada edge deve conter from, to e label.
comparison deve conter matches, missingReferenceNodeIds, extraStudentNodeIds, pathDifferences e summary.
Cada item de matches deve conter studentNodeId, referenceNodeId e reason.
Use somente IDs de nodes gerados para studentNodeId, extraStudentNodeIds e referências de caminho do aluno.
Use o campo id de blocks, sem alterar ou inventar valores, para referenceNodeId, missingReferenceNodeIds e referências de caminho do gabarito.
""".strip()
    reference_blocks = [
        {
            "id": block.get("mermaidNodeId"),
            "label": block.get("label", ""),
            "kind": block.get("kind", "process"),
        }
        for block in exercise.get("blocks", [])
        if block.get("mermaidNodeId")
    ]
    user = {
        "prompt": exercise.get("prompt", ""),
        "mermaid": exercise.get("mermaid", ""),
        "blocks": reference_blocks,
        "studentCode": student_code,
    }
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(user, ensure_ascii=False)},
    ]


def build_natural_language_evaluation_messages(exercise, answer):
    system = """
Você é um tutor de programação. Avalie uma explicação de lógica pela sequência de ideias,
não pelas mesmas palavras, sintaxe Python ou nomes de variáveis.

Responda exclusivamente com um objeto JSON válido, sem Markdown, sem texto antes ou depois.
Use exatamente esta estrutura, preenchendo todos os campos:
{
  "score": 0,
  "feedback": "feedback curto em português",
  "studentMermaid": "flowchart TD\\nS([\\"Início\\"])",
  "nodes": [],
  "comparison": {
    "coveredReferenceNodeIds": [],
    "missingReferenceNodeIds": [],
    "summary": "resumo curto da comparação"
  }
}

score deve ser um inteiro de 0 a 100. feedback deve ser um único parágrafo em português com
3 a 5 frases concisas: explique acertos relevantes, lacunas lógicas e uma próxima ideia
conceitual para revisar, sem entregar a solução. studentMermaid deve sempre começar com
flowchart TD, usar rótulos em português e não incluir código Python nos rótulos.

Use obrigatoriamente as formas Mermaid pelo propósito de cada nó: início e fim usam terminal,
por exemplo A(["Início"]); leitura, entrada, impressão e saída usam paralelogramo, por exemplo
A[/"Ler valor"/]; cálculos, inicializações e transformações usam retângulo, por exemplo
A["Atualizar total"]; condições e perguntas usam losango, por exemplo A{"Valor é válido?"}.
Não use uma forma de processo para entrada, saída ou decisão. nodes deve ser sempre uma lista,
mesmo quando vazia. comparison deve ser sempre um objeto; coveredReferenceNodeIds e
missingReferenceNodeIds devem ser listas com IDs presentes em blocks, e summary deve ser uma
frase curta. Avalie a lógica descrita, inclusive ordem, repetições e decisões relevantes.
Nunca revele o Mermaid de referência no feedback.
""".strip()
    return [{"role": "system", "content": system}, {"role": "user", "content": json.dumps({"prompt": exercise["prompt"], "referenceMermaid": exercise["mermaid"], "blocks": [{"id": block["mermaidNodeId"], "label": block["label"]} for block in exercise["blocks"]], "answer": answer}, ensure_ascii=False)}]


class OpenAIAssistantService:
    def __init__(self, api_key=None, model=None, client=None):
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY")
        self.model = model or os.getenv("OPENAI_MODEL", "gpt-4o")
        self.prompt_cache_key = os.getenv("OPENAI_PROMPT_CACHE_KEY", "flow-live")
        self._client = client

    @property
    def client(self):
        if self._client is not None:
            return self._client
        if OpenAI is None:
            raise MissingAIConfiguration("The openai package is not installed.")
        if not self.api_key:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        self._client = OpenAI(api_key=self.api_key)
        return self._client

    def _create_json_completion(
        self, stage, messages, response_format, temperature, max_tokens=None
    ):
        response = self.client.chat.completions.create(
            model=self.model,
            response_format=response_format,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens or JSON_OUTPUT_LIMITS[stage],
            extra_body={
                "prompt_cache_key": f"{self.prompt_cache_key}:{stage}:v1",
            },
        )
        self._log_usage(stage, response)
        return json.loads(response.choices[0].message.content)

    @staticmethod
    def _usage_value(container, name):
        if container is None:
            return None
        if isinstance(container, dict):
            return container.get(name)
        return getattr(container, name, None)

    def _log_usage(self, stage, response):
        usage = getattr(response, "usage", None)
        details = self._usage_value(usage, "prompt_tokens_details")
        logger.info(
            "openai_usage stage=%s model=%s input_tokens=%s output_tokens=%s total_tokens=%s cached_tokens=%s",
            stage,
            self.model,
            self._usage_value(usage, "prompt_tokens"),
            self._usage_value(usage, "completion_tokens"),
            self._usage_value(usage, "total_tokens"),
            self._usage_value(details, "cached_tokens"),
        )

    def generate_exercise(self, prompt, reference_code, subject, examples):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "exercise",
            build_exercise_generation_messages(prompt, reference_code, subject, examples),
            {"type": "json_object"},
            temperature=0,
        )

    def generate_mermaid(self, prompt, reference_code, subject):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "mermaid",
            build_mermaid_generation_messages(prompt, reference_code, subject),
            MERMAID_RESPONSE_FORMAT,
            temperature=0,
        )

    def generate_blocks(self, prompt, reference_code, subject, mermaid):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "blocks",
            build_block_generation_messages(prompt, reference_code, subject, mermaid),
            RUBRIC_BLOCKS_RESPONSE_FORMAT,
            temperature=0,
        )

    def repair_generated_mermaid(
        self, prompt, reference_code, subject, invalid_mermaid, validation_error
    ):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "mermaid",
            build_mermaid_repair_messages(
                prompt,
                reference_code,
                subject,
                invalid_mermaid,
                validation_error,
            ),
            MERMAID_RESPONSE_FORMAT,
            temperature=0,
        )

    def generate_explanations(self, prompt, reference_code, mermaid, blocks):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "explanations",
            build_explanation_generation_messages(prompt, reference_code, mermaid, blocks),
            build_explanation_response_format(blocks, reference_code),
            temperature=0,
        )

    def repair_generated_blocks(
        self, prompt, reference_code, subject, mermaid, invalid_blocks, validation_error
    ):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "blocks",
            build_block_repair_messages(
                prompt,
                reference_code,
                subject,
                mermaid,
                invalid_blocks,
                validation_error,
            ),
            RUBRIC_BLOCKS_RESPONSE_FORMAT,
            temperature=0,
        )

    def repair_generated_explanations(
        self, reference_code, mermaid, blocks, invalid_explanations, validation_error
    ):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "explanations",
            build_explanation_repair_messages(
                reference_code,
                mermaid,
                blocks,
                invalid_explanations,
                validation_error,
            ),
            build_explanation_response_format(blocks, reference_code),
            temperature=0,
        )

    def repair_generated_exercise(self, generated, validation_error):
        return self._create_json_completion(
            "exercise",
            build_exercise_repair_messages(generated, validation_error),
            {"type": "json_object"},
            temperature=0,
        )

    def regenerate_rubrics(self, exercise):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "blocks",
            build_rubric_upgrade_messages(exercise),
            RUBRIC_BLOCKS_RESPONSE_FORMAT,
            temperature=0,
        )

    def repair_rubrics(self, exercise, invalid_blocks, validation_error):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "blocks",
            build_rubric_repair_messages(
                exercise,
                invalid_blocks,
                validation_error,
            ),
            RUBRIC_BLOCKS_RESPONSE_FORMAT,
            temperature=0,
        )

    def revise_rubrics(self, exercise, candidate_blocks, failures):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "blocks",
            build_rubric_revision_messages(exercise, candidate_blocks, failures),
            RUBRIC_BLOCKS_RESPONSE_FORMAT,
            temperature=0,
        )

    def create_hint(self, exercise, student_code, pending_blocks):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        response = self.client.chat.completions.create(
            model=self.model,
            messages=build_hint_messages(exercise, student_code, pending_blocks),
            temperature=0.4,
            max_tokens=220,
        )
        self._log_usage("hint", response)
        return response.choices[0].message.content.strip()

    def create_block_explanation(self, exercise, block, student_code, block_state):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=build_block_explanation_messages(
                    exercise,
                    block,
                    student_code,
                    block_state,
                ),
                temperature=0.2,
                max_tokens=90,
            )
        except Exception as exc:
            raise BlockExplanationServiceError(
                "A IA não pôde explicar este bloco agora."
            ) from exc
        self._log_usage("block_explanation", response)
        return response.choices[0].message.content.strip()

    def create_final_review(self, exercise, student_code, run_result):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        response = self.client.chat.completions.create(
            model=self.model,
            messages=build_final_review_messages(exercise, student_code, run_result),
            temperature=0.2,
            max_tokens=700,
        )
        self._log_usage("final_review", response)
        return response.choices[0].message.content.strip()

    def generate_student_flow(self, exercise, student_code):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "student_flow",
            build_student_flow_messages(exercise, student_code),
            STUDENT_FLOW_RESPONSE_FORMAT,
            temperature=0.2,
        )

    def evaluate_natural_language(self, exercise, answer):
        if not self.api_key and self._client is None:
            raise MissingAIConfiguration("OPENAI_API_KEY is not configured.")
        return self._create_json_completion(
            "natural_language",
            build_natural_language_evaluation_messages(exercise, answer),
            NATURAL_LANGUAGE_RESPONSE_FORMAT,
            temperature=0.2,
        )
