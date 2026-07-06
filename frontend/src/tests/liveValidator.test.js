import { describe, expect, it } from 'vitest';
import { evaluateBlocks } from '../lib/liveValidator.js';

describe('evaluateBlocks', () => {
  const blocks = [
    {
      id: 'read',
      mermaidNodeId: 'B',
      rubric: {
        acceptedEvidence: [{ type: 'call', value: 'input' }],
      },
    },
    {
      id: 'loop',
      mermaidNodeId: 'C',
      rubric: {
        acceptedEvidence: [
          { type: 'ast_node', value: 'For' },
          { type: 'ast_node', value: 'While' },
        ],
      },
    },
    {
      id: 'output',
      mermaidNodeId: 'D',
      rubric: {
        acceptedEvidence: [{ type: 'call', value: 'print' }],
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
