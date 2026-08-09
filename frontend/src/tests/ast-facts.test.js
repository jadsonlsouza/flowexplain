import { describe, expect, it } from 'vitest';
import { extractAstFacts } from '../lib/astFacts.js';

const node = (type, fields = {}, lineno, endLineno = lineno) => ({
  type,
  ...(lineno ? { lineno, endLineno } : {}),
  fields,
});

const moduleNode = (body) => node('Module', { body });
const name = (id, lineno) => node('Name', { id }, lineno);
const constant = (value, lineno) => node('Constant', { value }, lineno);
const call = (callName, args, lineno) => node('Call', {
  func: name(callName, lineno),
  args,
  keywords: [],
}, lineno);
const attributeCall = (owner, callName, args, lineno) => node('Call', {
  func: node('Attribute', { value: name(owner, lineno), attr: callName }, lineno),
  args,
  keywords: [],
}, lineno);
const assignInput = (target, lineno) => node('Assign', {
  targets: [name(target, lineno)],
  value: call('input', [], lineno),
}, lineno);
const assign = (target, value, lineno) => node('Assign', {
  targets: [name(target, lineno)],
  value,
}, lineno);
const tuple = (elements, lineno) => node('Tuple', { elts: elements, ctx: node('Store') }, lineno);
const destructuredAssign = (targets, value, lineno) => node('Assign', {
  targets: [tuple(targets.map((target) => name(target, lineno)), lineno)],
  value,
}, lineno);
const augAssign = (target, operator, source, lineno) => node('AugAssign', {
  target: name(target, lineno),
  op: node(operator),
  value: name(source, lineno),
}, lineno);
const augAssignValue = (target, operator, value, lineno) => node('AugAssign', {
  target: name(target, lineno),
  op: node(operator),
  value,
}, lineno);
const binary = (left, operator, right, lineno) => node('BinOp', {
  left,
  op: node(operator),
  right,
}, lineno);
const selfAdd = (target, source, lineno) => assign(target, node('BinOp', {
  left: name(target, lineno),
  op: node('Add'),
  right: name(source, lineno),
}, lineno), lineno);
const selfUpdate = (target, operator, right, lineno) => assign(
  target,
  binary(name(target, lineno), operator, right, lineno),
  lineno,
);
const compareNameConstant = (target, operator, value, lineno) => node('Compare', {
  left: name(target, lineno),
  ops: [node(operator)],
  comparators: [constant(value, lineno)],
}, lineno);
const compareConstantName = (value, operator, target, lineno) => node('Compare', {
  left: constant(value, lineno),
  ops: [node(operator)],
  comparators: [name(target, lineno)],
}, lineno);
const whileNode = (test, body, lineno, endLineno = lineno) => node('While', {
  test,
  body,
  orelse: [],
}, lineno, endLineno);
const ifNode = (test, body, lineno) => node('If', {
  test,
  body,
  orelse: [],
}, lineno);
const expression = (value, lineno) => node('Expr', { value }, lineno);

