const operators = {
  Eq: '==',
  NotEq: '!=',
  Lt: '<',
  LtE: '<=',
  Gt: '>',
  GtE: '>=',
  Add: '+',
  Sub: '-',
  Mult: '*',
  Div: '/',
  Mod: '%',
};

const reversedComparisons = {
  '<': '>',
  '<=': '>=',
  '>': '<',
  '>=': '<=',
  '==': '==',
  '!=': '!=',
};

export function extractAstFacts(tree) {
  const state = {
    nextId: 1,
    nextOccurrenceId: 1,
    nextOrder: 1,
    facts: [],
    assigned: new Set(),
    loaded: new Set(),
    occurrences: new WeakMap(),
  };
  visit(tree, {
    ancestors: [], ownerId: '', parentId: '', occurrenceId: '', order: 0, role: 'module',
  }, state);
  return {
    facts: state.facts,
    unresolvedNames: [...state.loaded].filter((name) => !state.assigned.has(name)).sort(),
  };
}

function visit(value, context, state) {
  if (Array.isArray(value)) {
    value.forEach((item) => visit(item, context, state));
    return;
  }
  if (!isNode(value)) {
    return;
  }

  const fields = fieldsOf(value);

  if (value.type === 'Module') {
    visit(fields.body, context, state);
    return;
  }

  if (value.type === 'If' || value.type === 'While') {
    const statementContext = createStatementContext(value, context, state);
    const control = emitNode(value, statementContext, state);
    visit(fields.test, {
      ...statementContext, ownerId: control.occurrenceId, role: 'condition',
    }, state);
    visit(fields.body, bodyContext(statementContext, control.occurrenceId, 'body'), state);
    visit(fields.orelse, bodyContext(statementContext, control.occurrenceId, 'orelse'), state);
    return;
  }

  if (value.type === 'For') {
    const statementContext = createStatementContext(value, context, state);
    const control = emitNode(value, statementContext, state);
    recordAssigned(fields.target, state);
    visit(fields.iter, {
      ...statementContext, ownerId: control.occurrenceId, role: 'iterable',
    }, state);
    visit(fields.body, bodyContext(statementContext, control.occurrenceId, 'body'), state);
    visit(fields.orelse, bodyContext(statementContext, control.occurrenceId, 'orelse'), state);
    return;
  }

  if (value.type === 'FunctionDef') {
    const statementContext = createStatementContext(value, context, state);
    const definition = emitNode(value, statementContext, state);
    if (fields.name) {
      state.assigned.add(fields.name);
    }
    recordFunctionArguments(fields.args, state);
    visit(fields.body, bodyContext(statementContext, definition.occurrenceId, 'body'), state);
    return;
  }

  if (value.type === 'Return') {
    const statementContext = createStatementContext(value, context, state);
    emitNode(value, statementContext, state);
    visit(fields.value, {
      ...statementContext, ownerId: statementContext.occurrenceId, role: 'return',
    }, state);
    return;
  }

  if (value.type === 'Assign' || value.type === 'AnnAssign' || value.type === 'AugAssign') {
    visitAssignment(value, context, state);
    return;
  }

  if (value.type === 'Expr') {
    const statementContext = createStatementContext(value, context, state);
    emitNode(value, statementContext, state);
    visit(fields.value, {
      ...statementContext, ownerId: statementContext.occurrenceId, role: 'expression',
    }, state);
    return;
  }

  if (value.type === 'Compare') {
    visitComparison(value, context, state);
    return;
  }

  if (value.type === 'Call') {
    visitCall(value, context, state);
    return;
  }

  if (value.type === 'BinOp') {
    const operator = canonicalOperator(fields.op);
    if (operator) {
      emitFact({ type: 'operator', operator }, value, context, state);
    }
    visit(fields.left, context, state);
    visit(fields.right, context, state);
    return;
  }

  if (value.type === 'Name') {
    if (fields.id) {
      state.loaded.add(fields.id);
    }
    return;
  }

  if (value.type === 'Attribute') {
    visit(fields.value, context, state);
    return;
  }

  Object.values(fields).forEach((child) => visit(child, context, state));
}

