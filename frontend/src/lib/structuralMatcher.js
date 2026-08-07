const requirementFields = {
  ast_node: new Set(['type', 'node', 'bindNode', 'insideRef', 'role']),
  comparison: new Set([
    'type', 'name', 'constant', 'variableBind', 'variableRef', 'ownerRef', 'insideRef',
  ]),
  call: new Set(['type', 'name', 'targetBind', 'targetRef', 'insideRef', 'role']),
  assignment: new Set(['type', 'targetBind', 'targetRef', 'constant', 'insideRef']),
  accumulation: new Set([
    'type', 'targetBind', 'targetRef', 'sourceBind', 'sourceRef', 'insideRef', 'form',
  ]),
  operator: new Set(['type', 'name', 'insideRef']),
  output_text: new Set(['type', 'value']),
};

const requiredFields = {
  ast_node: 'node',
  comparison: 'name',
  call: 'name',
  operator: 'name',
  output_text: 'value',
};

const referenceFields = new Set([
  'bindNode',
  'insideRef',
  'variableBind',
  'variableRef',
  'ownerRef',
  'targetBind',
  'targetRef',
  'sourceBind',
  'sourceRef',
]);

const operatorAliases = {
  Eq: '==',
  NotEq: '!=',
  Lt: '<',
  LtE: '<=',
  Gt: '>',
  GtE: '>=',
  Add: '+',
  Sub: '-',
  Mult: '*',
  Div: '/',
  Mod: '%',
};

export function matchStructuralBlocks(blocks = [], facts = []) {
  const initialState = {
    bindings: {},
    nodeBindings: {},
    usedFactIds: new Set(),
    matchedBlockIds: [],
  };
  const blockList = Array.isArray(blocks) ? blocks : [];
  const candidates = Array.isArray(facts) ? facts : [];
  const invalidReasons = {};
  let frontier = [initialState];

  for (const block of blockList) {
    const invalidReason = validateRubric(block?.rubric);
    if (invalidReason) {
      invalidReasons[block?.id] = invalidReason;
      continue;
    }

    const nextFrontier = [];
    for (const state of frontier) {
      const matches = matchRubric(block.rubric, candidates, cloneState(state));
      matches.forEach((matched) => {
        nextFrontier.push({
          ...matched,
          matchedBlockIds: [...state.matchedBlockIds, block.id],
        });
      });
      nextFrontier.push(state);
    }
    frontier = dedupeStates(nextFrontier);
  }

  const state = selectBestState(frontier);
  const matchedBlockIdSet = new Set(state.matchedBlockIds);
  const failures = {};
  blockList.forEach((block) => {
    if (!matchedBlockIdSet.has(block.id)) {
      failures[block.id] = invalidReasons[block.id] || 'no compatible fact combination';
    }
  });

  return {
    matchedBlockIds: state.matchedBlockIds,
    bindings: state.bindings,
    usedFactIds: [...state.usedFactIds],
    failures,
  };
}

function matchRubric(rubric, facts, state) {
  const rootStates = matchAll(rubric.allOf, facts, state);
  if (rubric.anyOf.length === 0) {
    return rootStates;
  }

  const matches = [];
  for (const rootState of rootStates) {
    for (const alternative of rubric.anyOf) {
      matches.push(...matchAll(alternative.allOf, facts, cloneState(rootState)));
    }
  }
  return matches;
}

function matchAll(requirements, facts, state, index = 0) {
  if (index === requirements.length) {
    return [state];
  }

  const matches = [];
  for (const fact of facts) {
    if (!isUsableFact(fact) || state.usedFactIds.has(fact.id)) {
      continue;
    }

    for (const candidateState of matchRequirement(requirements[index], fact, state)) {
      candidateState.usedFactIds.add(fact.id);
      matches.push(...matchAll(requirements, facts, candidateState, index + 1));
    }
  }
  return matches;
}

function dedupeStates(states) {
  const seen = new Set();
  return states.filter((state) => {
    const key = stateKey(state);
    if (seen.has(key)) {
      return false;
    }
    seen.add(key);
    return true;
  });
}

