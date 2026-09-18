const SHAPES = {
  terminal: (id, label) => `${id}(["${label}"])`,
  input_output: (id, label) => `${id}[/"${label}"/]`,
  process: (id, label) => `${id}["${label}"]`,
  decision: (id, label) => `${id}{"${label}"}`,
};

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
  const nodeIds = new Set(nodes.map((node) => node?.id));
  const edges = Array.isArray(graph?.edges) ? graph.edges : [];
  const lines = ['flowchart TD'];

  for (const node of nodes) {
    if (!node?.id || !SHAPES[node.kind]) continue;
    lines.push(SHAPES[node.kind](node.id, cleanLabel(node.label)));
  }
  for (const edge of edges) {
    if (!edge?.source || !edge?.target || !nodeIds.has(edge.source) || !nodeIds.has(edge.target)) continue;
    const label = cleanLabel(edge.label);
    lines.push(label
      ? `${edge.source} -- "${label}" --> ${edge.target}`
      : `${edge.source} --> ${edge.target}`);
  }
  return lines.join('\n');
}
