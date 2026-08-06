const evidenceConfig = {
  call: { featureKey: 'calls', itemKey: 'name' },
  ast_node: { featureKey: 'astNodes', itemKey: 'node' },
  operator: { featureKey: 'operators', itemKey: 'name' },
  comparison: { featureKey: 'comparisons', itemKey: 'name' },
};

const comparisonAliases = {
  '<': 'Lt',
  '<=': 'LtE',
  '>': 'Gt',
  '>=': 'GtE',
  '==': 'Eq',
  '!=': 'NotEq',
};

const comparisonEquivalents = {
  '==': ['!=', 'NotEq'],
  Eq: ['!=', 'NotEq'],
  '!=': ['==', 'Eq'],
  NotEq: ['==', 'Eq'],
};

export function matchesRubric(rubric = {}, features = {}) {
  const evidence = Array.isArray(rubric?.acceptedEvidence) ? rubric.acceptedEvidence : [];

  if (evidence.length === 0) {
    return false;
  }

  return evidence.some((item) => {
    if (item.type === 'assignment') {
      return (features.assignments || 0) > 0;
    }

    if (item.type === 'accumulation') {
      return (Array.isArray(features.accumulations) && features.accumulations.length > 0)
        || (features.calls || []).includes('append');
    }

    const config = evidenceConfig[item.type];
    if (!config) {
      return false;
    }

    const featureValues = features[config.featureKey] || [];
    const expectedValue = item[config.itemKey];

    if (item.type === 'operator') {
      return operatorMatches(expectedValue, featureValues, features);
    }

    if (item.type === 'comparison') {
      return featureValues.includes(expectedValue)
        || featureValues.includes(comparisonAliases[expectedValue])
        || (comparisonEquivalents[expectedValue] || []).some((value) => featureValues.includes(value));
    }

    return featureValues.includes(expectedValue);
  });
}

function operatorMatches(expectedValue, featureValues, features) {
  if (featureValues.includes(expectedValue)) {
    return true;
  }

  const accumulations = Array.isArray(features.accumulations) ? features.accumulations : [];
  if (expectedValue === '+=') {
    return accumulations.length > 0
      && (featureValues.includes('+') || featureValues.includes('Add'));
  }

  return false;
}

export function evaluateBlocks(blocks = [], features = {}) {
  if (!features?.syntaxOk) {
    return {
      completedBlockIds: [],
      completedNodeIds: [],
      pendingBlockIds: blocks.map((block) => block.id),
      error: features?.error || '',
    };
  }

  const evidenceBudget = createEvidenceBudget(features);
  const completedBlocks = blocks.filter((block) => matchesBlock(block, features, evidenceBudget));
  const completedBlockIds = completedBlocks.map((block) => block.id);
  const completedBlockIdSet = new Set(completedBlockIds);

  return {
    completedBlockIds,
    completedNodeIds: completedBlocks.map((block) => block.mermaidNodeId).filter(Boolean),
    pendingBlockIds: blocks
      .filter((block) => !completedBlockIdSet.has(block.id))
      .map((block) => block.id),
    error: '',
  };
}

function matchesBlock(block, features, evidenceBudget) {
  if (labelMentionsUnresolvedName(block.label, features.unresolvedNames)) {
    return false;
  }

  const kind = String(block.kind || '').toLowerCase();

  if (kind === 'output' && hasQuotedText(block.label) && Array.isArray(features.printStrings)) {
    return consumeQuotedPrint(block.label, evidenceBudget);
  }

  if (
    kind === 'condition'
    && Array.isArray(features.comparisonConstants)
    && !labelConstantsArePresent(block.label, evidenceBudget)
  ) {
    return false;
  }

  return consumeRubricEvidence(block.rubric, evidenceBudget, features);
}

function consumeRubricEvidence(rubric, evidenceBudget, features) {
  const evidence = Array.isArray(rubric?.acceptedEvidence) ? rubric.acceptedEvidence : [];
  return evidence.some((item) => consumeEvidenceItem(item, evidenceBudget, features));
}

function consumeEvidenceItem(item, evidenceBudget, features) {
  if (item.type === 'assignment') {
    return (features.assignments || 0) > 0;
  }

  if (item.type === 'accumulation') {
    return consumeAny(evidenceBudget.accumulations) || consumeCount(evidenceBudget.calls, 'append');
  }

  if (item.type === 'call') {
    return consumeCount(evidenceBudget.calls, item.name);
  }

  if (item.type === 'ast_node') {
    return consumeCount(evidenceBudget.astNodes, item.node);
  }

  if (item.type === 'operator') {
    return consumeOperatorEvidence(item.name, evidenceBudget);
  }

  if (item.type === 'comparison') {
    return comparisonKeys(item.name).some((key) => consumeCount(evidenceBudget.comparisons, key));
  }

  return false;
}

