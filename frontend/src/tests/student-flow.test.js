import { describe, expect, it } from 'vitest';
import { buildStudentFlow } from '../lib/studentFlow.js';

const node = (type, fields = {}, lineno) => ({
  type,
  ...(lineno ? { lineno, endLineno: lineno } : {}),
  fields,
});

const moduleNode = (body) => node('Module', { body });
const nameNode = (name, lineno) => node('Name', { id: name }, lineno);
const callNode = (name, lineno) => node('Call', {
  func: nameNode(name, lineno),
  args: [],
  keywords: [],
}, lineno);
const callWithArgsNode = (name, args, lineno) => node('Call', {
  func: nameNode(name, lineno),
  args,
  keywords: [],
}, lineno);
const binOpNode = (name, operator, lineno) => node('BinOp', {
  left: nameNode(name, lineno),
  op: node(operator),
  right: node('Constant', { value: 2 }, lineno),
}, lineno);
const assignNode = (name, value, lineno) => node('Assign', {
  targets: [nameNode(name, lineno)],
  value,
}, lineno);
const exprNode = (value, lineno) => node('Expr', { value }, lineno);
const compareNode = (name, operator, lineno) => node('Compare', {
  left: nameNode(name, lineno),
  ops: [node(operator)],
  comparators: [node('Constant', { value: 7 }, lineno)],
}, lineno);
const printNode = (value, lineno) => exprNode(node('Call', {
  func: nameNode('print', lineno),
  args: [node('Constant', { value }, lineno)],
  keywords: [],
}, lineno), lineno);
const ifNode = (test, body, orelse, lineno) => node('If', { test, body, orelse }, lineno);
const forNode = (name, iterable, body, lineno) => node('For', {
  target: nameNode(name, lineno),
  iter: iterable,
  body,
  orelse: [],
}, lineno);
const appendNode = (name, value, lineno) => exprNode(node('Call', {
  func: node('Attribute', { value: nameNode(name, lineno), attr: 'append' }, lineno),
  args: [nameNode(value, lineno)],
  keywords: [],
}, lineno), lineno);
const functionNode = (name, body, lineno) => node('FunctionDef', {
  name,
  args: node('arguments', { args: [] }),
  body,
  decorator_list: [],
  returns: null,
  type_params: [],
}, lineno);
const returnNode = (value, lineno) => node('Return', { value }, lineno);
const whileNode = (test, body, lineno) => node('While', {
  test,
  body,
  orelse: [],
}, lineno);
const annAssignNode = (name, value, lineno) => node('AnnAssign', {
  target: nameNode(name, lineno),
  annotation: nameNode('int', lineno),
  value,
  simple: 1,
}, lineno);
const augAssignNode = (name, value, lineno) => node('AugAssign', {
  target: nameNode(name, lineno),
  op: node('Add'),
  value,
}, lineno);

