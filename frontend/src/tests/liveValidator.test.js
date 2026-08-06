import { describe, expect, it } from 'vitest';
import { evaluateBlocks, matchesRubric } from '../lib/liveValidator.js';

describe('evaluateBlocks', () => {
  const blocks = [
    {
      id: 'read',
      mermaidNodeId: 'B',
      rubric: {
        acceptedEvidence: [{ type: 'call', name: 'input' }],
      },
    },
    {
      id: 'loop',
      mermaidNodeId: 'C',
      rubric: {
        acceptedEvidence: [
          { type: 'ast_node', node: 'For' },
          { type: 'ast_node', node: 'While' },
        ],
      },
    },
    {
      id: 'output',
      mermaidNodeId: 'D',
      rubric: {
        acceptedEvidence: [{ type: 'call', name: 'print' }],
      },
    },
  ];

  it('returns completed block and node ids when rubric evidence matches analyzer features', () => {
    const result = evaluateBlocks(blocks, {
      syntaxOk: true,
      calls: ['input', 'print'],
      astNodes: ['Assign', 'For'],
      operators: ['+='],
    });

    expect(result).toEqual({
      completedBlockIds: ['read', 'loop', 'output'],
      completedNodeIds: ['B', 'C', 'D'],
      pendingBlockIds: [],
      error: '',
    });
  });

  it('returns all blocks pending when syntax is invalid', () => {
    const result = evaluateBlocks(blocks, {
      syntaxOk: false,
      error: 'invalid syntax',
    });

    expect(result).toEqual({
      completedBlockIds: [],
      completedNodeIds: [],
      pendingBlockIds: ['read', 'loop', 'output'],
      error: 'invalid syntax',
    });
  });

  it('completes the sales-register flow with equivalent loop and accumulator syntax', () => {
    const result = evaluateBlocks([
      {
        id: '1',
        mermaidNodeId: 'B',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
      {
        id: '2',
        mermaidNodeId: 'C',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '==' }] },
      },
      {
        id: '3',
        mermaidNodeId: 'E',
        rubric: { acceptedEvidence: [{ type: 'operator', name: '+=' }] },
      },
      {
        id: '4',
        mermaidNodeId: 'D',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
    ], {
      syntaxOk: true,
      calls: ['input', 'int', 'print'],
      astNodes: ['Assign', 'While'],
      operators: ['+', 'Add'],
      comparisons: ['NotEq'],
      accumulations: ['total'],
      assignments: 3,
    });

    expect(result.completedBlockIds).toEqual(['1', '2', '3', '4']);
    expect(result.completedNodeIds).toEqual(['B', 'C', 'E', 'D']);
    expect(result.pendingBlockIds).toEqual([]);
  });

  it('does not reuse one input, print, or comparison to complete repeated classification blocks', () => {
    const classificationBlocks = [
      {
        id: '1',
        mermaidNodeId: 'B',
        label: 'Ler nota',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
      {
        id: '2',
        mermaidNodeId: 'C',
        label: 'Ler comentário',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
      {
        id: '3',
        mermaidNodeId: 'D',
        label: "Verificar se nota é 4 ou 5 e comentário é 'sim'",
        kind: 'condition',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '==' }] },
      },
      {
        id: '4',
        mermaidNodeId: 'E',
        label: "Imprimir 'Excelente! Recomendação positiva.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
      {
        id: '5',
        mermaidNodeId: 'F',
        label: "Verificar se nota é 1 ou 2 e comentário é 'não'",
        kind: 'condition',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '==' }] },
      },
      {
        id: '6',
        mermaidNodeId: 'G',
        label: "Imprimir 'Ruim! Não recomendada.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
      {
        id: '7',
        mermaidNodeId: 'H',
        label: 'Verificar se nota é 3',
        kind: 'condition',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '==' }] },
      },
      {
        id: '8',
        mermaidNodeId: 'I',
        label: "Imprimir 'Intermediário. Pode melhorar.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
      {
        id: '9',
        mermaidNodeId: 'J',
        label: "Imprimir 'Avaliação neutra.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
    ];

    const result = evaluateBlocks(classificationBlocks, {
      syntaxOk: true,
      calls: ['input', 'int', 'print'],
      callCounts: { input: 1, int: 1, print: 2 },
      comparisons: ['Eq'],
      comparisonCounts: { Eq: 6 },
      comparisonConstants: ['4', '5', 'sim', '1', '2', 'não'],
      printStrings: ['Excelente! Recomendação positiva.', 'Ruim! Não recomendada.'],
      unresolvedNames: ['comentario'],
    });

    expect(result.completedBlockIds).toEqual(['1', '4', '6']);
    expect(result.completedNodeIds).toEqual(['B', 'E', 'G']);
    expect(result.pendingBlockIds).toEqual(['2', '3', '5', '7', '8', '9']);
  });

  it('completes repeated classification blocks when every specific input, condition, and output exists', () => {
    const result = evaluateBlocks([
      {
        id: '1',
        mermaidNodeId: 'B',
        label: 'Ler nota',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
      {
        id: '2',
        mermaidNodeId: 'C',
        label: 'Ler comentário',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
      {
        id: '3',
        mermaidNodeId: 'D',
        label: "Verificar se nota é 4 ou 5 e comentário é 'sim'",
        kind: 'condition',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '==' }] },
      },
      {
        id: '4',
        mermaidNodeId: 'E',
        label: "Imprimir 'Excelente! Recomendação positiva.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
      {
        id: '5',
        mermaidNodeId: 'F',
        label: "Verificar se nota é 1 ou 2 e comentário é 'não'",
        kind: 'condition',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '==' }] },
      },
      {
        id: '6',
        mermaidNodeId: 'G',
        label: "Imprimir 'Ruim! Não recomendada.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
      {
        id: '7',
        mermaidNodeId: 'H',
        label: 'Verificar se nota é 3',
        kind: 'condition',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '==' }] },
      },
      {
        id: '8',
        mermaidNodeId: 'I',
        label: "Imprimir 'Intermediário. Pode melhorar.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
      {
        id: '9',
        mermaidNodeId: 'J',
        label: "Imprimir 'Avaliação neutra.'",
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
    ], {
      syntaxOk: true,
      calls: ['input', 'int', 'print'],
      callCounts: { input: 2, int: 1, print: 4 },
      comparisons: ['Eq'],
      comparisonCounts: { Eq: 7 },
      comparisonConstants: ['4', '5', 'sim', '1', '2', 'não', '3'],
      printStrings: [
        'Excelente! Recomendação positiva.',
        'Ruim! Não recomendada.',
        'Intermediário. Pode melhorar.',
        'Avaliação neutra.',
      ],
      unresolvedNames: [],
    });

    expect(result.completedBlockIds).toEqual(['1', '2', '3', '4', '5', '6', '7', '8', '9']);
    expect(result.pendingBlockIds).toEqual([]);
  });

  it('completes a weekly temperatures list flow when append adds values inside a for loop', () => {
    const result = evaluateBlocks([
      {
        id: '1',
        mermaidNodeId: 'B',
        label: 'Criar lista de temperaturas',
        kind: 'process',
        rubric: { acceptedEvidence: [{ type: 'assignment' }] },
      },
      {
        id: '2',
        mermaidNodeId: 'C',
        label: 'Ler temperatura do dia',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
      {
        id: '3',
        mermaidNodeId: 'D',
        label: 'Adicionar temperatura à lista',
        kind: 'process',
        rubric: { acceptedEvidence: [{ type: 'accumulation' }] },
      },
      {
        id: '4',
        mermaidNodeId: 'E',
        label: 'Incrementar contador',
        kind: 'process',
        rubric: {
          acceptedEvidence: [
            { type: 'ast_node', node: 'For' },
            { type: 'ast_node', node: 'While' },
            { type: 'operator', name: '+=' },
          ],
        },
      },
      {
        id: '5',
        mermaidNodeId: 'F',
        label: 'Ler número do dia desejado',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      },
      {
        id: '6',
        mermaidNodeId: 'G',
        label: 'Número do dia é válido?',
        kind: 'decision',
        rubric: { acceptedEvidence: [{ type: 'comparison', name: '<=' }] },
      },
      {
        id: '7',
        mermaidNodeId: 'H',
        label: 'Exibir temperatura do dia',
        kind: 'output',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
      },
    ], {
      syntaxOk: true,
      calls: ['append', 'float', 'input', 'int', 'print', 'range'],
      callCounts: { input: 2, append: 1, range: 1, print: 1 },
      astNodes: ['Assign', 'For', 'If'],
      astNodeCounts: { Assign: 5, For: 1, If: 1 },
      comparisons: ['LtE'],
      comparisonCounts: { LtE: 2 },
      accumulations: [],
      accumulationCounts: {},
      assignments: 5,
    });

    expect(result.completedBlockIds).toEqual(['1', '2', '3', '4', '5', '6', '7']);
    expect(result.pendingBlockIds).toEqual([]);
  });
});

