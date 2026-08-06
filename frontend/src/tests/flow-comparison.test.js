import { describe, expect, it } from 'vitest';
import { compareStudentFlow } from '../lib/flowComparison.js';
import { buildStudentFlow } from '../lib/studentFlow.js';

const referenceBlocks = [
  {
    mermaidNodeId: 'B',
    label: 'Ler idade',
    kind: 'input',
    rubric: {
      acceptedEvidence: [
        { type: 'ast_node', node: 'Assign' },
        { type: 'call', name: 'input' },
      ],
    },
  },
  {
    mermaidNodeId: 'C',
    label: 'Exibir resultado',
    kind: 'output',
    rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
  },
];

const studentFlow = {
  nodes: [
    { id: 'S1', label: 'Início', kind: 'start', evidence: [] },
    {
      id: 'S2',
      label: 'Ler entrada em idade',
      kind: 'input',
      evidence: [{ type: 'call', name: 'input' }, { type: 'assignment' }],
    },
    {
      id: 'S3',
      label: 'Chamar validar idade',
      kind: 'process',
      evidence: [{ type: 'call', name: 'validar' }],
    },
    { id: 'S4', label: 'Fim', kind: 'end', evidence: [] },
  ],
  edges: [
    { from: 'S1', to: 'S2', label: '' },
    { from: 'S2', to: 'S3', label: '' },
    { from: 'S3', to: 'S4', label: '' },
  ],
};

const astNode = (type, fields = {}, lineno) => ({
  type,
  ...(lineno ? { lineno, endLineno: lineno } : {}),
  fields,
});

const comparisonStudentFlow = () => buildStudentFlow(astNode('Module', {
  body: [astNode('If', {
    test: astNode('Compare', {
      left: astNode('Name', { id: 'nota' }, 1),
      ops: [astNode('LtE')],
      comparators: [astNode('Constant', { value: 7 }, 1)],
    }, 1),
    body: [astNode('Expr', {
      value: astNode('Call', {
        func: astNode('Name', { id: 'print' }, 2),
        args: [],
        keywords: [],
      }, 2),
    }, 2)],
    orelse: [],
  }, 1)],
}));

