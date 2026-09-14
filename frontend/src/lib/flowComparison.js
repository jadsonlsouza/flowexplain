const terminalKinds = new Set(['start', 'end']);

const compatibleKinds = {
  condition: 'decision',
  decision: 'decision',
  function: 'process',
  loop: 'decision',
};

export function compareStudentFlow(studentFlow = {}, referenceBlocks = [], referenceMermaid = '') {
  const studentNodes = Array.isArray(studentFlow?.nodes)
    ? studentFlow.nodes.filter((node) => !terminalKinds.has(normalizeKind(node?.kind)))
    : [];
  const blocks = Array.isArray(referenceBlocks)
    ? referenceBlocks.filter((block) => String(block?.mermaidNodeId || '').trim())
    : [];
  const usedStudentNodeIds = new Set();
  const matches = [];

  blocks.forEach((block, referenceIndex) => {
    const candidate = studentNodes
      .map((node, studentIndex) => ({ node, studentIndex }))
      .filter(({ node }) => !usedStudentNodeIds.has(node.id))
      .filter(({ node }) => matchingEvidenceCount(node, block) > 0)
      .filter(({ node }) => outputIdentityIsCompatible(node, block, blocks))
      .sort((left, right) => compareCandidates(left, right, block, referenceIndex))[0];

    if (!candidate) {
      return;
    }

    usedStudentNodeIds.add(candidate.node.id);
    matches.push({
      studentNodeId: candidate.node.id,
      referenceNodeId: block.mermaidNodeId,
      reason: 'Evidência exata correspondente',
    });
  });

  const matchedReferenceNodeIds = new Set(matches.map(({ referenceNodeId }) => referenceNodeId));
  const missingReferenceNodeIds = blocks
    .map(({ mermaidNodeId }) => mermaidNodeId)
    .filter((nodeId) => !matchedReferenceNodeIds.has(nodeId));
  const extraStudentNodeIds = studentNodes
    .map(({ id }) => id)
    .filter((nodeId) => !usedStudentNodeIds.has(nodeId));
  const pathDifferences = [
    ...findOrderDifferences(matches, studentNodes),
    ...findDecisionPathDifferences(matches, blocks, studentNodes, studentFlow?.edges),
    ...findMatchedEdgeDifferences(matches, blocks, studentFlow?.edges, referenceMermaid),
  ];

  return {
    matches,
    missingReferenceNodeIds,
    extraStudentNodeIds,
    pathDifferences,
    summary: comparisonSummary(matches.length, missingReferenceNodeIds.length, extraStudentNodeIds.length, pathDifferences.length),
  };
}

function compareCandidates(left, right, block, referenceIndex) {
  const scoreDifference = candidateScore(right, block, referenceIndex) - candidateScore(left, block, referenceIndex);
  if (scoreDifference !== 0) {
    return scoreDifference;
  }
  return left.studentIndex - right.studentIndex;
}

function candidateScore(candidate, block, referenceIndex) {
  const kindScore = kindsMatch(candidate.node.kind, block.kind) ? 100 : 0;
  const labelScore = sharedLabelTokens(candidate.node.label, block.label) * 10;
  const outputScore = outputIdentityScore(candidate.node, block);
  const orderScore = Math.max(0, 9 - Math.abs(candidate.studentIndex - referenceIndex));
  return kindScore + labelScore + outputScore + orderScore;
}

function outputIdentityScore(node, block) {
  const identities = outputIdentities(node);
  const blockLabel = normalizeText(block?.label);
  return identities.some((identity) => blockLabel.includes(identity)) ? 80 : 0;
}

function outputIdentityIsCompatible(node, block, blocks) {
  const identities = outputIdentities(node);
  const discriminator = distinguishableOutputTokens(block, blocks);

  if (identities.length === 0) {
    return true;
  }

  if (discriminator.length > 0) {
    return identities.some((identity) => identityContainsTokens(identity, discriminator));
  }

  const concreteSiblingTokens = blocks
    .filter((candidate) => candidate !== block && normalizeKind(candidate?.kind) === 'output')
    .map((candidate) => outputDiscriminatorTokens(candidate))
    .filter((tokens) => tokens.length > 0);
  return !identities.some((identity) => concreteSiblingTokens
    .some((tokens) => identityContainsTokens(identity, tokens)));
}

