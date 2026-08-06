const shapeFor = {
  start: (id, label) => `${id}(["${label}"])`,
  end: (id, label) => `${id}(["${label}"])`,
  input: (id, label) => `${id}[/"${label}"/]`,
  output: (id, label) => `${id}[/"${label}"/]`,
  decision: (id, label) => `${id}{"${label}"}`,
  process: (id, label) => `${id}["${label}"]`,
};

const operatorSymbols = {
  Add: '+',
  Sub: '-',
  Mult: '*',
  Div: '/',
  Mod: '%',
  Pow: '**',
  Eq: '==',
  NotEq: '!=',
  Lt: '<',
  LtE: '<=',
  Gt: '>',
  GtE: '>=',
  And: 'e',
  Or: 'ou',
  Not: 'não',
};

export function buildStudentFlow(tree) {
  const nodes = [];
  const edges = [];
  let nextId = 1;

  const addNode = (kind, label, source, evidence = []) => {
    const id = `S${nextId}`;
    nextId += 1;
    nodes.push({ id, label, kind, lines: sourceLines(source), evidence });
    return id;
  };
  const addEdge = (from, to, label = '') => edges.push({ from, to, label });

  const buildBlock = (statements = []) => {
    let entry = '';
    let exits = [];
    const terminations = [];

    for (const statement of statements) {
      const step = buildStatement(statement);
      if (!step) {
        continue;
      }

      if (!entry) {
        entry = step.entry;
      }
      exits.forEach(({ from, label }) => addEdge(from, step.entry, label));
      exits = step.exits;
      terminations.push(...step.terminations);
    }

    return { entry, exits, terminations };
  };

  const buildStatement = (statement) => {
    const type = statement?.type;
    const fields = fieldsOf(statement);

    if (['Assign', 'AnnAssign', 'AugAssign'].includes(type)) {
      return simpleStep(assignmentStep(statement), statement);
    }

    if (type === 'Expr') {
      return simpleStep(expressionStep(fields.value), statement);
    }

    if (type === 'Return') {
      const id = addNode('process', `Retornar ${expressionToLabel(fields.value) || 'valor'}`, statement, [
        { type: 'ast_node', node: 'Return' },
      ]);
      return { entry: id, exits: [], terminations: [id] };
    }

    if (type === 'FunctionDef') {
      const id = addNode('process', `Definir função ${fields.name || 'função'}`, statement, [
        { type: 'ast_node', node: 'FunctionDef' },
      ]);
      const body = buildBlock(fields.body || []);
      if (body.entry) {
        addEdge(id, body.entry);
      }
      return {
        entry: id,
        exits: body.entry ? body.exits : [{ from: id, label: '' }],
        terminations: body.terminations,
      };
    }

    if (type === 'If') {
      const decision = addNode(
        'decision',
        `Verificar se ${expressionToLabel(fields.test)}`,
        statement,
        conditionEvidence('If', fields.test),
      );
      const consequent = buildBlock(fields.body || []);
      const alternate = buildBlock(fields.orelse || []);

      const consequentExits = connectBranch(decision, consequent, 'Sim');
      const alternateExits = connectBranch(decision, alternate, 'Não');
      return {
        entry: decision,
        exits: [...consequentExits, ...alternateExits],
        terminations: [...consequent.terminations, ...alternate.terminations],
      };
    }

    if (type === 'For' || type === 'While') {
      const label = type === 'For'
        ? `Repetir para cada ${expressionToLabel(fields.target)} em ${expressionToLabel(fields.iter)}`
        : `Enquanto ${expressionToLabel(fields.test)}`;
      const decision = addNode(
        'decision',
        label,
        statement,
        conditionEvidence(type, fields.test),
      );
      const body = buildBlock(fields.body || []);

      if (body.entry) {
        addEdge(decision, body.entry, 'Sim');
        body.exits.forEach(({ from }) => addEdge(from, decision, 'Repetir'));
      } else {
        addEdge(decision, decision, 'Repetir');
      }

      return {
        entry: decision,
        exits: [{ from: decision, label: 'Não' }],
        terminations: body.terminations,
      };
    }

    return null;
  };

  const simpleStep = (step, source) => {
    if (!step) {
      return null;
    }
    const id = addNode(step.kind, step.label, source, step.evidence);
    return { entry: id, exits: [{ from: id, label: '' }], terminations: [] };
  };

  const connectBranch = (decision, branch, label) => {
    if (branch.entry) {
      addEdge(decision, branch.entry, label);
      return branch.exits;
    }
    return [{ from: decision, label }];
  };

  const start = addNode('start', 'Início');
  const program = buildBlock(fieldsOf(tree).body || []);
  const end = addNode('end', 'Fim');

  if (program.entry) {
    addEdge(start, program.entry);
    program.exits.forEach(({ from, label }) => addEdge(from, end, label));
    program.terminations.forEach((from) => addEdge(from, end));
  } else {
    addEdge(start, end);
  }

  return {
    mermaid: toMermaid(nodes, edges),
    nodes,
    edges,
    comparison: {
      matches: [],
      missingReferenceNodeIds: [],
      extraStudentNodeIds: [],
      pathDifferences: [],
      summary: '',
    },
  };
}