function consumeOperatorEvidence(expectedValue, evidenceBudget) {
  if (consumeCount(evidenceBudget.operators, expectedValue)) {
    return true;
  }

  if (
    expectedValue === '+='
    && hasAny(evidenceBudget.accumulations)
    && (hasCount(evidenceBudget.operators, '+') || hasCount(evidenceBudget.operators, 'Add'))
  ) {
    consumeAny(evidenceBudget.accumulations);
    if (!consumeCount(evidenceBudget.operators, '+')) {
      consumeCount(evidenceBudget.operators, 'Add');
    }
    return true;
  }

  return false;
}

function comparisonKeys(expectedValue) {
  return [
    expectedValue,
    comparisonAliases[expectedValue],
    ...(comparisonEquivalents[expectedValue] || []),
  ].filter(Boolean);
}

function createEvidenceBudget(features) {
  return {
    calls: toCountMap(features.callCounts, features.calls),
    astNodes: toCountMap(features.astNodeCounts, features.astNodes),
    operators: toCountMap(features.operatorCounts, features.operators),
    comparisons: toCountMap(features.comparisonCounts, features.comparisons),
    accumulations: toCountMap(features.accumulationCounts, features.accumulations),
    comparisonConstants: toCountMap(
      features.comparisonConstantCounts,
      (features.comparisonConstants || []).map(normalizeToken),
    ),
    printStrings: toCountMap(
      features.printStringCounts,
      (features.printStrings || []).map(normalizeToken),
    ),
  };
}

function toCountMap(counts = {}, values = []) {
  const map = new Map();
  const hasExplicitCounts = counts
    && typeof counts === 'object'
    && !Array.isArray(counts)
    && Object.keys(counts).length > 0;

  if (hasExplicitCounts) {
    Object.entries(counts).forEach(([key, value]) => {
      const numericValue = Number(value);
      if (numericValue > 0) {
        map.set(String(key), numericValue);
      }
    });
    return map;
  }

  values.forEach((value) => {
    const key = String(value);
    map.set(key, (map.get(key) || 0) + 1);
  });
  return map;
}

function hasCount(map, key) {
  return (map.get(String(key)) || 0) > 0;
}

function consumeCount(map, key) {
  const normalizedKey = String(key);
  const current = map.get(normalizedKey) || 0;
  if (current <= 0) {
    return false;
  }
  map.set(normalizedKey, current - 1);
  return true;
}

function hasAny(map) {
  return [...map.values()].some((count) => count > 0);
}

function consumeAny(map) {
  const key = [...map.entries()].find(([, count]) => count > 0)?.[0];
  return key ? consumeCount(map, key) : false;
}

function hasQuotedText(label) {
  return extractQuotedText(label).length > 0;
}

function consumeQuotedPrint(label, evidenceBudget) {
  return extractQuotedText(label)
    .map(normalizeToken)
    .some((text) => consumeCount(evidenceBudget.printStrings, text));
}

function labelConstantsArePresent(label, evidenceBudget) {
  const constants = extractLabelConstants(label);
  return constants.length === 0
    || constants.every((constant) => hasCount(evidenceBudget.comparisonConstants, constant));
}

function extractLabelConstants(label) {
  const text = String(label || '');
  const numbers = text.match(/\b\d+(?:[,.]\d+)?\b/g) || [];
  return [...numbers, ...extractQuotedText(text)].map(normalizeToken);
}

function extractQuotedText(label) {
  const text = String(label || '');
  const matches = [...text.matchAll(/["'“”‘’]([^"'“”‘’]+)["'“”‘’]/g)];
  return matches.map((match) => match[1].trim()).filter(Boolean);
}

function labelMentionsUnresolvedName(label, unresolvedNames = []) {
  if (!Array.isArray(unresolvedNames) || unresolvedNames.length === 0) {
    return false;
  }

  const normalizedLabel = normalizeToken(label);
  return unresolvedNames
    .map(normalizeToken)
    .filter((name) => name.length > 2)
    .some((name) => new RegExp(`\\b${escapeRegExp(name)}\\b`).test(normalizedLabel));
}

function normalizeToken(value) {
  return String(value ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .trim()
    .toLowerCase();
}

function escapeRegExp(value) {
  return String(value).replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}