function stateKey(state) {
  return JSON.stringify([
    Object.entries(state.bindings).sort(([left], [right]) => left.localeCompare(right)),
    Object.entries(state.nodeBindings).sort(([left], [right]) => left.localeCompare(right)),
    [...state.usedFactIds].sort(),
    state.matchedBlockIds,
  ]);
}

function selectBestState(states) {
  return states.reduce((best, state) => (
    state.matchedBlockIds.length > best.matchedBlockIds.length ? state : best
  ));
}

function matchRequirement(requirement, fact, state) {
  if (requirement.type !== fact.type || !matchesExactFields(requirement, fact, state)) {
    return [];
  }

  let states = [cloneState(state)];
  states = bindSingleValue(states, requirement.targetBind, requirement.targetRef, fact.target);
  states = bindSingleValue(states, requirement.variableBind, requirement.variableRef, fact.target);
  states = bindSourceValue(states, requirement.sourceBind, requirement.sourceRef, fact.sources);
  states = bindNode(states, requirement.bindNode, fact.id);
  return states;
}

function matchesExactFields(requirement, fact, state) {
  if (requirement.type === 'ast_node' && requirement.node !== fact.node) {
    return false;
  }
  if (requirement.type === 'call' && requirement.name !== fact.callName) {
    return false;
  }
  if (
    (requirement.type === 'comparison' || requirement.type === 'operator')
    && canonicalOperator(requirement.name) !== canonicalOperator(fact.operator)
  ) {
    return false;
  }
  if (requirement.type === 'output_text' && requirement.value !== fact.outputText) {
    return false;
  }
  if (hasOwn(requirement, 'constant') && !sameValue(requirement.constant, fact.constant)) {
    return false;
  }
  if (hasOwn(requirement, 'role') && requirement.role !== fact.role) {
    return false;
  }
  if (hasOwn(requirement, 'form') && requirement.form !== fact.form) {
    return false;
  }
  if (hasOwn(requirement, 'ownerRef')) {
    const ownerId = state.nodeBindings[requirement.ownerRef];
    if (!hasOwn(state.nodeBindings, requirement.ownerRef) || fact.ownerId !== ownerId) {
      return false;
    }
  }
  if (hasOwn(requirement, 'insideRef')) {
    const ancestorId = state.nodeBindings[requirement.insideRef];
    if (
      !hasOwn(state.nodeBindings, requirement.insideRef)
      || !Array.isArray(fact.ancestors)
      || !fact.ancestors.includes(ancestorId)
    ) {
      return false;
    }
  }
  return true;
}

function bindSingleValue(states, bindName, refName, value) {
  if (bindName === undefined && refName === undefined) {
    return states;
  }
  if (typeof value !== 'string' || !value) {
    return [];
  }

  return states.filter((state) => {
    if (bindName !== undefined) {
      if (hasOwn(state.bindings, bindName)) {
        if (state.bindings[bindName] !== value) {
          return false;
        }
      } else {
        state.bindings[bindName] = value;
      }
    }
    if (refName !== undefined && (
      !hasOwn(state.bindings, refName) || state.bindings[refName] !== value
    )) {
      return false;
    }
    return true;
  });
}

function bindSourceValue(states, bindName, refName, sources) {
  if (bindName === undefined && refName === undefined) {
    return states;
  }
  if (!Array.isArray(sources)) {
    return [];
  }

  const uniqueSources = [...new Set(sources.filter((source) => typeof source === 'string' && source))];
  const matched = [];
  for (const state of states) {
    if (bindName === undefined) {
      matched.push(state);
    } else if (hasOwn(state.bindings, bindName)) {
      if (uniqueSources.includes(state.bindings[bindName])) {
        matched.push(state);
      }
    } else {
      uniqueSources.forEach((source) => {
        const next = cloneState(state);
        next.bindings[bindName] = source;
        matched.push(next);
      });
    }
  }
  return matched.filter((state) => refName === undefined || (
    hasOwn(state.bindings, refName) && uniqueSources.includes(state.bindings[refName])
  ));
}