function identityContainsTokens(identity, expectedTokens) {
  const identityTokens = new Set(labelTokens(identity));
  return expectedTokens.every((token) => identityTokens.has(token));
}

function outputIdentities(node) {
  return (Array.isArray(node?.evidence) ? node.evidence : [])
    .filter((item) => item?.type === 'output_text')
    .map((item) => normalizeText(item.value).trim())
    .filter(Boolean);
}

function distinguishableOutputTokens(block, blocks) {
  if (normalizeKind(block?.kind) !== 'output') {
    return [];
  }
  return outputDiscriminatorTokens(block);
}

const genericOutputTokens = new Set([
  'apresentar', 'apresente', 'como', 'da', 'das', 'de', 'do', 'dos', 'escrever', 'escreva',
  'exiba', 'exibir', 'imprima', 'imprimir', 'informar', 'informe', 'mensagem', 'mostrar', 'mostre',
  'na', 'no', 'para', 'resultado', 'saida', 'status', 'texto', 'um', 'uma', 'valor',
]);

function outputDiscriminatorTokens(block) {
  return labelTokens(block?.label).filter((token) => !genericOutputTokens.has(token));
}

function matchingEvidenceCount(node, block) {
  const nodeEvidence = Array.isArray(node?.evidence) ? node.evidence : [];
  const acceptedEvidence = Array.isArray(block?.rubric?.acceptedEvidence)
    ? block.rubric.acceptedEvidence
    : [];

  return acceptedEvidence.filter((referenceEvidence) => nodeEvidence
    .some((studentEvidence) => evidenceIsExactMatch(studentEvidence, referenceEvidence))).length;
}

function evidenceIsExactMatch(studentEvidence, referenceEvidence) {
  return stableValue(studentEvidence) === stableValue(referenceEvidence);
}

function stableValue(value) {
  if (!value || typeof value !== 'object' || Array.isArray(value)) {
    return JSON.stringify(value);
  }
  return JSON.stringify(Object.keys(value).sort().map((key) => [key, stableValue(value[key])]));
}

function kindsMatch(studentKind, referenceKind) {
  return normalizeKind(studentKind) === normalizeKind(referenceKind);
}

function normalizeKind(kind) {
  const normalized = String(kind || '').trim().toLowerCase();
  return compatibleKinds[normalized] || normalized;
}

function sharedLabelTokens(firstLabel, secondLabel) {
  const firstTokens = new Set(labelTokens(firstLabel));
  return labelTokens(secondLabel).filter((token) => firstTokens.has(token)).length;
}

function labelTokens(value) {
  return normalizeText(value).split(/[^a-z0-9]+/).filter((token) => token.length > 1);
}