function assignmentStep(statement) {
  const fields = fieldsOf(statement);
  const target = assignmentTarget(statement);
  const callName = getCallName(fields.value);

  if (containsCall(fields.value, 'input')) {
    return {
      kind: 'input',
      label: `Ler entrada em ${target}`,
      evidence: [{ type: 'call', name: 'input' }, { type: 'assignment' }],
    };
  }

  const evidence = [{ type: 'assignment' }];
  if (statement.type === 'AugAssign') {
    evidence.push({ type: 'accumulation' });
  }
  if (callName) {
    evidence.push({ type: 'call', name: callName });
  }

  return {
    kind: 'process',
    label: statement.type === 'AugAssign' ? `Atualizar ${target}` : `Atribuir ${target}`,
    evidence,
  };
}

function expressionStep(value) {
  const callName = getCallName(value);
  if (!callName) {
    return null;
  }

  if (callName === 'print') {
    return {
      kind: 'output',
      label: 'Exibir saída',
      evidence: [{ type: 'call', name: 'print' }],
    };
  }

  if (callName === 'append') {
    return {
      kind: 'process',
      label: `Adicionar a ${expressionToLabel(fieldsOf(fieldsOf(value).func).value) || 'lista'}`,
      evidence: [{ type: 'call', name: 'append' }, { type: 'accumulation' }],
    };
  }

  return {
    kind: 'process',
    label: `Chamar ${callName}`,
    evidence: [{ type: 'call', name: callName }],
  };
}

function assignmentTarget(statement) {
  const fields = fieldsOf(statement);
  return expressionToLabel(statement?.type === 'Assign' ? fields.targets?.[0] : fields.target) || 'variável';
}

function getCallName(node) {
  if (node?.type !== 'Call') {
    return '';
  }

  const func = fieldsOf(node).func;
  if (func?.type === 'Name') {
    return fieldsOf(func).id || '';
  }
  if (func?.type === 'Attribute') {
    return fieldsOf(func).attr || '';
  }
  return '';
}

function containsCall(value, name) {
  if (Array.isArray(value)) {
    return value.some((item) => containsCall(item, name));
  }
  if (!value || typeof value !== 'object') {
    return false;
  }
  if (value.type === 'Call' && getCallName(value) === name) {
    return true;
  }
  return Object.values(fieldsOf(value)).some((child) => containsCall(child, name));
}

function expressionToLabel(node) {
  if (!node) {
    return '';
  }

  const fields = fieldsOf(node);
  if (node.type === 'Name') return fields.id || '';
  if (node.type === 'Constant') return String(fields.value ?? '');
  if (node.type === 'Attribute') return [expressionToLabel(fields.value), fields.attr].filter(Boolean).join('.');
  if (node.type === 'Call') {
    return `${expressionToLabel(fields.func)}(${(fields.args || []).map(expressionToLabel).join(', ')})`;
  }
  if (node.type === 'BinOp') {
    return `${expressionToLabel(fields.left)} ${operatorSymbol(fields.op)} ${expressionToLabel(fields.right)}`;
  }
  if (node.type === 'Compare') {
    return [
      expressionToLabel(fields.left),
      ...(fields.ops || []).map(operatorSymbol),
      ...(fields.comparators || []).map(expressionToLabel),
    ].join(' ');
  }
  if (node.type === 'BoolOp') return (fields.values || []).map(expressionToLabel).join(` ${operatorSymbol(fields.op)} `);
  if (node.type === 'UnaryOp') return `${operatorSymbol(fields.op)} ${expressionToLabel(fields.operand)}`;
  return node.type || '';
}

function operatorSymbol(node) {
  return operatorSymbols[node?.type] || node?.type || '';
}

function conditionEvidence(nodeType, test) {
  const operators = new Set();

  const visit = (current) => {
    if (!current || typeof current !== 'object') {
      return;
    }

    if (current.type === 'Compare') {
      (fieldsOf(current).ops || []).forEach((operator) => {
        const symbol = comparisonOperatorSymbol(operator);
        if (symbol) {
          operators.add(symbol);
        }
      });
    }

    Object.values(fieldsOf(current)).forEach((value) => {
      if (Array.isArray(value)) {
        value.forEach(visit);
      } else {
        visit(value);
      }
    });
  };

  visit(test);
  return [
    { type: 'ast_node', node: nodeType },
    ...[...operators].map((name) => ({ type: 'comparison', name })),
  ];
}

function comparisonOperatorSymbol(operator) {
  return {
    Eq: '==',
    NotEq: '!=',
    Lt: '<',
    LtE: '<=',
    Gt: '>',
    GtE: '>=',
  }[operator?.type] || '';
}

function fieldsOf(node) {
  return node?.fields || {};
}

function sourceLines(source) {
  if (!Number.isInteger(source?.lineno)) {
    return [];
  }

  const end = Number.isInteger(source.endLineno) ? source.endLineno : source.lineno;
  return Array.from({ length: Math.max(1, end - source.lineno + 1) }, (_, index) => source.lineno + index);
}

function toMermaid(nodes, edges) {
  const declarations = nodes.map(({ id, kind, label }) => shapeFor[kind](id, escapeMermaidLabel(label)));
  const connections = edges.map(({ from, to, label }) => (label
    ? `${from} -->|${escapeMermaidLabel(label)}| ${to}`
    : `${from} --> ${to}`));
  return ['flowchart TD', ...declarations, ...connections].join('\n');
}

function escapeMermaidLabel(value) {
  return String(value)
    .replaceAll('&', '&amp;')
    .replaceAll('"', '&quot;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('\n', '<br/>');
}
