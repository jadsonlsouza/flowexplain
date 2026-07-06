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
