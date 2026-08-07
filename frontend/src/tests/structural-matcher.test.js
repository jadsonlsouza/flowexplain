import { describe, expect, it } from 'vitest';
import { matchStructuralBlocks } from '../lib/structuralMatcher.js';

const block = (id, mermaidNodeId, rubric) => ({ id, mermaidNodeId, rubric });

function controlFacts({
  node = 'While',
  operator = '!=',
  constant = 0,
  variable = 'valor',
  inputTarget = variable,
} = {}) {
  return [
    { id: 'fact-input', type: 'call', callName: 'input', target: inputTarget, ancestors: [] },
    { id: 'fact-control', type: 'ast_node', node, ancestors: [] },
    {
      id: 'fact-comparison',
      type: 'comparison',
      operator,
      constant,
      target: variable,
      ownerId: 'fact-control',
      ancestors: [],
    },
  ];
}

const salesBlocks = [
  block('read', 'B', {
    allOf: [{ type: 'call', name: 'input', targetBind: 'sale' }],
    anyOf: [],
  }),
  block('loop', 'C', {
    allOf: [
      { type: 'ast_node', node: 'While', bindNode: 'salesLoop' },
      {
        type: 'comparison',
        name: '!=',
        constant: 0,
        variableRef: 'sale',
        ownerRef: 'salesLoop',
      },
    ],
    anyOf: [],
  }),
];

