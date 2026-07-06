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

export function matchesRubric(rubric = {}, features = {}) {
  const evidence = Array.isArray(rubric?.acceptedEvidence) ? rubric.acceptedEvidence : [];

  if (evidence.length === 0) {
    return false;
  }

  return evidence.some((item) => {
    if (item.type === 'assignment') {
      return (features.assignments || 0) > 0;
    }

    const config = evidenceConfig[item.type];
    if (!config) {
      return false;
    }

    const featureValues = features[config.featureKey] || [];
    const expectedValue = item[config.itemKey];

    if (item.type === 'comparison') {
      return featureValues.includes(expectedValue)
        || featureValues.includes(comparisonAliases[expectedValue]);
    }

    return featureValues.includes(expectedValue);
  });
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

  const completedBlocks = blocks.filter((block) => matchesRubric(block.rubric, features));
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