describe('compareStudentFlow', () => {
  it('matches a built comparison decision and verifies its Sim and Não paths', () => {
    const comparison = compareStudentFlow(comparisonStudentFlow(), [{
      mermaidNodeId: 'B',
      label: 'Nota é menor ou igual a 7?',
      kind: 'condition',
      rubric: { acceptedEvidence: [{ type: 'comparison', name: '<=' }] },
    }]);

    expect(comparison.matches).toEqual([{
      studentNodeId: 'S2',
      referenceNodeId: 'B',
      reason: 'Evidência exata correspondente',
    }]);
    expect(comparison.pathDifferences).toEqual([]);
  });

  it('matches each student evidence once and reports missing and extra nodes', () => {
    const comparison = compareStudentFlow(studentFlow, referenceBlocks);

    expect(comparison).toEqual({
      matches: [{
        studentNodeId: 'S2',
        referenceNodeId: 'B',
        reason: 'Evidência exata correspondente',
      }],
      missingReferenceNodeIds: ['C'],
      extraStudentNodeIds: ['S3'],
      pathDifferences: [],
      summary: '1 correspondência, 1 etapa ausente, 1 etapa extra e 0 diferenças de caminho.',
    });
  });

  it('uses kind and label to choose between candidates sharing an evidence alternative', () => {
    const flow = {
      nodes: [
        { id: 'S1', label: 'Início', kind: 'start', evidence: [] },
        { id: 'S2', label: 'Preparar entrada', kind: 'process', evidence: [{ type: 'call', name: 'input' }] },
        { id: 'S3', label: 'Ler idade', kind: 'input', evidence: [{ type: 'call', name: 'input' }] },
        { id: 'S4', label: 'Fim', kind: 'end', evidence: [] },
      ],
      edges: [],
    };

    const comparison = compareStudentFlow(flow, [referenceBlocks[0]]);

    expect(comparison.matches).toEqual([{
      studentNodeId: 'S3',
      referenceNodeId: 'B',
      reason: 'Evidência exata correspondente',
    }]);
    expect(comparison.extraStudentNodeIds).toEqual(['S2']);
  });

  it('treats accepted evidence as alternatives instead of cumulative candidate weight', () => {
    const flow = {
      nodes: [
        { id: 'S1', label: 'Início', kind: 'start', evidence: [] },
        {
          id: 'S2',
          label: 'Ler idade',
          kind: 'process',
          evidence: [{ type: 'call', name: 'input' }, { type: 'assignment' }],
        },
        { id: 'S3', label: 'Receber valor', kind: 'input', evidence: [{ type: 'call', name: 'input' }] },
        { id: 'S4', label: 'Fim', kind: 'end', evidence: [] },
      ],
      edges: [],
    };
    const blocks = [{
      mermaidNodeId: 'B',
      label: 'Ler idade',
      kind: 'input',
      rubric: {
        acceptedEvidence: [
          { type: 'call', name: 'input' },
          { type: 'assignment' },
        ],
      },
    }];

    const comparison = compareStudentFlow(flow, blocks);

    expect(comparison.matches).toEqual([{
      studentNodeId: 'S3',
      referenceNodeId: 'B',
      reason: 'Evidência exata correspondente',
    }]);
  });

  it('does not reuse one student node for repeated reference evidence', () => {
    const flow = {
      nodes: [
        { id: 'S1', label: 'Início', kind: 'start', evidence: [] },
        { id: 'S2', label: 'Ler idade', kind: 'input', evidence: [{ type: 'call', name: 'input' }] },
        { id: 'S3', label: 'Fim', kind: 'end', evidence: [] },
      ],
      edges: [],
    };
    const blocks = [
      referenceBlocks[0],
      {
        mermaidNodeId: 'C',
        label: 'Ler cidade',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
    ];

    const comparison = compareStudentFlow(flow, blocks);

    expect(comparison.matches).toEqual([{
      studentNodeId: 'S2',
      referenceNodeId: 'B',
      reason: 'Evidência exata correspondente',
    }]);
    expect(comparison.missingReferenceNodeIds).toEqual(['C']);
  });

  it('reports an inverted matched order as a path difference', () => {
    const reversedStudentFlow = {
      nodes: [
        { id: 'S1', label: 'Início', kind: 'start', evidence: [] },
        { id: 'S2', label: 'Exibir resultado', kind: 'output', evidence: [{ type: 'call', name: 'print' }] },
        { id: 'S3', label: 'Ler idade', kind: 'input', evidence: [{ type: 'call', name: 'input' }] },
        { id: 'S4', label: 'Fim', kind: 'end', evidence: [] },
      ],
      edges: [],
    };

    const comparison = compareStudentFlow(reversedStudentFlow, referenceBlocks);

    expect(comparison.pathDifferences).toContainEqual({
      type: 'order',
      earlierReferenceNodeId: 'B',
      earlierStudentNodeId: 'S3',
      laterReferenceNodeId: 'C',
      laterStudentNodeId: 'S2',
    });
  });

  it('reports a matched decision without complete Sim and Não coverage', () => {
    const flow = {
      nodes: [
        { id: 'S1', label: 'Início', kind: 'start', evidence: [] },
        { id: 'S2', label: 'Verificar idade', kind: 'decision', evidence: [{ type: 'ast_node', node: 'If' }] },
        { id: 'S3', label: 'Exibir saída', kind: 'output', evidence: [{ type: 'call', name: 'print' }] },
        { id: 'S4', label: 'Fim', kind: 'end', evidence: [] },
      ],
      edges: [
        { from: 'S1', to: 'S2', label: '' },
        { from: 'S2', to: 'S3', label: 'Sim' },
        { from: 'S3', to: 'S4', label: '' },
      ],
    };
    const blocks = [{
      mermaidNodeId: 'B',
      label: 'Idade é válida?',
      kind: 'condition',
      rubric: { acceptedEvidence: [{ type: 'ast_node', node: 'If' }] },
    }];

    const comparison = compareStudentFlow(flow, blocks);

    expect(comparison.pathDifferences).toEqual([{
      type: 'decision-path',
      studentNodeId: 'S2',
      referenceNodeId: 'B',
      missingLabels: ['Não'],
    }]);
    expect(comparison.extraStudentNodeIds).toEqual(['S3']);
  });
});
