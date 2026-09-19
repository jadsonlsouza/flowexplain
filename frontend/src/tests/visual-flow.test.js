import { describe, expect, it } from 'vitest';
import { graphToMermaid } from '../lib/visualFlow.js';

const graph = () => ({
  nodes: [
    { id: 'n1', kind: 'terminal', label: 'Início', x: 10, y: 20 },
    { id: 'n2', kind: 'input_output', label: 'Ler valor', x: 10, y: 120 },
    { id: 'n3', kind: 'process', label: 'Somar valor', x: 10, y: 220 },
    { id: 'n4', kind: 'decision', label: 'Valor é válido?', x: 10, y: 320 },
    { id: 'n5', kind: 'terminal', label: 'Fim', x: 10, y: 420 },
  ],
  edges: [
    { id: 'e1', source: 'n1', target: 'n2', label: '' },
    { id: 'e2', source: 'n2', target: 'n3', label: '' },
    { id: 'e3', source: 'n3', target: 'n4', label: '' },
    { id: 'e4', source: 'n4', target: 'n5', label: 'Sim' },
  ],
});

describe('graphToMermaid', () => {
  it('renders every visual block type and every connection in a stable Mermaid document', () => {
    expect(graphToMermaid(graph())).toBe([
      'flowchart TD',
      'n1(["Início"])',
      'n2[/"Ler valor"/]',
      'n3["Somar valor"]',
      'n4{"Valor é válido?"}',
      'n5(["Fim"])',
      'n1 --> n2',
      'n2 --> n3',
      'n3 --> n4',
      'n4 -- "Sim" --> n5',
    ].join('\n'));
  });

  it('keeps untrusted node and edge text inside one Mermaid label', () => {
    const value = graph();
    value.nodes[2].label = 'Calcular "total"\nseguinte';
    value.edges[3].label = 'Sim --> n1';

    const mermaid = graphToMermaid(value);

    expect(mermaid).toContain("n3[\"Calcular 'total' seguinte\"]");
    expect(mermaid).toContain('n4 -- "Sim -\\-> n1" --> n5');
    expect(mermaid.split('\n')).toHaveLength(10);
  });

  it('emits only unique Mermaid-safe node declarations and edges between those declarations', () => {
    const value = graph();
    value.nodes.push(
      { id: 'bad id', kind: 'process', label: 'Não declarado', x: 0, y: 0 },
      { id: 'n6', kind: 'circle', label: 'Forma inválida', x: 0, y: 0 },
      { id: 'n1', kind: 'process', label: 'Duplicado', x: 0, y: 0 },
    );
    value.edges.push(
      { id: 'e5', source: 'n5', target: 'bad id', label: '' },
      { id: 'e6', source: 'n6', target: 'n1', label: '' },
    );

    expect(graphToMermaid(value)).toBe([
      'flowchart TD',
      'n1(["Início"])',
      'n2[/"Ler valor"/]',
      'n3["Somar valor"]',
      'n4{"Valor é válido?"}',
      'n5(["Fim"])',
      'n1 --> n2',
      'n2 --> n3',
      'n3 --> n4',
      'n4 -- "Sim" --> n5',
    ].join('\n'));
  });
});
