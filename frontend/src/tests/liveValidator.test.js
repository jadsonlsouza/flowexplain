import { describe, expect, it } from 'vitest';
import { evaluateBlocks } from '../lib/liveValidator.js';

const block = (id, mermaidNodeId, rubric) => ({ id, mermaidNodeId, rubric });

describe('evaluateBlocks', () => {
  const blocks = [
    block('read', 'B', {
      allOf: [{ type: 'call', name: 'input', targetBind: 'value' }],
      anyOf: [],
    }),
    block('loop', 'C', {
      allOf: [
        { type: 'ast_node', node: 'For', bindNode: 'loop' },
        { type: 'call', name: 'print', insideRef: 'loop' },
      ],
      anyOf: [],
    }),
  ];

  it('returns completed block and node ids when structural facts match', () => {
    const result = evaluateBlocks(blocks, {
      syntaxOk: true,
      facts: [
        { id: 'fact-input', type: 'call', callName: 'input', target: 'nota', ancestors: [] },
        { id: 'fact-loop', type: 'ast_node', node: 'For', ancestors: [] },
        { id: 'fact-print', type: 'call', callName: 'print', ancestors: ['fact-loop'] },
      ],
    });

    expect(result).toEqual({
      completedBlockIds: ['read', 'loop'],
      completedNodeIds: ['B', 'C'],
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
      pendingBlockIds: ['read', 'loop'],
      error: 'invalid syntax',
    });
  });

  it('fails closed when only legacy aggregate evidence is provided', () => {
    const result = evaluateBlocks([
      block('legacy', 'B', {
        acceptedEvidence: [{ type: 'call', name: 'input' }],
      }),
    ], {
      syntaxOk: true,
      calls: ['input'],
      callCounts: { input: 10 },
    });

    expect(result).toEqual({
      completedBlockIds: [],
      completedNodeIds: [],
      pendingBlockIds: ['legacy'],
      error: '',
    });
  });

  it('requires distinct fact ids for repeated input and output blocks', () => {
    const repeatedBlocks = [
      block('read-score', 'B', {
        allOf: [{ type: 'call', name: 'input' }],
        anyOf: [],
      }),
      block('read-comment', 'C', {
        allOf: [{ type: 'call', name: 'input' }],
        anyOf: [],
      }),
      block('print-positive', 'D', {
        allOf: [{ type: 'call', name: 'print' }],
        anyOf: [],
      }),
      block('print-negative', 'E', {
        allOf: [{ type: 'call', name: 'print' }],
        anyOf: [],
      }),
    ];
    const oneEach = evaluateBlocks(repeatedBlocks, {
      syntaxOk: true,
      facts: [
        { id: 'input-score', type: 'call', callName: 'input', target: 'nota', ancestors: [] },
        { id: 'print-positive', type: 'call', callName: 'print', ancestors: [] },
      ],
    });

    expect(oneEach.completedBlockIds).toEqual(['read-score', 'print-positive']);
    expect(oneEach.pendingBlockIds).toEqual(['read-comment', 'print-negative']);

    const distinctFacts = evaluateBlocks(repeatedBlocks, {
      syntaxOk: true,
      facts: [
        { id: 'input-score', type: 'call', callName: 'input', target: 'nota', ancestors: [] },
        { id: 'input-comment', type: 'call', callName: 'input', target: 'comentario', ancestors: [] },
        { id: 'print-positive', type: 'call', callName: 'print', ancestors: [] },
        { id: 'print-negative', type: 'call', callName: 'print', ancestors: [] },
      ],
    });

    expect(distinctFacts.completedBlockIds).toEqual([
      'read-score',
      'read-comment',
      'print-positive',
      'print-negative',
    ]);
    expect(distinctFacts.pendingBlockIds).toEqual([]);
  });
});
