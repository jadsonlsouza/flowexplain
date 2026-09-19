const SHAPES = {
  terminal: (id, label) => `${id}(["${label}"])`,
  input_output: (id, label) => `${id}[/"${label}"/]`,
  process: (id, label) => `${id}["${label}"]`,
  decision: (id, label) => `${id}{"${label}"}`,
};
const MERMAID_NODE_ID = /^[A-Za-z][A-Za-z0-9_-]{0,79}$/;

function cleanLabel(value) {
  return String(value ?? '')
    .replace(/\s+/g, ' ')
    .trim()
    .replace(/\\/g, '/')
    .replace(/"/g, "'")
    .replace(/-->/g, '-\\->');
}

export function graphToMermaid(graph) {
  const nodes = Array.isArray(graph?.nodes) ? graph.nodes : [];
  const edges = Array.isArray(graph?.edges) ? graph.edges : [];
  const lines = ['flowchart TD'];
  const emittedNodeIds = new Set();

  for (const node of nodes) {
    if (!node?.id || !MERMAID_NODE_ID.test(node.id) || emittedNodeIds.has(node.id) || !SHAPES[node.kind]) continue;
    emittedNodeIds.add(node.id);
    lines.push(SHAPES[node.kind](node.id, cleanLabel(node.label)));
  }
  for (const edge of edges) {
    if (!edge?.source || !edge?.target || !emittedNodeIds.has(edge.source) || !emittedNodeIds.has(edge.target)) continue;
    const label = cleanLabel(edge.label);
    lines.push(label
      ? `${edge.source} -- "${label}" --> ${edge.target}`
      : `${edge.source} --> ${edge.target}`);
  }
  return lines.join('\n');
}
