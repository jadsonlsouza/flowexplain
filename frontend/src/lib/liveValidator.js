const evidenceConfig = {
  call: { featureKey: 'calls', itemKey: 'name' },
  ast_node: { featureKey: 'astNodes', itemKey: 'node' },
  operator: { featureKey: 'operators', itemKey: 'name' },
  comparison: { featureKey: 'comparisons', itemKey: 'name' },
};

export function matchesRubric(rubric = {}, features = {}) {
  const evidence = rubric.acceptedEvidence || [];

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

    return (features[config.featureKey] || []).includes(item[config.itemKey]);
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

  return {
    completedBlockIds,
    completedNodeIds: completedBlocks.map((block) => block.mermaidNodeId).filter(Boolean),
    pendingBlockIds: blocks
      .filter((block) => !completedBlockIds.includes(block.id))
      .map((block) => block.id),
    error: '',
  };
}