function visitAssignment(statement, context, state) {
  const fields = fieldsOf(statement);
  const statementContext = createStatementContext(statement, context, state);
  const targets = statement.type === 'Assign' ? fields.targets || [] : [fields.target];
  const targetNames = targets.flatMap(assignmentTargetNames);
  targetNames.forEach((target) => state.assigned.add(target));
  emitNode(statement, statementContext, state);

  const constant = literalValue(fields.value);
  targetNames.forEach((target) => {
    emitFact(
      { type: 'assignment', target, ...(constant !== undefined ? { constant } : {}) },
      statement,
      statementContext,
      state,
    );
  });

  const target = targetNames[0] || '';
  if (statement.type === 'AugAssign') {
    const operator = canonicalOperator(fields.op);
    const augmentedOperator = operator ? `${operator}=` : '';
    if (augmentedOperator) {
      emitFact({ type: 'operator', operator: augmentedOperator }, statement, statementContext, state);
    }
    if (operator === '+') {
      const source = exactName(fields.value);
      emitFact({
        type: 'accumulation',
        target,
        sources: sourceNames(fields.value),
        ...(source ? { source } : {}),
        operator: '+=',
        form: 'augmented',
      }, statement, statementContext, state);
    }
  } else if (target) {
    const source = exactSelfAddSource(fields.value, target);
    if (source) {
      emitFact({
        type: 'accumulation',
        target,
        source,
        sources: sourceNames(fields.value),
        operator: '+',
        form: 'self_add',
      }, statement, statementContext, state);
    }
  }

  visit(fields.value, {
    ...statementContext,
    ownerId: statementContext.occurrenceId,
    ...(target ? { target } : {}),
  }, state);
}

function visitComparison(node, context, state) {
  const fields = fieldsOf(node);
  const values = [fields.left, ...(fields.comparators || [])];
  (fields.ops || []).forEach((operatorNode, index) => {
    let operator = canonicalOperator(operatorNode);
    if (!operator) {
      return;
    }
    const left = values[index];
    const right = values[index + 1];
    const leftName = nameOf(left);
    const rightName = nameOf(right);
    const leftIsConstant = left?.type === 'Constant';
    const rightIsConstant = right?.type === 'Constant';
    const target = leftName || rightName;
    let constant;
    if (leftIsConstant) {
      constant = literalValue(left);
    } else if (rightIsConstant) {
      constant = literalValue(right);
    }
    if (leftIsConstant && rightName) {
      operator = reversedComparisons[operator] || operator;
    }
    emitFact({
      type: 'comparison',
      operator,
      ...(target ? { target } : {}),
      ...(constant !== undefined ? { constant } : {}),
    }, node, { ...context, role: 'condition' }, state);
    emitFact({ type: 'operator', operator }, node, { ...context, role: 'condition' }, state);
  });
  values.forEach((item) => visit(item, context, state));
}

function visitCall(node, context, state) {
  const fields = fieldsOf(node);
  const callName = callNameOf(node);
  const literalParts = callName === 'print' ? printLiteralParts(fields.args || []) : [];
  emitFact({
    type: 'call',
    ...(callName ? { callName } : {}),
    ...(context.target ? { target: context.target } : {}),
    ...(literalParts.length ? { outputText: literalParts.join(' ') } : {}),
  }, node, context, state);
  literalParts.forEach((outputText) => emitFact({ type: 'output_text', outputText }, node, context, state));

  if (fields.func?.type === 'Attribute') {
    visit(fieldsOf(fields.func).value, context, state);
  }
  visit(fields.args, context, state);
  visit(fields.keywords, context, state);
}

function emitNode(node, context, state) {
  return emitFact({ type: 'ast_node', node: node.type }, node, context, state);
}

function emitFact(properties, node, context, state) {
  const occurrence = context.occurrenceId
    ? { id: context.occurrenceId, order: context.order }
    : occurrenceFor(node, state);
  const fact = {
    id: `fact-${state.nextId}`,
    occurrenceId: occurrence.id,
    order: occurrence.order,
    ...properties,
    ...sourceLocation(node),
    ...(context.role ? { role: context.role } : {}),
    ...(context.ownerId ? { ownerId: context.ownerId } : {}),
    parentId: context.parentId || '',
    ancestors: [...context.ancestors],
  };
  state.nextId += 1;
  state.facts.push(fact);
  return fact;
}

