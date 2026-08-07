import { matchStructuralBlocks } from './structuralMatcher.js';

export function evaluateBlocks(blocks = [], analysis = {}) {
  if (!analysis?.syntaxOk) {
    return {
      completedBlockIds: [],
      completedNodeIds: [],
      pendingBlockIds: blocks.map((block) => block.id),
      error: analysis?.error || '',
    };
  }

  const { matchedBlockIds } = matchStructuralBlocks(blocks, analysis.facts);
  const completedBlockIdSet = new Set(matchedBlockIds);
  const completedBlocks = blocks.filter((block) => completedBlockIdSet.has(block.id));

  return {
    completedBlockIds: matchedBlockIds,
    completedNodeIds: completedBlocks.map((block) => block.mermaidNodeId).filter(Boolean),
    pendingBlockIds: blocks
      .filter((block) => !completedBlockIdSet.has(block.id))
      .map((block) => block.id),
    error: '',
  };
}