describe('matchesRubric', () => {
  it('fails closed when rubric evidence is missing or malformed', () => {
    expect(matchesRubric(undefined, {
      calls: ['input'],
    })).toBe(false);

    expect(matchesRubric({}, {
      calls: ['input'],
    })).toBe(false);

    expect(matchesRubric({
      acceptedEvidence: 'input',
    }, {
      calls: ['input'],
    })).toBe(false);

    expect(matchesRubric({
      acceptedEvidence: { type: 'call', name: 'input' },
    }, {
      calls: ['input'],
    })).toBe(false);
  });

  it('matches operator and comparison evidence by name', () => {
    expect(matchesRubric({
      acceptedEvidence: [{ type: 'operator', name: '+=' }],
    }, {
      operators: ['+='],
    })).toBe(true);

    expect(matchesRubric({
      acceptedEvidence: [{ type: 'comparison', name: '<=' }],
    }, {
      comparisons: ['<='],
    })).toBe(true);
  });

  it('matches plus-equals evidence when analyzer finds equivalent accumulator assignment', () => {
    expect(matchesRubric({
      acceptedEvidence: [{ type: 'operator', name: '+=' }],
    }, {
      operators: ['+'],
      accumulations: ['total'],
    })).toBe(true);
  });

  it('matches accumulation evidence when analyzer finds an accumulator variable', () => {
    expect(matchesRubric({
      acceptedEvidence: [{ type: 'accumulation' }],
    }, {
      accumulations: ['total'],
    })).toBe(true);

    expect(matchesRubric({
      acceptedEvidence: [{ type: 'accumulation' }],
    }, {
      accumulations: [],
    })).toBe(false);
  });

  it('matches accumulation evidence when code appends to a list', () => {
    expect(matchesRubric({
      acceptedEvidence: [{ type: 'accumulation' }],
    }, {
      calls: ['append'],
      callCounts: { append: 1 },
      accumulations: [],
    })).toBe(true);
  });

  it('matches comparison evidence by symbol aliases or direct AST names', () => {
    expect(matchesRubric({
      acceptedEvidence: [{ type: 'comparison', name: '<=' }],
    }, {
      comparisons: ['LtE'],
    })).toBe(true);

    expect(matchesRubric({
      acceptedEvidence: [{ type: 'comparison', name: 'GtE' }],
    }, {
      comparisons: ['GtE'],
    })).toBe(true);
  });

  it('matches equality and inequality as equivalent condition evidence', () => {
    expect(matchesRubric({
      acceptedEvidence: [{ type: 'comparison', name: '==' }],
    }, {
      comparisons: ['NotEq'],
    })).toBe(true);

    expect(matchesRubric({
      acceptedEvidence: [{ type: 'comparison', name: '!=' }],
    }, {
      comparisons: ['Eq'],
    })).toBe(true);
  });

  it('matches assignment evidence when assignments count is greater than zero', () => {
    expect(matchesRubric({
      acceptedEvidence: [{ type: 'assignment' }],
    }, {
      assignments: 1,
    })).toBe(true);

    expect(matchesRubric({
      acceptedEvidence: [{ type: 'assignment' }],
    }, {
      assignments: 0,
    })).toBe(false);
  });
});
