import { describe, expect, it } from 'vitest';
import { hasCompleteStructuralBlocks, matchStructuralBlocks } from '../lib/structuralMatcher.js';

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
  it('marks a decision as partial when the control structure matches but its constant differs', () => {
    const blocks = [block('decision', 'C', {
      allOf: [
        { type: 'ast_node', node: 'If', bindNode: 'decisionNode' },
        {
          type: 'comparison',
          name: '>=',
          constant: 5,
          variableBind: 'score',
          ownerRef: 'decisionNode',
        },
      ],
      anyOf: [],
    })];
    const facts = [
      { id: 'fact-if', type: 'ast_node', node: 'If', ancestors: [] },
      {
        id: 'fact-comparison', type: 'comparison', operator: '>=', constant: 10,
        ownerId: 'fact-if', ancestors: ['fact-if'],
      },
    ];

    const result = matchStructuralBlocks(blocks, facts);

    expect(result.matchedBlockIds).toEqual([]);
    expect(result.partialBlockIds).toEqual(['decision']);
  });

  it('marks a loop as partial when the student uses if instead of while', () => {
    const blocks = [block('loop', 'C', {
      allOf: [
        { type: 'ast_node', node: 'While', bindNode: 'loopNode' },
        {
          type: 'comparison',
          name: '!=',
          constant: 0,
          variableBind: 'value',
          ownerRef: 'loopNode',
        },
      ],
      anyOf: [],
    })];
    const facts = [
      { id: 'fact-if', type: 'ast_node', node: 'If', ancestors: [] },
      {
        id: 'fact-comparison', type: 'comparison', operator: '!=', constant: 0,
        ownerId: 'fact-if', ancestors: ['fact-if'],
      },
    ];

    const result = matchStructuralBlocks(blocks, facts);

    expect(result.matchedBlockIds).toEqual([]);
    expect(result.partialBlockIds).toEqual(['loop']);
  });

  it('does not mark initialization or output as partial for unrelated input and print facts', () => {
    const blocks = [
      block('initialize', 'D', {
        allOf: [{ type: 'assignment', targetBind: 'total', constant: 0 }],
        anyOf: [],
      }),
      block('output', 'E', {
        allOf: [{ type: 'output_text', value: 'Total arrecadado:' }],
        anyOf: [],
      }),
    ];
    const facts = [
      { id: 'fact-input-assignment', type: 'assignment', target: 'valor', ancestors: [] },
      { id: 'fact-output', type: 'output_text', outputText: 'ok', ancestors: [] },
    ];

    const result = matchStructuralBlocks(blocks, facts);

    expect(result.partialBlockIds).toEqual([]);
  });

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
      source: 'valor',
      sources: ['valor'],
      operator: '+=',
      form: 'augmented',
      ancestors: ['fact-loop'],
    };
    const selfAdd = {
      id: 'fact-self-add',
      type: 'accumulation',
      target: 'soma',
      source: 'valor',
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
      allOf: [
        { type: 'ast_node', node: 'While', bindNode: 'loop' },
        {
          type: 'comparison', name: '==', constant: 0,
          variableBind: 'value', ownerRef: 'loop',
        },
      ],
      anyOf: [],
    })];

    const loop = { id: 'fact-loop', type: 'ast_node', node: 'While', ancestors: [] };
    expect(matchStructuralBlocks(equality, [loop, {
      id: 'fact-equal', type: 'comparison', operator: '==', target: 'x', constant: 0,
      ownerId: 'fact-loop', ancestors: ['fact-loop'],
    }]).matchedBlockIds).toEqual(['condition']);
    expect(matchStructuralBlocks(equality, [loop, {
      id: 'fact-not-equal', type: 'comparison', operator: 'NotEq', target: 'x', constant: 0,
      ownerId: 'fact-loop', ancestors: ['fact-loop'],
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

  it('requires the exact addition operator and exact single source on one accumulation fact', () => {
    const accumulationBlock = block('sum', 'D', {
      allOf: [],
      anyOf: [
        {
          allOf: [{
            type: 'accumulation',
            targetBind: 'total',
            sourceBind: 'sale',
            operator: '+=',
            form: 'augmented',
          }],
        },
        {
          allOf: [{
            type: 'accumulation',
            targetBind: 'total',
            sourceBind: 'sale',
            operator: '+',
            form: 'self_add',
          }],
        },
      ],
    });
    const accumulation = (overrides = {}) => ({
      id: 'fact-sum',
      occurrenceId: 'occurrence-sum',
      type: 'accumulation',
      target: 'total',
      source: 'sale',
      sources: ['sale'],
      operator: '+=',
      form: 'augmented',
      ancestors: [],
      ...overrides,
    });

    expect(matchStructuralBlocks([accumulationBlock], [accumulation()]).matchedBlockIds).toEqual(['sum']);
    expect(matchStructuralBlocks([accumulationBlock], [accumulation({
      operator: '+', form: 'self_add', sources: ['total', 'sale'],
    })]).matchedBlockIds).toEqual(['sum']);

    for (const wrongFact of [
      accumulation({ operator: '-=' }),
      accumulation({ operator: '*=' }),
      accumulation({ operator: '-', form: 'self_add', sources: ['total', 'sale'] }),
      accumulation({ source: undefined, sources: ['sale', 'bonus'] }),
    ]) {
      expect(matchStructuralBlocks([accumulationBlock], [wrongFact]).matchedBlockIds).toEqual([]);
    }
  });

  it('enforces before, after, direct-parent, and outside occurrence constraints', () => {
    const blocks = [
      block('read', 'B', {
        allOf: [{
          type: 'call', name: 'input', targetBind: 'sale', bindOccurrence: 'firstRead',
        }],
        anyOf: [],
      }),
      block('loop', 'C', {
        allOf: [
          {
            type: 'ast_node', node: 'While', bindNode: 'salesLoop', afterRef: 'firstRead',
          },
          {
            type: 'comparison', name: '!=', constant: 0, variableRef: 'sale', ownerRef: 'salesLoop',
          },
        ],
        anyOf: [],
      }),
      block('accumulate', 'D', {
        allOf: [
          {
            type: 'assignment',
            targetBind: 'total',
            constant: 0,
            beforeRef: 'salesLoop',
            outsideRef: 'salesLoop',
          },
          {
            type: 'call',
            name: 'input',
            targetRef: 'sale',
            parentRef: 'salesLoop',
            afterRef: 'sumStep',
          },
        ],
        anyOf: [{
          allOf: [{
            type: 'accumulation',
            targetRef: 'total',
            sourceRef: 'sale',
            operator: '+=',
            form: 'augmented',
            bindOccurrence: 'sumStep',
            parentRef: 'salesLoop',
          }],
        }],
      }),
      block('output', 'E', {
        allOf: [{
          type: 'output_text',
          value: 'Total',
          afterRef: 'salesLoop',
          outsideRef: 'salesLoop',
        }],
        anyOf: [],
      }),
    ];
    const validFacts = () => [
      {
        id: 'fact-read', occurrenceId: 'occ-read', order: 1, type: 'call', callName: 'input', target: 'x', parentId: '', ancestors: [],
      },
      {
        id: 'fact-init', occurrenceId: 'occ-init', order: 2, type: 'assignment', target: 'sum', constant: 0, parentId: '', ancestors: [],
      },
      {
        id: 'fact-loop', occurrenceId: 'occ-loop', order: 3, type: 'ast_node', node: 'While', parentId: '', ancestors: [],
      },
      {
        id: 'fact-condition', occurrenceId: 'occ-loop', order: 3, type: 'comparison', operator: '!=', constant: 0, target: 'x', ownerId: 'occ-loop', parentId: '', ancestors: [],
      },
      {
        id: 'fact-sum', occurrenceId: 'occ-sum', order: 4, type: 'accumulation', target: 'sum', source: 'x', operator: '+=', form: 'augmented', parentId: 'occ-loop', ancestors: ['occ-loop'],
      },
      {
        id: 'fact-repeat', occurrenceId: 'occ-repeat', order: 5, type: 'call', callName: 'input', target: 'x', parentId: 'occ-loop', ancestors: ['occ-loop'],
      },
      {
        id: 'fact-output', occurrenceId: 'occ-output', order: 6, type: 'output_text', outputText: 'Total', parentId: '', ancestors: [],
      },
    ];

    expect(matchStructuralBlocks(blocks, validFacts()).matchedBlockIds).toEqual([
      'read', 'loop', 'accumulate', 'output',
    ]);

    const cases = [
      ['initialization after loop', 'fact-init', { order: 7 }],
      ['initialization inside loop', 'fact-init', { parentId: 'occ-loop', ancestors: ['occ-loop'] }],
      ['repeated input before accumulation', 'fact-repeat', { order: 3.5 }],
      ['repeated input nested below the loop', 'fact-repeat', { parentId: 'occ-if', ancestors: ['occ-loop', 'occ-if'] }],
      ['output before loop', 'fact-output', { order: 2.5 }],
      ['output inside loop', 'fact-output', { parentId: 'occ-loop', ancestors: ['occ-loop'] }],
    ];
    for (const [, factId, change] of cases) {
      const facts = validFacts();
      Object.assign(facts.find((fact) => fact.id === factId), change);
      const matched = matchStructuralBlocks(blocks, facts).matchedBlockIds;
      if (factId === 'fact-output') {
        expect(matched).toEqual(['read', 'loop', 'accumulate']);
      } else {
        expect(matched).toEqual(['read', 'loop', 'output']);
      }
    }
  });

  it('consumes statement occurrences across blocks but allows compound checks within one block', () => {
    const facts = [
      {
        id: 'fact-print-call', occurrenceId: 'occ-print', type: 'call', callName: 'print', ancestors: [],
      },
      {
        id: 'fact-print-text', occurrenceId: 'occ-print', type: 'output_text', outputText: 'Total', ancestors: [],
      },
    ];
    const splitBlocks = [
      block('print-call', 'B', {
        allOf: [{ type: 'call', name: 'print' }], anyOf: [],
      }),
      block('print-text', 'C', {
        allOf: [{ type: 'output_text', value: 'Total' }], anyOf: [],
      }),
    ];
    const compoundBlock = [block('compound-output', 'B', {
      allOf: [
        { type: 'call', name: 'print' },
        { type: 'output_text', value: 'Total' },
      ],
      anyOf: [],
    })];

    expect(matchStructuralBlocks(splitBlocks, facts).matchedBlockIds).toEqual(['print-call']);
    expect(matchStructuralBlocks(compoundBlock, facts).matchedBlockIds).toEqual(['compound-output']);
  });

  it('fails closed for selectorless local criteria and malformed ordering bindings', () => {
    const blocks = [
      block('loop', 'B', {
        allOf: [{ type: 'ast_node', node: 'While', bindNode: 'loop' }], anyOf: [],
      }),
      block('assignment', 'C', {
        allOf: [{ type: 'assignment', insideRef: 'loop' }], anyOf: [],
      }),
      block('accumulation', 'D', {
        allOf: [{ type: 'accumulation', insideRef: 'loop' }], anyOf: [],
      }),
      block('malformed-order', 'E', {
        allOf: [{ type: 'call', name: 'print', afterRef: [] }], anyOf: [],
      }),
    ];
    const facts = [
      { id: 'loop', occurrenceId: 'occ-loop', type: 'ast_node', node: 'While', ancestors: [] },
      { id: 'assignment', occurrenceId: 'occ-assignment', type: 'assignment', target: 'x', ancestors: ['occ-loop'] },
      { id: 'sum', occurrenceId: 'occ-sum', type: 'accumulation', target: 'x', source: 'y', ancestors: ['occ-loop'] },
      { id: 'print', occurrenceId: 'occ-print', type: 'call', callName: 'print', ancestors: [] },
    ];

    const result = matchStructuralBlocks(blocks, facts);

    expect(result.matchedBlockIds).toEqual(['loop']);
    expect(result.failures).toMatchObject({
      assignment: 'selectorless structural requirement',
      accumulation: 'selectorless structural requirement',
      'malformed-order': 'malformed structural binding',
    });
  });

  it('fails closed for a comparison without its variable, constant, and control owner', () => {
    const result = matchStructuralBlocks([
      block('decision', 'B', {
        allOf: [{ type: 'comparison', name: '!=' }], anyOf: [],
      }),
    ], [
      {
        id: 'comparison', occurrenceId: 'occ-comparison', type: 'comparison',
        operator: '!=', target: 'sale', constant: 0, ancestors: [],
      },
    ]);

    expect(result.matchedBlockIds).toEqual([]);
    expect(result.failures.decision).toBe('incomplete comparison requirement');
  });

  it('marks structural blocks incomplete when a reference is declared later', () => {
    expect(hasCompleteStructuralBlocks([
      block('read', 'B', {
        allOf: [{ type: 'call', name: 'input', afterRef: 'salesLoop' }], anyOf: [],
      }),
      block('loop', 'C', {
        allOf: [{ type: 'ast_node', node: 'While', bindNode: 'salesLoop' }], anyOf: [],
      }),
    ])).toBe(false);
  });

  it('indexes selective candidates and keeps search/frontier work bounded', () => {
    const decoys = Array.from({ length: 1000 }, (_, index) => ({
      id: `decoy-${index}`,
      occurrenceId: `occ-decoy-${index}`,
      type: 'call',
      callName: 'print',
      ancestors: [],
    }));
    const blocks = [block('read', 'B', {
      allOf: [{ type: 'call', name: 'input', targetBind: 'sale' }],
      anyOf: [],
    })];
    const facts = [...decoys, {
      id: 'input', occurrenceId: 'occ-input', type: 'call', callName: 'input', target: 'sale', ancestors: [],
    }];

    const result = matchStructuralBlocks(blocks, facts, {
      maxSearchStates: 100,
      maxFrontier: 16,
    });

    expect(result.matchedBlockIds).toEqual(['read']);
    expect(result.diagnostics).toMatchObject({ limitExceeded: false });
    expect(result.diagnostics.candidateChecks).toBeLessThan(20);
    expect(result.diagnostics.exploredStates).toBeLessThanOrEqual(100);
    expect(result.diagnostics.frontierPeak).toBeLessThanOrEqual(16);
  });
});
