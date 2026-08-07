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

export function extractAstFacts(tree) {
  const state = { nextId: 1, facts: [], assigned: new Set(), loaded: new Set() };
  visit(tree, { ancestors: [], ownerId: '', role: 'module' }, state);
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
    const control = emitNode(value, context, state);
    visit(fields.test, { ...context, ownerId: control.id, role: 'condition' }, state);
    visit(fields.body, bodyContext(context, control.id, 'body'), state);
    visit(fields.orelse, bodyContext(context, control.id, 'orelse'), state);
    return;
  }

  if (value.type === 'For') {
    const control = emitNode(value, context, state);
    recordAssigned(fields.target, state);
    visit(fields.iter, { ...context, ownerId: control.id, role: 'iterable' }, state);
    visit(fields.body, bodyContext(context, control.id, 'body'), state);
    visit(fields.orelse, bodyContext(context, control.id, 'orelse'), state);
    return;
  }

  if (value.type === 'FunctionDef') {
    const definition = emitNode(value, context, state);
    if (fields.name) {
      state.assigned.add(fields.name);
    }
    recordFunctionArguments(fields.args, state);
    visit(fields.body, bodyContext(context, definition.id, 'body'), state);
    return;
  }

  if (value.type === 'Return') {
    emitNode(value, context, state);
    visit(fields.value, { ...context, role: 'return' }, state);
    return;
  }

  if (value.type === 'Assign' || value.type === 'AnnAssign' || value.type === 'AugAssign') {
    visitAssignment(value, context, state);
    return;
  }

  if (value.type === 'Expr') {
    emitNode(value, context, state);
    visit(fields.value, { ...context, role: 'expression' }, state);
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
  const targets = statement.type === 'Assign' ? fields.targets || [] : [fields.target];
  const targetNames = targets.flatMap(assignmentTargetNames);
  targetNames.forEach((target) => state.assigned.add(target));
  emitNode(statement, context, state);

  const constant = literalValue(fields.value);
  targetNames.forEach((target) => {
    emitFact({ type: 'assignment', target, ...(constant !== undefined ? { constant } : {}) }, statement, context, state);
  });

  const target = targetNames[0] || '';
  if (statement.type === 'AugAssign') {
    const operator = canonicalOperator(fields.op);
    const augmentedOperator = operator ? `${operator}=` : '';
    if (augmentedOperator) {
      emitFact({ type: 'operator', operator: augmentedOperator }, statement, context, state);
      emitFact({
        type: 'accumulation',
        target,
        sources: sourceNames(fields.value),
        operator: augmentedOperator,
        form: 'augmented',
      }, statement, context, state);
    }
  } else if (target && isSelfReferentialBinaryAssignment(fields.value, target)) {
    const operator = canonicalOperator(fieldsOf(fields.value).op);
    if (operator) {
      emitFact({ type: 'operator', operator }, fields.value, context, state);
      emitFact({
        type: 'accumulation',
        target,
        sources: sourceNames(fields.value),
        operator,
        form: 'self_add',
      }, statement, context, state);
    }
  }

  visit(fields.value, target ? { ...context, target } : context, state);
}

function visitComparison(node, context, state) {
  const fields = fieldsOf(node);
  const values = [fields.left, ...(fields.comparators || [])];
  (fields.ops || []).forEach((operatorNode, index) => {
    const operator = canonicalOperator(operatorNode);
    if (!operator) {
      return;
    }
    const left = values[index];
    const right = values[index + 1];
    const target = nameOf(left) || nameOf(right);
    const constant = literalValue(left) ?? literalValue(right);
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
  const fact = {
    id: `fact-${state.nextId}`,
    ...properties,
    ...sourceLocation(node),
    ...(context.role ? { role: context.role } : {}),
    ...(context.ownerId ? { ownerId: context.ownerId } : {}),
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
    role,
  };
}

function isSelfReferentialBinaryAssignment(value, target) {
  const fields = fieldsOf(value);
  return value?.type === 'BinOp' && nameOf(fields.left) === target && Boolean(canonicalOperator(fields.op));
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