function normalizeText(value) {
  return String(value || '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

function findOrderDifferences(matches, studentNodes) {
  const studentIndexById = new Map(studentNodes.map(({ id }, index) => [id, index]));
  const differences = [];

  for (let earlierIndex = 0; earlierIndex < matches.length; earlierIndex += 1) {
    for (let laterIndex = earlierIndex + 1; laterIndex < matches.length; laterIndex += 1) {
      const earlier = matches[earlierIndex];
      const later = matches[laterIndex];
      if (studentIndexById.get(earlier.studentNodeId) > studentIndexById.get(later.studentNodeId)) {
        differences.push({
          type: 'order',
          earlierReferenceNodeId: earlier.referenceNodeId,
          earlierStudentNodeId: earlier.studentNodeId,
          laterReferenceNodeId: later.referenceNodeId,
          laterStudentNodeId: later.studentNodeId,
        });
      }
    }
  }

  return differences;
}

function findDecisionPathDifferences(matches, blocks, studentNodes, edges) {
  const blockByNodeId = new Map(blocks.map((block) => [block.mermaidNodeId, block]));
  const nodeById = new Map(studentNodes.map((node) => [node.id, node]));
  const allEdges = Array.isArray(edges) ? edges : [];

  return matches.flatMap((match) => {
    const studentNode = nodeById.get(match.studentNodeId);
    const block = blockByNodeId.get(match.referenceNodeId);
    if (!studentNode || !block || !kindsMatch(studentNode.kind, block.kind) || normalizeKind(studentNode.kind) !== 'decision') {
      return [];
    }

    const labels = new Set(allEdges
      .filter((edge) => edge?.from === studentNode.id)
      .map((edge) => normalizeText(edge.label)));
    const missingLabels = ['Sim', 'Não'].filter((label) => !labels.has(normalizeText(label)));

    return missingLabels.length === 0 ? [] : [{
      type: 'decision-path',
      studentNodeId: studentNode.id,
      referenceNodeId: block.mermaidNodeId,
      missingLabels,
    }];
  });
}

function findMatchedEdgeDifferences(matches, blocks, studentEdges, referenceMermaid) {
  if (!String(referenceMermaid || '').trim()) {
    return [];
  }

  const blockIds = new Set(blocks.map(({ mermaidNodeId }) => mermaidNodeId));
  const studentIdByReferenceId = new Map(matches.map((match) => [
    match.referenceNodeId,
    match.studentNodeId,
  ]));
  const normalizedStudentEdges = (Array.isArray(studentEdges) ? studentEdges : []).map(normalizeEdge);

  return parseMermaidEdges(referenceMermaid)
    .filter((edge) => blockIds.has(edge.from) && blockIds.has(edge.to))
    .filter((edge) => studentIdByReferenceId.has(edge.from) && studentIdByReferenceId.has(edge.to))
    .filter((edge) => {
      const expectedFrom = studentIdByReferenceId.get(edge.from);
      const expectedTo = studentIdByReferenceId.get(edge.to);
      return !normalizedStudentEdges.some((studentEdge) => (
        studentEdge.from === expectedFrom
        && studentEdge.to === expectedTo
        && studentEdge.normalizedLabel === normalizeText(edge.label)
      ));
    })
    .map((edge) => ({
      type: 'edge',
      label: edge.label,
      referenceFrom: edge.from,
      referenceTo: edge.to,
      studentFrom: studentIdByReferenceId.get(edge.from),
      studentTo: studentIdByReferenceId.get(edge.to),
    }));
}

function normalizeEdge(edge) {
  return {
    from: String(edge?.from || ''),
    to: String(edge?.to || ''),
    normalizedLabel: normalizeText(edge?.label),
  };
}

function parseMermaidEdges(mermaid) {
  const nodeShape = String.raw`(?:\s*(?:\(\[.*?\]\)|\[\/.*?\/\]|\[.*?\]|\{.*?\}|\(.*?\)))?`;
  const pattern = new RegExp(
    String.raw`^\s*([A-Za-z][\w-]*)${nodeShape}\s*(?:--\s*"([^"]*)"\s*-->|-->\|([^|]*)\||-->)\s*([A-Za-z][\w-]*)${nodeShape}\s*$`,
  );

  return String(mermaid || '').split('\n').flatMap((line) => {
    const match = line.match(pattern);
    return match ? [{
      from: match[1],
      to: match[4],
      label: match[2] ?? match[3] ?? '',
    }] : [];
  });
}

function comparisonSummary(matches, missing, extras, pathDifferences) {
  return `${countPhrase(matches, 'correspondência')}, ${countPhrase(missing, 'etapa')} ${missing === 1 ? 'ausente' : 'ausentes'}, ${countPhrase(extras, 'etapa')} ${extras === 1 ? 'extra' : 'extras'} e ${countPhrase(pathDifferences, 'diferença')} de caminho.`;
}

function countPhrase(count, singular) {
  return `${count} ${count === 1 ? singular : `${singular}s`}`;
}