function bodyContext(context, ownerId, role) {
  return {
    ...context,
    ancestors: [...context.ancestors, ownerId],
    ownerId,
    parentId: ownerId,
    occurrenceId: '',
    order: 0,
    role,
  };
}

function createStatementContext(node, context, state) {
  const occurrence = occurrenceFor(node, state);
  return {
    ...context,
    occurrenceId: occurrence.id,
    order: occurrence.order,
    parentId: context.ownerId || '',
  };
}

function occurrenceFor(node, state) {
  if (state.occurrences.has(node)) {
    return state.occurrences.get(node);
  }
  const occurrence = {
    id: `occurrence-${state.nextOccurrenceId}`,
    order: state.nextOrder,
  };
  state.nextOccurrenceId += 1;
  state.nextOrder += 1;
  state.occurrences.set(node, occurrence);
  return occurrence;
}

function exactSelfAddSource(value, target) {
  const fields = fieldsOf(value);
  if (
    value?.type !== 'BinOp'
    || canonicalOperator(fields.op) !== '+'
    || nameOf(fields.left) !== target
  ) {
    return '';
  }
  return exactName(fields.right);
}

function exactName(value) {
  return value?.type === 'Name' ? nameOf(value) : '';
}

function sourceNames(value) {
  return [...new Set(collectNames(value))];
}

function assignmentTargetNames(target) {
  if (!isNode(target)) {
    return [];
  }
  if (target.type === 'Name') {
    return nameOf(target) ? [nameOf(target)] : [];
  }
  if (target.type === 'Tuple' || target.type === 'List') {
    return (fieldsOf(target).elts || []).flatMap(assignmentTargetNames);
  }
  if (target.type === 'Starred') {
    return assignmentTargetNames(fieldsOf(target).value);
  }
  return [];
}

function collectNames(value) {
  if (Array.isArray(value)) {
    return value.flatMap(collectNames);
  }
  if (!isNode(value)) {
    return [];
  }
  if (value.type === 'Name') {
    return nameOf(value) ? [nameOf(value)] : [];
  }
  return Object.values(fieldsOf(value)).flatMap(collectNames);
}

function recordAssigned(value, state) {
  collectNames(value).forEach((name) => state.assigned.add(name));
}

function recordFunctionArguments(argumentsNode, state) {
  const fields = fieldsOf(argumentsNode);
  ['posonlyargs', 'args', 'kwonlyargs'].forEach((key) => {
    (fields[key] || []).forEach((argument) => {
      const argumentName = fieldsOf(argument).arg;
      if (argumentName) {
        state.assigned.add(argumentName);
      }
    });
  });
  if (fields.vararg?.fields?.arg) {
    state.assigned.add(fields.vararg.fields.arg);
  }
  if (fields.kwarg?.fields?.arg) {
    state.assigned.add(fields.kwarg.fields.arg);
  }
}

function callNameOf(node) {
  const func = fieldsOf(node).func;
  if (func?.type === 'Name') {
    return nameOf(func);
  }
  if (func?.type === 'Attribute') {
    return fieldsOf(func).attr || '';
  }
  return '';
}

function printLiteralParts(args) {
  return args.flatMap((argument) => {
    const constant = literalValue(argument);
    if (constant !== undefined && ['string', 'number'].includes(typeof constant)) {
      return [String(constant)];
    }
    if (argument?.type === 'JoinedStr') {
      return (fieldsOf(argument).values || [])
        .map(literalValue)
        .filter((value) => value !== undefined)
        .map(String);
    }
    return [];
  });
}

function canonicalOperator(node) {
  return operators[node?.type] || '';
}

function literalValue(node) {
  return node?.type === 'Constant' ? fieldsOf(node).value : undefined;
}

function nameOf(node) {
  return node?.type === 'Name' ? fieldsOf(node).id || '' : '';
}

function sourceLocation(node) {
  return {
    ...(node?.lineno != null ? { line: node.lineno } : {}),
    ...(node?.endLineno != null ? { endLine: node.endLineno } : {}),
  };
}

function fieldsOf(node) {
  return node?.fields || {};
}

function isNode(value) {
  return Boolean(value && typeof value === 'object' && typeof value.type === 'string');
}