describe('matchStructuralBlocks', () => {
  it('rejects if in place of while even with the same comparison', () => {
    const result = matchStructuralBlocks(salesBlocks, controlFacts({ node: 'If' }));

    expect(result.matchedBlockIds).toEqual(['read']);
  });

  it('rejects equality in place of exact inequality', () => {
    const result = matchStructuralBlocks(salesBlocks, controlFacts({ operator: '==' }));

    expect(result.matchedBlockIds).toEqual(['read']);
  });

  it('rejects the wrong constant and a disconnected variable', () => {
    expect(matchStructuralBlocks(
      salesBlocks,
      controlFacts({ constant: 1 }),
    ).matchedBlockIds).toEqual(['read']);

    expect(matchStructuralBlocks(
      salesBlocks,
      controlFacts({ variable: 'outro', inputTarget: 'valor' }),
    ).matchedBlockIds).toEqual(['read']);
  });

  it('accepts arbitrary names when input and loop bindings agree', () => {
    const result = matchStructuralBlocks(
      salesBlocks,
      controlFacts({ variable: 'x', inputTarget: 'x' }),
    );

    expect(result.matchedBlockIds).toEqual(['read', 'loop']);
    expect(result.bindings.sale).toBe('x');
  });

  it('keeps alternate block matches for later shared references', () => {
    const facts = [
      { id: 'fact-unrelated-input', type: 'call', callName: 'input', target: 'nome', ancestors: [] },
      { id: 'fact-sale-input', type: 'call', callName: 'input', target: 'x', ancestors: [] },
      { id: 'fact-loop', type: 'ast_node', node: 'While', ancestors: [] },
      {
        id: 'fact-comparison',
        type: 'comparison',
        operator: '!=',
        constant: 0,
        target: 'x',
        ownerId: 'fact-loop',
        ancestors: [],
      },
    ];

    const result = matchStructuralBlocks(salesBlocks, facts);

    expect(result.matchedBlockIds).toEqual(['read', 'loop']);
    expect(result.bindings.sale).toBe('x');
    expect(result.usedFactIds).toEqual(['fact-sale-input', 'fact-loop', 'fact-comparison']);
  });

  it('allows a requirement to bind and then reference the same value', () => {
    const blocks = [block('read', 'B', {
      allOf: [{
        type: 'call',
        name: 'input',
        targetBind: 'sale',
        targetRef: 'sale',
      }],
      anyOf: [],
    })];
    const facts = [{
      id: 'fact-input', type: 'call', callName: 'input', target: 'valor', ancestors: [],
    }];

    const result = matchStructuralBlocks(blocks, facts);

    expect(result.matchedBlockIds).toEqual(['read']);
    expect(result.bindings).toEqual({ sale: 'valor' });
  });

  it('requires an accumulation to be inside the bound loop', () => {
    const blocks = [
      block('loop', 'C', {
        allOf: [{ type: 'ast_node', node: 'While', bindNode: 'loopNode' }],
        anyOf: [],
      }),
      block('sum', 'D', {
        allOf: [{ type: 'accumulation', insideRef: 'loopNode', form: 'augmented' }],
        anyOf: [],
      }),
    ];
    const facts = [
      { id: 'fact-loop', type: 'ast_node', node: 'While', ancestors: [] },
      {
        id: 'fact-sum',
        type: 'accumulation',
        target: 'total',
        sources: ['valor'],
        operator: '+=',
        form: 'augmented',
        ancestors: [],
      },
    ];

    expect(matchStructuralBlocks(blocks, facts).matchedBlockIds).toEqual(['loop']);

    facts[1].ancestors = ['fact-loop'];
    expect(matchStructuralBlocks(blocks, facts).matchedBlockIds).toEqual(['loop', 'sum']);
  });

  it('accepts += and self-add only as explicit complete anyOf alternatives', () => {
    const contextBlocks = [
      block('read', 'B', {
        allOf: [{ type: 'call', name: 'input', targetBind: 'sale' }],
        anyOf: [],
      }),
      block('init', 'C', {
        allOf: [{ type: 'assignment', constant: 0, targetBind: 'total' }],
        anyOf: [],
      }),
      block('loop', 'D', {
        allOf: [{ type: 'ast_node', node: 'While', bindNode: 'salesLoop' }],
        anyOf: [],
      }),
    ];
    const accumulationAlternatives = block('sum', 'E', {
      allOf: [],
      anyOf: [
        {
          allOf: [{
            type: 'accumulation',
            targetRef: 'total',
            sourceRef: 'sale',
            insideRef: 'salesLoop',
            form: 'augmented',
          }],
        },
        {
          allOf: [{
            type: 'accumulation',
            targetRef: 'total',
            sourceRef: 'sale',
            insideRef: 'salesLoop',
            form: 'self_add',
          }],
        },
      ],
    });
    const baseFacts = [
      { id: 'fact-input', type: 'call', callName: 'input', target: 'valor', ancestors: [] },
      { id: 'fact-init', type: 'assignment', target: 'soma', constant: 0, ancestors: [] },
      { id: 'fact-loop', type: 'ast_node', node: 'While', ancestors: [] },
    ];
    const augmented = {
      id: 'fact-augmented',
      type: 'accumulation',
      target: 'soma',
      sources: ['valor'],
      operator: '+=',
      form: 'augmented',
      ancestors: ['fact-loop'],
    };
    const selfAdd = {
      id: 'fact-self-add',
      type: 'accumulation',
      target: 'soma',
      sources: ['soma', 'valor'],
      operator: '+',
      form: 'self_add',
      ancestors: ['fact-loop'],
    };

    expect(matchStructuralBlocks(
      [...contextBlocks, accumulationAlternatives],
      [...baseFacts, augmented],
    ).matchedBlockIds).toEqual(['read', 'init', 'loop', 'sum']);

    expect(matchStructuralBlocks(
      [...contextBlocks, accumulationAlternatives],
      [...baseFacts, selfAdd],
    ).matchedBlockIds).toEqual(['read', 'init', 'loop', 'sum']);

    const augmentedOnly = block('sum', 'E', {
      allOf: [{ type: 'accumulation', form: 'augmented' }],
      anyOf: [],
    });
    expect(matchStructuralBlocks(
      [...contextBlocks, augmentedOnly],
      [...baseFacts, selfAdd],
    ).matchedBlockIds).toEqual(['read', 'init', 'loop']);
  });

  it('backtracks across ambiguous root facts to complete an anyOf alternative', () => {
    const blocks = [block('sum', 'E', {
      allOf: [{ type: 'assignment', targetBind: 'total', constant: 0 }],
      anyOf: [{
        allOf: [{ type: 'accumulation', targetRef: 'total', form: 'augmented' }],
      }],
    })];
    const facts = [
      { id: 'fact-unrelated-init', type: 'assignment', target: 'contador', constant: 0, ancestors: [] },
      { id: 'fact-total-init', type: 'assignment', target: 'soma', constant: 0, ancestors: [] },
      {
        id: 'fact-sum',
        type: 'accumulation',
        target: 'soma',
        sources: ['valor'],
        form: 'augmented',
        ancestors: [],
      },
    ];

    const result = matchStructuralBlocks(blocks, facts);

    expect(result.matchedBlockIds).toEqual(['sum']);
    expect(result.bindings.total).toBe('soma');
    expect(result.usedFactIds).toEqual(['fact-total-init', 'fact-sum']);
  });

  it('requires allOf plus one complete anyOf group', () => {
    const blocks = [block('sum', 'E', {
      allOf: [{ type: 'assignment', targetBind: 'total', constant: 0 }],
      anyOf: [
        { allOf: [
          { type: 'operator', name: '+=' },
          { type: 'accumulation', targetRef: 'total', form: 'augmented' },
        ] },
        { allOf: [
          { type: 'operator', name: '+' },
          { type: 'accumulation', targetRef: 'total', form: 'self_add' },
        ] },
      ],
    })];
    const incompleteFacts = [
      { id: 'fact-init', type: 'assignment', target: 'soma', constant: 0, ancestors: [] },
      { id: 'fact-plus', type: 'operator', operator: '+', ancestors: [] },
    ];

    expect(matchStructuralBlocks(blocks, incompleteFacts).matchedBlockIds).toEqual([]);
    expect(matchStructuralBlocks(blocks, [
      ...incompleteFacts,
      {
        id: 'fact-self-add',
        type: 'accumulation',
        target: 'soma',
        sources: ['soma', 'valor'],
        form: 'self_add',
        ancestors: [],
      },
    ]).matchedBlockIds).toEqual(['sum']);
  });

  it('canonicalizes AST operator names without equating == and !=', () => {
    const equality = [block('condition', 'B', {
      allOf: [{ type: 'comparison', name: 'Eq' }],
      anyOf: [],
    })];

    expect(matchStructuralBlocks(equality, [{
      id: 'fact-equal', type: 'comparison', operator: '==', ancestors: [],
    }]).matchedBlockIds).toEqual(['condition']);
    expect(matchStructuralBlocks(equality, [{
      id: 'fact-not-equal', type: 'comparison', operator: 'NotEq', ancestors: [],
    }]).matchedBlockIds).toEqual([]);
  });

  it('rolls back partial block matches and does not reuse a fact across blocks', () => {
    const blocks = [
      block('incomplete', 'B', {
        allOf: [
          { type: 'call', name: 'input' },
          { type: 'comparison', name: '==' },
        ],
        anyOf: [],
      }),
      block('read-once', 'C', {
        allOf: [{ type: 'call', name: 'input' }],
        anyOf: [],
      }),
      block('read-twice', 'D', {
        allOf: [{ type: 'call', name: 'input' }],
        anyOf: [],
      }),
    ];
    const result = matchStructuralBlocks(blocks, [{
      id: 'fact-input', type: 'call', callName: 'input', target: 'valor', ancestors: [],
    }]);

    expect(result.matchedBlockIds).toEqual(['read-once']);
    expect(result.usedFactIds).toEqual(['fact-input']);
    expect(result.failures).toHaveProperty('incomplete');
    expect(result.failures).toHaveProperty('read-twice');
  });

  it('fails closed for legacy or malformed rubrics', () => {
    const facts = [{ id: 'fact-input', type: 'call', callName: 'input', ancestors: [] }];
    const blocks = [
      block('legacy', 'B', { acceptedEvidence: [{ type: 'call', name: 'input' }] }),
      block('malformed-group', 'C', { allOf: { type: 'call', name: 'input' }, anyOf: [] }),
      block('unknown-field', 'D', {
        allOf: [{ type: 'call', name: 'input', approximate: true }],
        anyOf: [],
      }),
    ];

    const result = matchStructuralBlocks(blocks, facts);

    expect(result.matchedBlockIds).toEqual([]);
    expect(Object.keys(result.failures)).toEqual(['legacy', 'malformed-group', 'unknown-field']);
    expect(result.usedFactIds).toEqual([]);
  });
});
