const featureKeysByEvidenceType = {
  call: 'calls',
  ast_node: 'astNodes',
  operator: 'operators',
  comparison: 'comparisons',
  assignment: 'assignments',
};

export function matchesRubric(rubric = {}, features = {}) {
  const evidence = rubric.acceptedEvidence || [];

  if (evidence.length === 0) {
    return false;
  }

  return evidence.some((item) => {
    const featureKey = featureKeysByEvidenceType[item.type];
    if (!featureKey) {
      return false;
    }

    return (features[featureKey] || []).includes(item.value);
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