function bindNode(states, bindName, factId) {
  if (bindName === undefined) {
    return states;
  }

  return states.filter((state) => {
    if (hasOwn(state.nodeBindings, bindName)) {
      return state.nodeBindings[bindName] === factId;
    }
    state.nodeBindings[bindName] = factId;
    return true;
  });
}

function validateRubric(rubric) {
  if (!rubric || typeof rubric !== 'object' || Array.isArray(rubric)) {
    return 'malformed structural rubric';
  }
  if (hasOwn(rubric, 'acceptedEvidence')) {
    return 'legacy rubric is not supported';
  }
  if (Object.keys(rubric).some((field) => !['allOf', 'anyOf'].includes(field))) {
    return 'unknown structural rubric field';
  }
  if (!Array.isArray(rubric.allOf) || !Array.isArray(rubric.anyOf)) {
    return 'malformed structural rubric groups';
  }
  if (rubric.allOf.length === 0 && rubric.anyOf.length === 0) {
    return 'empty structural rubric';
  }

  for (const requirement of rubric.allOf) {
    const reason = validateRequirement(requirement);
    if (reason) {
      return reason;
    }
  }
  for (const alternative of rubric.anyOf) {
    if (
      !alternative
      || typeof alternative !== 'object'
      || Array.isArray(alternative)
      || Object.keys(alternative).some((field) => field !== 'allOf')
      || !Array.isArray(alternative.allOf)
      || alternative.allOf.length === 0
    ) {
      return 'malformed structural alternative';
    }
    for (const requirement of alternative.allOf) {
      const reason = validateRequirement(requirement);
      if (reason) {
        return reason;
      }
    }
  }
  return '';
}

function validateRequirement(requirement) {
  if (!requirement || typeof requirement !== 'object' || Array.isArray(requirement)) {
    return 'malformed structural requirement';
  }
  const allowedFields = requirementFields[requirement.type];
  if (!allowedFields) {
    return 'unknown structural requirement type';
  }
  if (Object.keys(requirement).some((field) => !allowedFields.has(field))) {
    return 'unknown structural requirement field';
  }

  const requiredField = requiredFields[requirement.type];
  if (requiredField && !isNonEmptyString(requirement[requiredField])) {
    return 'missing structural requirement field';
  }
  for (const field of referenceFields) {
    if (hasOwn(requirement, field) && !isNonEmptyString(requirement[field])) {
      return 'malformed structural binding';
    }
  }
  if (hasOwn(requirement, 'role') && !isNonEmptyString(requirement.role)) {
    return 'malformed structural role';
  }
  if (hasOwn(requirement, 'form') && !isNonEmptyString(requirement.form)) {
    return 'malformed structural form';
  }
  if (hasOwn(requirement, 'constant') && !isScalar(requirement.constant)) {
    return 'malformed structural constant';
  }
  return '';
}

function canonicalOperator(value) {
  return operatorAliases[value] || value;
}

function sameValue(expected, actual) {
  return typeof expected === typeof actual && Object.is(expected, actual);
}

function cloneState(state) {
  return {
    bindings: { ...state.bindings },
    nodeBindings: { ...state.nodeBindings },
    usedFactIds: new Set(state.usedFactIds),
    matchedBlockIds: [...state.matchedBlockIds],
  };
}

function isUsableFact(fact) {
  return Boolean(
    fact
    && typeof fact === 'object'
    && !Array.isArray(fact)
    && isNonEmptyString(fact.id)
    && requirementFields[fact.type]
  );
}

function isNonEmptyString(value) {
  return typeof value === 'string' && value.trim().length > 0;
}

function isScalar(value) {
  return value === null || ['string', 'number', 'boolean'].includes(typeof value);
}

function hasOwn(object, field) {
  return Object.prototype.hasOwnProperty.call(object, field);
}
