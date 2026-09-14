import { matchStructuralBlocks } from './structuralMatcher.js';
import { extractAstFacts } from './astFacts.js';

export function evaluateBlocks(blocks = [], analysis = {}) {
  if (!analysis?.syntaxOk) {
    return {
      completedBlockIds: [],
      completedNodeIds: [],
      partialBlockIds: [],
      partialNodeIds: [],
      pendingBlockIds: blocks.map((block) => block.id),
      error: analysis?.error || '',
    };
  }

  const { matchedBlockIds, partialBlockIds } = matchStructuralBlocks(blocks, analysis.facts);
  const completedBlockIdSet = new Set(matchedBlockIds);
  const partialBlockIdSet = new Set(partialBlockIds);
  const completedBlocks = blocks.filter((block) => completedBlockIdSet.has(block.id));
  const partialBlocks = blocks.filter((block) => (
    partialBlockIdSet.has(block.id) && !completedBlockIdSet.has(block.id)
  ));

  return {
    completedBlockIds: matchedBlockIds,
    completedNodeIds: completedBlocks.map((block) => block.mermaidNodeId).filter(Boolean),
    partialBlockIds: partialBlocks.map((block) => block.id),
    partialNodeIds: partialBlocks.map((block) => block.mermaidNodeId).filter(Boolean),
    pendingBlockIds: blocks
      .filter((block) => !completedBlockIdSet.has(block.id))
      .map((block) => block.id),
    error: '',
  };
}

export function validateReferenceCandidate(blocks = [], parsedReference = {}) {
  if (!parsedReference?.syntaxOk) {
    return {
      valid: false,
      failures: [{ id: '', label: 'Gabarito', reason: parsedReference?.error || 'invalid reference syntax' }],
    };
  }
  const facts = extractAstFacts(parsedReference.tree).facts;
  const result = matchStructuralBlocks(blocks, facts);
  const matched = new Set(result.matchedBlockIds);
  const failures = blocks
    .filter((block) => !matched.has(block.id))
    .map((block) => ({ id: block.id, label: block.label, reason: result.failures[block.id] }));
  return { valid: failures.length === 0, failures };
}