describe('extractAstFacts', () => {
  it('keeps while comparison, constant, variable, and body ancestry together', () => {
    const tree = moduleNode([
      assignInput('valor', 1),
      whileNode(compareNameConstant('valor', 'NotEq', 0, 2), [
        augAssign('total', 'Add', 'valor', 3),
        assignInput('valor', 4),
      ], 2, 4),
    ]);

    const { facts } = extractAstFacts(tree);
    const loop = facts.find((fact) => fact.type === 'ast_node' && fact.node === 'While');
    const comparison = facts.find((fact) => fact.type === 'comparison');
    const accumulation = facts.find((fact) => fact.type === 'accumulation');

    expect(comparison).toMatchObject({
      operator: '!=',
      target: 'valor',
      constant: 0,
      ownerId: loop.occurrenceId,
      role: 'condition',
    });
    expect(accumulation).toMatchObject({ target: 'total', sources: ['valor'], operator: '+=', form: 'augmented' });
    expect(accumulation.ancestors).toContain(loop.occurrenceId);
  });

  it('distinguishes an if comparison from a while comparison', () => {
    const { facts } = extractAstFacts(moduleNode([
      ifNode(compareNameConstant('nota', 'NotEq', 0, 2), [], 2),
    ]));

    expect(facts).toContainEqual(expect.objectContaining({ type: 'ast_node', node: 'If' }));
    expect(facts).not.toContainEqual(expect.objectContaining({ type: 'ast_node', node: 'While' }));
    expect(facts.find((fact) => fact.type === 'comparison')).toMatchObject({ operator: '!=', target: 'nota' });
  });

  it('keeps an input call attached to its assigned target', () => {
    const { facts } = extractAstFacts(moduleNode([
      assignInput('valor', 1),
    ]));

    expect(facts.find((fact) => fact.type === 'call' && fact.callName === 'input')).toMatchObject({
      target: 'valor',
    });
  });

  it('emits assignments, calls, literal print text, and generic calls without changing identities', () => {
    const { facts } = extractAstFacts(moduleNode([
      assign('limite', constant(10, 1), 1),
      expression(call('print', [constant('Resultado:', 2), name('limite', 2)], 2), 2),
      expression(attributeCall('valores', 'append', [name('limite', 3)], 3), 3),
      expression(call('calcular', [name('limite', 4)], 4), 4),
    ]));

    expect(facts).toContainEqual(expect.objectContaining({
      type: 'assignment', target: 'limite', constant: 10,
    }));
    expect(facts).toContainEqual(expect.objectContaining({
      type: 'call', callName: 'print', outputText: 'Resultado:', role: 'expression',
    }));
    expect(facts).toContainEqual(expect.objectContaining({ type: 'output_text', outputText: 'Resultado:' }));
    expect(facts).toContainEqual(expect.objectContaining({ type: 'call', callName: 'append' }));
    expect(facts).toContainEqual(expect.objectContaining({ type: 'call', callName: 'calcular' }));
  });

  it('keeps self-add distinct from augmented accumulation while preserving canonical operators', () => {
    const { facts } = extractAstFacts(moduleNode([
      selfAdd('total', 'valor', 1),
      augAssign('total', 'Add', 'extra', 2),
    ]));

    expect(facts).toContainEqual(expect.objectContaining({
      type: 'accumulation', target: 'total', sources: ['total', 'valor'], operator: '+', form: 'self_add',
    }));
    expect(facts).toContainEqual(expect.objectContaining({
      type: 'accumulation', target: 'total', sources: ['extra'], operator: '+=', form: 'augmented',
    }));
    expect(facts).toContainEqual(expect.objectContaining({ type: 'operator', operator: '+' }));
    expect(facts).toContainEqual(expect.objectContaining({ type: 'operator', operator: '+=' }));
  });

  it('preserves a target variable when it is also an augmented accumulation source', () => {
    const { facts } = extractAstFacts(moduleNode([
      augAssign('total', 'Add', 'total', 1),
    ]));

    expect(facts.find((fact) => fact.type === 'accumulation')).toMatchObject({
      target: 'total', sources: ['total'], form: 'augmented',
    });
  });

  it('preserves a target variable when it is also a self-add source', () => {
    const { facts } = extractAstFacts(moduleNode([
      selfAdd('total', 'total', 1),
    ]));

    expect(facts.find((fact) => fact.type === 'accumulation')).toMatchObject({
      target: 'total', sources: ['total'], form: 'self_add',
    });
  });

  it('emits every destructured target and keeps the first target on its call context', () => {
    const { facts, unresolvedNames } = extractAstFacts(moduleNode([
      destructuredAssign(['primeiro', 'segundo'], call('dividir', [name('primeiro', 1), name('segundo', 1)], 1), 1),
    ]));

    expect(facts).toContainEqual(expect.objectContaining({ type: 'assignment', target: 'primeiro' }));
    expect(facts).toContainEqual(expect.objectContaining({ type: 'assignment', target: 'segundo' }));
    expect(facts.find((fact) => fact.type === 'call' && fact.callName === 'dividir')).toMatchObject({
      target: 'primeiro',
    });
    expect(unresolvedNames).toEqual([]);
  });

  it('returns deterministically sorted unresolved loaded names', () => {
    const { unresolvedNames } = extractAstFacts(moduleNode([
      assign('resultado', node('BinOp', {
        left: name('zeta', 1), op: node('Add'), right: name('alfa', 1),
      }, 1), 1),
    ]));

    expect(unresolvedNames).toEqual(['alfa', 'zeta']);
  });

  it.each([
    ['Lt', '<', '>'],
    ['LtE', '<=', '>='],
    ['Gt', '>', '<'],
    ['GtE', '>=', '<='],
  ])('normalizes %s direction from the variable point of view', (astOperator, direct, reversed) => {
    const directFacts = extractAstFacts(moduleNode([
      whileNode(compareNameConstant('valor', astOperator, 0, 1), [], 1),
    ])).facts;
    const reversedFacts = extractAstFacts(moduleNode([
      whileNode(compareConstantName(0, astOperator, 'valor', 1), [], 1),
    ])).facts;

    expect(directFacts.find((fact) => fact.type === 'comparison')).toMatchObject({
      operator: direct,
      target: 'valor',
      constant: 0,
    });
    expect(reversedFacts.find((fact) => fact.type === 'comparison')).toMatchObject({
      operator: reversed,
      target: 'valor',
      constant: 0,
    });
  });

  it('emits accumulation facts only for exact single-source addition forms', () => {
    const { facts } = extractAstFacts(moduleNode([
      augAssign('total', 'Add', 'sale', 1),
      augAssign('total', 'Sub', 'sale', 2),
      augAssign('total', 'Mult', 'sale', 3),
      selfAdd('total', 'sale', 4),
      selfUpdate('total', 'Sub', name('sale', 5), 5),
      augAssignValue('total', 'Add', binary(name('sale', 6), 'Add', name('bonus', 6), 6), 6),
      selfUpdate('total', 'Add', binary(name('sale', 7), 'Add', name('bonus', 7), 7), 7),
    ]));
    const accumulations = facts.filter((fact) => fact.type === 'accumulation');

    expect(accumulations).toEqual([
      expect.objectContaining({
        line: 1,
        target: 'total',
        source: 'sale',
        operator: '+=',
        form: 'augmented',
      }),
      expect.objectContaining({
        line: 4,
        target: 'total',
        source: 'sale',
        operator: '+',
        form: 'self_add',
      }),
      expect.objectContaining({
        line: 6,
        target: 'total',
        operator: '+=',
        form: 'augmented',
      }),
    ]);
    expect(accumulations[2]).not.toHaveProperty('source');
  });

  it('shares statement occurrence identity across derived facts and preserves lexical order', () => {
    const { facts } = extractAstFacts(moduleNode([
      assignInput('sale', 1),
      whileNode(compareNameConstant('sale', 'NotEq', 0, 2), [
        augAssign('total', 'Add', 'sale', 3),
      ], 2, 3),
      expression(call('print', [constant('Total', 4)], 4), 4),
    ]));
    const inputFacts = facts.filter((fact) => fact.line === 1);
    const loopFacts = facts.filter((fact) => fact.line === 2);
    const accumulationFacts = facts.filter((fact) => fact.line === 3);
    const outputFacts = facts.filter((fact) => fact.line === 4);

    for (const statementFacts of [inputFacts, loopFacts, accumulationFacts, outputFacts]) {
      expect(statementFacts.length).toBeGreaterThan(1);
      expect(new Set(statementFacts.map((fact) => fact.occurrenceId)).size).toBe(1);
      expect(statementFacts[0].occurrenceId).toMatch(/^occurrence-/);
      expect(new Set(statementFacts.map((fact) => fact.order)).size).toBe(1);
    }
    expect(inputFacts[0].order).toBeLessThan(loopFacts[0].order);
    expect(loopFacts[0].order).toBeLessThan(accumulationFacts[0].order);
    expect(accumulationFacts[0].order).toBeLessThan(outputFacts[0].order);

    const loopOccurrenceId = loopFacts[0].occurrenceId;
    expect(accumulationFacts[0]).toMatchObject({
      parentId: loopOccurrenceId,
      ancestors: [loopOccurrenceId],
    });
    expect(outputFacts[0]).toMatchObject({ parentId: '', ancestors: [] });
  });

  it('does not report a body comparison as the owning loop condition', () => {
    const { facts } = extractAstFacts(moduleNode([
      whileNode(compareNameConstant('sale', 'NotEq', 0, 1), [
        assign('flag', compareNameConstant('other', 'NotEq', 0, 2), 2),
      ], 1, 2),
    ]));
    const loop = facts.find((fact) => fact.type === 'ast_node' && fact.node === 'While');
    const assignment = facts.find((fact) => fact.type === 'ast_node' && fact.node === 'Assign');
    const comparisons = facts.filter((fact) => fact.type === 'comparison');

    expect(comparisons.find((fact) => fact.target === 'sale').ownerId).toBe(loop.occurrenceId);
    expect(comparisons.find((fact) => fact.target === 'other')).toMatchObject({
      ownerId: assignment.occurrenceId,
      parentId: loop.occurrenceId,
      ancestors: [loop.occurrenceId],
    });
  });
});