describe('buildStudentFlow', () => {
  it('builds input, process, and output nodes with traceable lines', () => {
    const flow = buildStudentFlow(moduleNode([
      assignNode('nota', callNode('input', 1), 1),
      assignNode('dobro', binOpNode('nota', 'Mult', 2), 2),
      exprNode(callNode('print', 3), 3),
    ]));

    expect(flow.nodes.map(({ kind }) => kind)).toEqual(['start', 'input', 'process', 'output', 'end']);
    expect(flow.nodes[1].lines).toEqual([1]);
    expect(flow.mermaid).toContain('[/"Ler entrada em nota"/]');
    expect(flow.mermaid).toContain('[/"Exibir saída"/]');
  });

  it('connects if branches and loop backs with named edges', () => {
    const flow = buildStudentFlow(moduleNode([
      ifNode(compareNode('nota', 'GtE', 1), [printNode('Aprovado', 2)], [printNode('Reprovado', 3)], 1),
      forNode('item', callNode('range', 4), [appendNode('valores', 'item', 5)], 4),
    ]));

    expect(flow.edges).toEqual(expect.arrayContaining([
      expect.objectContaining({ label: 'Sim' }),
      expect.objectContaining({ label: 'Não' }),
      expect.objectContaining({ label: 'Repetir' }),
    ]));
  });

  it('records Compare operators as decision evidence while preserving the If evidence', () => {
    const flow = buildStudentFlow(moduleNode([
      ifNode(compareNode('nota', 'LtE', 1), [printNode('Aprovado', 2)], [], 1),
    ]));

    expect(flow.nodes[1].evidence).toEqual([
      { type: 'ast_node', node: 'If' },
      { type: 'comparison', name: '<=' },
    ]);
  });

  it('records each distinct operator in a chained comparison', () => {
    const chainedComparison = node('Compare', {
      left: nameNode('minimo', 1),
      ops: [node('Lt'), node('Lt'), node('LtE')],
      comparators: [nameNode('nota', 1), nameNode('maximo', 1), nameNode('limite', 1)],
    }, 1);
    const flow = buildStudentFlow(moduleNode([
      ifNode(chainedComparison, [printNode('Válido', 2)], [], 1),
    ]));

    expect(flow.nodes[1].evidence).toEqual([
      { type: 'ast_node', node: 'If' },
      { type: 'comparison', name: '<' },
      { type: 'comparison', name: '<=' },
    ]);
  });

  it('keeps function and return steps in source order', () => {
    const flow = buildStudentFlow(moduleNode([
      functionNode('dobrar', [returnNode(nameNode('valor', 2), 2)], 1),
    ]));

    expect(flow.nodes.map(({ kind }) => kind)).toEqual(['start', 'process', 'process', 'end', 'end']);
    expect(flow.nodes.map(({ label }) => label)).toEqual([
      'Início',
      'Definir função dobrar',
      'Retornar valor',
      'Fim da função dobrar',
      'Fim',
    ]);
    expect(flow.nodes[1].lines).toEqual([1]);
    expect(flow.nodes[2].lines).toEqual([2]);
    expect(flow.comparison).toEqual({
      matches: [],
      missingReferenceNodeIds: [],
      extraStudentNodeIds: [],
      pathDifferences: [],
      summary: '',
    });
  });

  it('keeps statements after a returning function definition reachable', () => {
    const flow = buildStudentFlow(moduleNode([
      functionNode('buscar', [returnNode(nameNode('valor', 2), 2)], 1),
      printNode('Resultado', 4),
    ]));
    const functionNodeId = flow.nodes.find(({ label }) => label === 'Definir função buscar').id;
    const returnNodeId = flow.nodes.find(({ label }) => label === 'Retornar valor').id;
    const functionEndId = flow.nodes.find(({ label }) => label === 'Fim da função buscar').id;
    const printNodeId = flow.nodes.find(({ label }) => label === 'Exibir mensagem: Resultado').id;
    const programEndId = flow.nodes.find(({ label }) => label === 'Fim').id;

    expect(flow.edges).toEqual(expect.arrayContaining([
      { from: functionNodeId, to: printNodeId, label: '' },
      { from: returnNodeId, to: functionEndId, label: '' },
    ]));
    expect(flow.edges).not.toContainEqual({ from: returnNodeId, to: programEndId, label: '' });
  });

  it('models while loops and append calls as accumulation steps', () => {
    const flow = buildStudentFlow(moduleNode([
      whileNode(compareNode('tentativas', 'Lt', 1), [appendNode('respostas', 'tentativas', 2)], 1),
    ]));

    expect(flow.nodes.map(({ kind }) => kind)).toEqual(['start', 'decision', 'process', 'end']);
    expect(flow.nodes[2].evidence).toEqual([
      { type: 'call', name: 'append' },
      { type: 'accumulation' },
    ]);
    expect(flow.edges).toEqual(expect.arrayContaining([
      expect.objectContaining({ label: 'Repetir' }),
      expect.objectContaining({ label: 'Não' }),
    ]));
  });

  it('recognizes annotated and augmented assignments', () => {
    const flow = buildStudentFlow(moduleNode([
      annAssignNode('idade', callNode('input', 1), 1),
      augAssignNode('total', node('Constant', { value: 1 }, 2), 2),
    ]));

    expect(flow.nodes.map(({ kind }) => kind)).toEqual(['start', 'input', 'process', 'end']);
    expect(flow.nodes[2].evidence).toEqual([
      { type: 'assignment' },
      { type: 'accumulation' },
      { type: 'operator', name: '+=' },
    ]);
  });

  it('recognizes self-referential arithmetic assignments as accumulation', () => {
    const flow = buildStudentFlow(moduleNode([
      assignNode('total', node('BinOp', {
        left: nameNode('total', 1),
        op: node('Add'),
        right: nameNode('valor', 1),
      }, 1), 1),
    ]));

    expect(flow.nodes[1].evidence).toEqual(expect.arrayContaining([
      { type: 'assignment' },
      { type: 'accumulation' },
      { type: 'operator', name: '+' },
    ]));
  });

  it('retains pedagogical output identity without exposing print syntax', () => {
    const flow = buildStudentFlow(moduleNode([
      printNode('Aprovado', 1),
      printNode('Reprovado', 2),
    ]));

    expect(flow.nodes.slice(1, 3).map(({ label }) => label)).toEqual([
      'Exibir mensagem: Aprovado',
      'Exibir mensagem: Reprovado',
    ]);
    expect(flow.nodes[1].evidence).toContainEqual({ type: 'output_text', value: 'aprovado' });
    expect(flow.mermaid).not.toContain('print(');
  });

  it('escapes labels before placing them in Mermaid syntax', () => {
    const flow = buildStudentFlow(moduleNode([
      returnNode(node('Constant', { value: 'valor "especial"' }, 1), 1),
    ]));

    expect(flow.mermaid).toContain('S2["Retornar valor &quot;especial&quot;"]');
  });

  it('represents generic calls as process nodes with call evidence', () => {
    const flow = buildStudentFlow(moduleNode([
      exprNode(callNode('calcular', 1), 1),
    ]));

    expect(flow.nodes[1]).toMatchObject({
      kind: 'process',
      label: 'Chamar calcular',
      lines: [1],
      evidence: [{ type: 'call', name: 'calcular' }],
    });
  });

  it('recognizes input nested inside a conversion assignment', () => {
    const flow = buildStudentFlow(moduleNode([
      assignNode('nota', callWithArgsNode('int', [callNode('input', 1)], 1), 1),
    ]));

    expect(flow.nodes[1]).toMatchObject({
      kind: 'input',
      label: 'Ler entrada em nota',
      lines: [1],
    });
    expect(flow.nodes[1].evidence).toEqual(expect.arrayContaining([
      { type: 'call', name: 'input' },
      { type: 'assignment' },
    ]));
  });

  it('ends return paths before following statements or loop backs', () => {
    const flow = buildStudentFlow(moduleNode([
      functionNode('avaliar', [
        ifNode(compareNode('nota', 'GtE', 1), [returnNode(nameNode('nota', 2), 2)], [printNode('Continuar', 3)], 1),
        forNode('item', callNode('range', 4), [returnNode(nameNode('item', 5), 5)], 4),
        printNode('Depois', 6),
      ], 1),
    ]));
    const functionEndId = flow.nodes.find(({ label }) => label === 'Fim da função avaliar').id;
    const returnedIds = flow.nodes
      .filter(({ label }) => label === 'Retornar nota' || label === 'Retornar item')
      .map(({ id }) => id);

    expect(returnedIds).toHaveLength(2);
    expect(flow.edges.filter(({ from }) => returnedIds.includes(from))).toEqual([
      { from: returnedIds[0], to: functionEndId, label: '' },
      { from: returnedIds[1], to: functionEndId, label: '' },
    ]);
  });
});
