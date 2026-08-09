const occurrenceFields = new Set([
  'bindOccurrence',
  'insideRef',
  'parentRef',
  'outsideRef',
  'beforeRef',
  'afterRef',
]);

const requirementFields = {
  ast_node: new Set(['type', 'node', 'bindNode', ...occurrenceFields]),
  comparison: new Set([
    'type', 'name', 'constant', 'variableBind', 'variableRef', 'ownerRef',
    ...occurrenceFields,
  ]),
  call: new Set(['type', 'name', 'targetBind', 'targetRef', ...occurrenceFields]),
  assignment: new Set(['type', 'targetBind', 'targetRef', 'constant', ...occurrenceFields]),
  accumulation: new Set([
    'type', 'targetBind', 'targetRef', 'sourceBind', 'sourceRef', 'operator', 'form',
    ...occurrenceFields,
  ]),
  operator: new Set(['type', 'name', ...occurrenceFields]),
  output_text: new Set(['type', 'value', ...occurrenceFields]),
};

const requiredFields = {
  ast_node: 'node',
  comparison: 'name',
  call: 'name',
  operator: 'name',
  output_text: 'value',
};

const selectorFields = {
  assignment: new Set(['targetBind', 'targetRef', 'constant']),
  accumulation: new Set([
    'targetBind', 'targetRef', 'sourceBind', 'sourceRef', 'operator', 'form',
  ]),
};

const comparisonRequiredSelectors = new Set(['constant', 'ownerRef']);
const comparisonVariableSelectors = new Set(['variableBind', 'variableRef']);

const referenceFields = new Set([
  'bindNode',
  'bindOccurrence',
  'insideRef',
  'parentRef',
  'outsideRef',
  'beforeRef',
  'afterRef',
  'variableBind',
  'variableRef',
  'ownerRef',
  'targetBind',
  'targetRef',
  'sourceBind',
  'sourceRef',
]);

const bindingFields = new Set([
  'bindNode', 'bindOccurrence', 'variableBind', 'targetBind', 'sourceBind',
]);
const structuralReferenceFields = new Set([...referenceFields].filter((field) => !bindingFields.has(field)));

const occurrenceReferenceFields = [
  'ownerRef', 'insideRef', 'parentRef', 'outsideRef', 'beforeRef', 'afterRef',
];

const valueReferencePairs = [
  ['targetRef', 'targetBind'],
  ['variableRef', 'variableBind'],
  ['sourceRef', 'sourceBind'],
];

const astNodeNames = new Set([
  'If', 'While', 'For', 'FunctionDef', 'Return', 'Assign', 'AnnAssign', 'AugAssign', 'Expr',
]);
const comparisonOperators = new Set(['==', '!=', '<', '<=', '>', '>=']);
const arithmeticOperators = new Set(['+', '-', '*', '/', '%']);
const operatorNames = new Set([
  ...comparisonOperators,
  ...arithmeticOperators,
  ...[...arithmeticOperators].map((operator) => `${operator}=`),
]);
const accumulationForms = new Set(['augmented', 'self_add']);
const accumulationOperators = new Set(['+=', '+']);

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

const defaultLimits = {
  maxSearchStates: 10000,
  maxFrontier: 512,
};

class SearchLimitError extends Error {}

export function matchStructuralBlocks(blocks = [], facts = [], options = {}) {
  const limits = {
    maxSearchStates: positiveInteger(options.maxSearchStates, defaultLimits.maxSearchStates),
    maxFrontier: positiveInteger(options.maxFrontier, defaultLimits.maxFrontier),
  };
  const diagnostics = {
    candidateChecks: 0,
    exploredStates: 0,
    deduplicatedStates: 0,
    frontierPeak: 1,
    frontierTruncated: false,
    limitExceeded: false,
  };
  const initialState = {
    bindings: {},
    nodeBindings: {},
    usedOccurrenceIds: new Set(),
    usedFactIds: new Set(),
    matchedBlockIds: [],
  };
  const blockList = Array.isArray(blocks) ? blocks : [];
  const factIndex = buildFactIndex(facts, diagnostics);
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
      nextFrontier.push(state);
      try {
        const matches = matchRubric(
          block.rubric,
          factIndex,
          startBlockState(state),
          diagnostics,
          limits,
        );
        for (const matched of matches) {
          const committed = commitBlockState(matched);
          nextFrontier.push({
            ...committed,
            matchedBlockIds: [...state.matchedBlockIds, block.id],
          });
        }
      } catch (error) {
        if (!(error instanceof SearchLimitError)) {
          throw error;
        }
        diagnostics.limitExceeded = true;
        invalidReasons[block.id] = 'matching complexity limit exceeded';
      }
    }
    frontier = boundFrontier(
      dedupeStates(nextFrontier, diagnostics),
      limits.maxFrontier,
      diagnostics,
    );
  }

  const state = selectBestState(frontier, blockList);
  const matchedBlockIdSet = new Set(state.matchedBlockIds);
  const partialBlockIds = blockList
    .filter((block) => (
      !matchedBlockIdSet.has(block.id)
      && !invalidReasons[block.id]
      && !validateRubric(block?.rubric)
      && rubricHasPartialEvidence(block.rubric, factIndex)
    ))
    .map((block) => block.id);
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
    usedOccurrenceIds: [...state.usedOccurrenceIds],
    partialBlockIds,
    failures,
    diagnostics,
  };
}

function rubricHasPartialEvidence(rubric, factIndex) {
  const requirementGroups = [
    rubric.allOf,
    ...rubric.anyOf.map((alternative) => alternative.allOf),
  ];

  return requirementGroups.some((requirements) => (
    requirements.some((requirement) => hasPartialEvidence(requirement, factIndex))
  ));
}

function hasPartialEvidence(requirement, factIndex) {
  const facts = factIndex.byType.get(requirement.type) || [];

  if (requirement.type === 'ast_node') {
    return facts.some((fact) => (
      isControlNode(requirement.node) && isControlNode(fact.node)
    ));
  }
  if (requirement.type === 'call') {
    return facts.some((fact) => fact.callName === requirement.name);
  }
  if (requirement.type === 'assignment') {
    return facts.some((fact) => (
      !hasOwn(requirement, 'constant') || hasOwn(fact, 'constant')
    ));
  }
  if (requirement.type === 'output_text') {
    return false;
  }
  return facts.length > 0;
}

function isControlNode(nodeName) {
  return ['If', 'While', 'For'].includes(nodeName);
}

export function isCompleteStructuralRubric(rubric) {
  return validateRubric(rubric) === '';
}

export function hasCompleteStructuralBlocks(blocks) {
  if (!Array.isArray(blocks) || blocks.length === 0) {
    return false;
  }

  let availableBindings = new Set();
  for (const block of blocks) {
    if (!isCompleteStructuralRubric(block?.rubric)) {
      return false;
    }
    const afterRequired = validateRequirementGroup(block.rubric.allOf, availableBindings);
    if (!afterRequired) {
      return false;
    }
    if (block.rubric.anyOf.length === 0) {
      availableBindings = afterRequired;
      continue;
    }
    const alternatives = block.rubric.anyOf.map((alternative) => (
      validateRequirementGroup(alternative.allOf, afterRequired)
    ));
    if (alternatives.some((bindings) => bindings === null)) {
      return false;
    }
    availableBindings = intersectBindingSets(alternatives);
  }
  return true;
}

function validateRequirementGroup(requirements, availableBindings) {
  const bindings = new Set(availableBindings);
  for (const requirement of requirements) {
    for (const field of bindingFields) {
      if (hasOwn(requirement, field)) {
        bindings.add(requirement[field]);
      }
    }
    for (const field of structuralReferenceFields) {
      if (hasOwn(requirement, field) && !bindings.has(requirement[field])) {
        return null;
      }
    }
  }
  return bindings;
}

function intersectBindingSets(sets) {
  return new Set([...sets[0]].filter((value) => sets.every((set) => set.has(value))));
}

function matchRubric(rubric, factIndex, state, diagnostics, limits) {
  const groups = rubric.anyOf.length > 0
    ? rubric.anyOf.map((alternative) => [...rubric.allOf, ...alternative.allOf])
    : [rubric.allOf];
  const matches = [];

  for (const requirements of groups) {
    const entries = requirements.map((requirement, index) => ({ requirement, index }));
    matches.push(...matchAll(
      entries,
      factIndex,
      cloneState(state),
      diagnostics,
      limits,
      new Set(),
    ));
  }
  return dedupeSearchResults(matches, diagnostics);
}

function matchAll(entries, factIndex, state, diagnostics, limits, seen) {
  if (entries.length === 0) {
    return [state];
  }

  const searchKey = blockSearchKey(entries, state);
  if (seen.has(searchKey)) {
    diagnostics.deduplicatedStates += 1;
    return [];
  }
  seen.add(searchKey);

  const nextEntry = selectNextRequirement(entries, factIndex, state);
  if (!nextEntry) {
    return [];
  }
  const remaining = entries.filter((entry) => entry !== nextEntry);
  const matches = [];

  for (const fact of candidatesForRequirement(nextEntry.requirement, factIndex)) {
    const occurrenceId = occurrenceIdOf(fact);
    if (
      state.usedOccurrenceIds.has(occurrenceId)
      || state.blockFactIds.has(fact.id)
    ) {
      continue;
    }
    consumeSearchBudget(diagnostics, limits);

    for (const candidateState of matchRequirement(
      nextEntry.requirement,
      fact,
      state,
      factIndex,
    )) {
      candidateState.blockFactIds.add(fact.id);
      candidateState.blockOccurrenceIds.add(occurrenceId);
      matches.push(...matchAll(
        remaining,
        factIndex,
        candidateState,
        diagnostics,
        limits,
        seen,
      ));
    }
  }
  return matches;
}

function selectNextRequirement(entries, factIndex, state) {
  const ready = entries.filter(({ requirement }) => referencesAreBound(requirement, state));
  if (ready.length === 0) {
    return null;
  }
  ready.sort((left, right) => {
    const candidateDifference = candidateCount(left.requirement, factIndex)
      - candidateCount(right.requirement, factIndex);
    if (candidateDifference !== 0) {
      return candidateDifference;
    }
    const specificityDifference = Object.keys(right.requirement).length
      - Object.keys(left.requirement).length;
    return specificityDifference || left.index - right.index;
  });
  return ready[0];
}

function referencesAreBound(requirement, state) {
  for (const [refField, bindField] of valueReferencePairs) {
    if (!hasOwn(requirement, refField)) {
      continue;
    }
    const refName = requirement[refField];
    if (
      !hasOwn(state.bindings, refName)
      && requirement[bindField] !== refName
    ) {
      return false;
    }
  }
  return occurrenceReferenceFields.every((field) => (
    !hasOwn(requirement, field) || hasOwn(state.nodeBindings, requirement[field])
  ));
}

function matchRequirement(requirement, fact, state, factIndex) {
  if (requirement.type !== fact.type || !matchesExactFields(requirement, fact, state, factIndex)) {
    return [];
  }

  let states = [cloneState(state)];
  states = bindSingleValue(states, requirement.targetBind, requirement.targetRef, fact.target);
  states = bindSingleValue(states, requirement.variableBind, requirement.variableRef, fact.target);
  states = bindSingleValue(states, requirement.sourceBind, requirement.sourceRef, fact.source);
  states = bindOccurrence(states, requirement.bindNode, occurrenceIdOf(fact));
  states = bindOccurrence(states, requirement.bindOccurrence, occurrenceIdOf(fact));
  return states;
}

function matchesExactFields(requirement, fact, state, factIndex) {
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
  if (
    requirement.type === 'accumulation'
    && hasOwn(requirement, 'operator')
    && canonicalOperator(requirement.operator) !== canonicalOperator(fact.operator)
  ) {
    return false;
  }
  if (requirement.type === 'output_text' && requirement.value !== fact.outputText) {
    return false;
  }
  if (hasOwn(requirement, 'constant') && !sameValue(requirement.constant, fact.constant)) {
    return false;
  }
  if (hasOwn(requirement, 'form') && requirement.form !== fact.form) {
    return false;
  }
  if (hasOwn(requirement, 'ownerRef')) {
    const ownerId = state.nodeBindings[requirement.ownerRef];
    if (fact.ownerId !== ownerId) {
      return false;
    }
  }
  if (hasOwn(requirement, 'insideRef')) {
    const ancestorId = state.nodeBindings[requirement.insideRef];
    if (!Array.isArray(fact.ancestors) || !fact.ancestors.includes(ancestorId)) {
      return false;
    }
  }
  if (hasOwn(requirement, 'parentRef')) {
    const parentId = state.nodeBindings[requirement.parentRef];
    if (fact.parentId !== parentId) {
      return false;
    }
  }
  if (hasOwn(requirement, 'outsideRef')) {
    const outsideId = state.nodeBindings[requirement.outsideRef];
    if (
      occurrenceIdOf(fact) === outsideId
      || !Array.isArray(fact.ancestors)
      || fact.ancestors.includes(outsideId)
    ) {
      return false;
    }
  }
  if (hasOwn(requirement, 'beforeRef') && !isOrdered(
    fact,
    state.nodeBindings[requirement.beforeRef],
    factIndex,
    (candidateOrder, referenceOrder) => candidateOrder < referenceOrder,
  )) {
    return false;
  }
  if (hasOwn(requirement, 'afterRef') && !isOrdered(
    fact,
    state.nodeBindings[requirement.afterRef],
    factIndex,
    (candidateOrder, referenceOrder) => candidateOrder > referenceOrder,
  )) {
    return false;
  }
  return true;
}

function isOrdered(fact, referenceOccurrenceId, factIndex, predicate) {
  const candidateOrder = fact.order;
  const referenceOrder = factIndex.occurrences.get(referenceOccurrenceId)?.order;
  return Number.isFinite(candidateOrder)
    && Number.isFinite(referenceOrder)
    && predicate(candidateOrder, referenceOrder);
}

function bindSingleValue(states, bindName, refName, value) {
  if (bindName === undefined && refName === undefined) {
    return states;
  }
  if (!isNonEmptyString(value)) {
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
    return refName === undefined || (
      hasOwn(state.bindings, refName) && state.bindings[refName] === value
    );
  });
}

function bindOccurrence(states, bindName, occurrenceId) {
  if (bindName === undefined) {
    return states;
  }
  if (!isNonEmptyString(occurrenceId)) {
    return [];
  }

  return states.filter((state) => {
    if (hasOwn(state.nodeBindings, bindName)) {
      return state.nodeBindings[bindName] === occurrenceId;
    }
    state.nodeBindings[bindName] = occurrenceId;
    return true;
  });
}

function buildFactIndex(facts, diagnostics) {
  const byType = new Map();
  const byField = new Map();
  const occurrences = new Map();
  const seenFactIds = new Set();
  const candidates = Array.isArray(facts) ? facts : [];

  for (const fact of candidates) {
    if (!isUsableFact(fact)) {
      continue;
    }
    if (seenFactIds.has(fact.id)) {
      diagnostics.deduplicatedStates += 1;
      continue;
    }
    seenFactIds.add(fact.id);
    addToIndex(byType, fact.type, fact);
    indexFactFields(byField, fact);

    const occurrenceId = occurrenceIdOf(fact);
    const existing = occurrences.get(occurrenceId) || {};
    occurrences.set(occurrenceId, {
      ...existing,
      ...(Number.isFinite(fact.order) ? { order: fact.order } : {}),
    });
  }
  return { byType, byField, occurrences };
}

function indexFactFields(index, fact) {
  const fields = [];
  if (fact.type === 'ast_node') fields.push(['node', fact.node]);
  if (fact.type === 'call') fields.push(['name', fact.callName]);
  if (fact.type === 'comparison' || fact.type === 'operator' || fact.type === 'accumulation') {
    fields.push(['operator', canonicalOperator(fact.operator)]);
  }
  if (fact.type === 'output_text') fields.push(['value', fact.outputText]);
  if (fact.type === 'accumulation') fields.push(['form', fact.form]);
  if (hasOwn(fact, 'constant')) fields.push(['constant', fact.constant]);
  for (const [field, value] of fields) {
    addToIndex(index, fieldKey(fact.type, field, value), fact);
  }
}

function candidatesForRequirement(requirement, factIndex) {
  const buckets = [factIndex.byType.get(requirement.type) || []];
  for (const [field, value] of staticRequirementFields(requirement)) {
    buckets.push(factIndex.byField.get(fieldKey(requirement.type, field, value)) || []);
  }
  return buckets.reduce((smallest, bucket) => (
    bucket.length < smallest.length ? bucket : smallest
  ));
}

function candidateCount(requirement, factIndex) {
  return candidatesForRequirement(requirement, factIndex).length;
}

function staticRequirementFields(requirement) {
  const fields = [];
  if (requirement.type === 'ast_node') fields.push(['node', requirement.node]);
  if (requirement.type === 'call') fields.push(['name', requirement.name]);
  if (requirement.type === 'comparison' || requirement.type === 'operator') {
    fields.push(['operator', canonicalOperator(requirement.name)]);
  }
  if (requirement.type === 'accumulation' && hasOwn(requirement, 'operator')) {
    fields.push(['operator', canonicalOperator(requirement.operator)]);
  }
  if (requirement.type === 'output_text') fields.push(['value', requirement.value]);
  if (hasOwn(requirement, 'form')) fields.push(['form', requirement.form]);
  if (hasOwn(requirement, 'constant')) fields.push(['constant', requirement.constant]);
  return fields;
}

function addToIndex(index, key, fact) {
  const bucket = index.get(key) || [];
  bucket.push(fact);
  index.set(key, bucket);
}

function fieldKey(type, field, value) {
  return JSON.stringify([type, field, value]);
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
    if (reason) return reason;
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
      if (reason) return reason;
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
  const selectors = selectorFields[requirement.type];
  if (selectors && ![...selectors].some((field) => hasOwn(requirement, field))) {
    return 'selectorless structural requirement';
  }
  if (hasOwn(requirement, 'constant') && !isScalar(requirement.constant)) {
    return 'malformed structural constant';
  }
  if (requirement.type === 'ast_node' && !astNodeNames.has(requirement.node)) {
    return 'unsupported ast_node node';
  }
  if (requirement.type === 'comparison' && !comparisonOperators.has(requirement.name)) {
    return 'unsupported comparison operator';
  }
  if (
    requirement.type === 'comparison'
    && (
      ![...comparisonRequiredSelectors].every((field) => hasOwn(requirement, field))
      || ![...comparisonVariableSelectors].some((field) => hasOwn(requirement, field))
    )
  ) {
    return 'incomplete comparison requirement';
  }
  if (requirement.type === 'operator' && !operatorNames.has(requirement.name)) {
    return 'unsupported operator';
  }
  if (requirement.type === 'accumulation') {
    if (hasOwn(requirement, 'form') && !isNonEmptyString(requirement.form)) {
      return 'malformed structural form';
    }
    if (hasOwn(requirement, 'operator') && !isNonEmptyString(requirement.operator)) {
      return 'malformed structural operator';
    }
    if (hasOwn(requirement, 'form') && !accumulationForms.has(requirement.form)) {
      return 'unsupported accumulation form';
    }
    if (requirement.form === 'self_add' && hasOwn(requirement, 'operator') && requirement.operator !== '+') {
      return 'self_add requires the + operator';
    }
    if (requirement.form === 'augmented' && hasOwn(requirement, 'operator') && requirement.operator !== '+=') {
      return 'augmented requires the += operator';
    }
    if (hasOwn(requirement, 'operator') && !accumulationOperators.has(requirement.operator)) {
      return 'unsupported accumulation operator';
    }
  }
  return '';
}

function startBlockState(state) {
  return {
    ...cloneState(state),
    blockFactIds: new Set(),
    blockOccurrenceIds: new Set(),
  };
}

function commitBlockState(state) {
  return {
    bindings: { ...state.bindings },
    nodeBindings: { ...state.nodeBindings },
    usedOccurrenceIds: new Set([...state.usedOccurrenceIds, ...state.blockOccurrenceIds]),
    usedFactIds: new Set([...state.usedFactIds, ...state.blockFactIds]),
    matchedBlockIds: [...state.matchedBlockIds],
  };
}

function cloneState(state) {
  return {
    bindings: { ...state.bindings },
    nodeBindings: { ...state.nodeBindings },
    usedOccurrenceIds: new Set(state.usedOccurrenceIds),
    usedFactIds: new Set(state.usedFactIds),
    matchedBlockIds: [...state.matchedBlockIds],
    ...(state.blockFactIds ? { blockFactIds: new Set(state.blockFactIds) } : {}),
    ...(state.blockOccurrenceIds ? { blockOccurrenceIds: new Set(state.blockOccurrenceIds) } : {}),
  };
}

function dedupeSearchResults(states, diagnostics) {
  const seen = new Set();
  return states.filter((state) => {
    const key = blockStateKey(state);
    if (seen.has(key)) {
      diagnostics.deduplicatedStates += 1;
      return false;
    }
    seen.add(key);
    return true;
  });
}

function dedupeStates(states, diagnostics) {
  const seen = new Set();
  return states.filter((state) => {
    const key = stateKey(state);
    if (seen.has(key)) {
      diagnostics.deduplicatedStates += 1;
      return false;
    }
    seen.add(key);
    return true;
  });
}

function boundFrontier(states, maxFrontier, diagnostics) {
  let bounded = states;
  if (states.length > maxFrontier) {
    diagnostics.frontierTruncated = true;
    bounded = [...states]
      .sort((left, right) => (
        right.matchedBlockIds.length - left.matchedBlockIds.length
        || stateKey(left).localeCompare(stateKey(right))
      ))
      .slice(0, maxFrontier);
  }
  diagnostics.frontierPeak = Math.max(diagnostics.frontierPeak, bounded.length);
  return bounded;
}

function selectBestState(states, blocks) {
  const blockOrder = new Map(blocks.map((block, index) => [block.id, index]));
  return states.reduce((best, state) => {
    if (state.matchedBlockIds.length !== best.matchedBlockIds.length) {
      return state.matchedBlockIds.length > best.matchedBlockIds.length ? state : best;
    }
    const stateIndexes = state.matchedBlockIds.map((id) => blockOrder.get(id));
    const bestIndexes = best.matchedBlockIds.map((id) => blockOrder.get(id));
    for (let index = 0; index < stateIndexes.length; index += 1) {
      if (stateIndexes[index] !== bestIndexes[index]) {
        return stateIndexes[index] < bestIndexes[index] ? state : best;
      }
    }
    return best;
  });
}

function blockSearchKey(entries, state) {
  return JSON.stringify([
    entries.map((entry) => entry.index).sort((left, right) => left - right),
    sortedEntries(state.bindings),
    sortedEntries(state.nodeBindings),
    [...state.usedOccurrenceIds].sort(),
    [...state.blockFactIds].sort(),
  ]);
}

function blockStateKey(state) {
  return JSON.stringify([
    sortedEntries(state.bindings),
    sortedEntries(state.nodeBindings),
    [...state.usedOccurrenceIds].sort(),
    [...state.blockOccurrenceIds].sort(),
    [...state.blockFactIds].sort(),
  ]);
}

function stateKey(state) {
  return JSON.stringify([
    sortedEntries(state.bindings),
    sortedEntries(state.nodeBindings),
    [...state.usedOccurrenceIds].sort(),
    state.matchedBlockIds,
  ]);
}

function sortedEntries(object) {
  return Object.entries(object).sort(([left], [right]) => left.localeCompare(right));
}

function consumeSearchBudget(diagnostics, limits) {
  if (diagnostics.exploredStates >= limits.maxSearchStates) {
    throw new SearchLimitError();
  }
  diagnostics.candidateChecks += 1;
  diagnostics.exploredStates += 1;
}

function occurrenceIdOf(fact) {
  return isNonEmptyString(fact?.occurrenceId) ? fact.occurrenceId : fact?.id;
}

function isUsableFact(fact) {
  return Boolean(
    fact
    && typeof fact === 'object'
    && !Array.isArray(fact)
    && isNonEmptyString(fact.id)
    && isNonEmptyString(occurrenceIdOf(fact))
    && requirementFields[fact.type]
  );
}

function canonicalOperator(value) {
  return operatorAliases[value] || value;
}

function sameValue(expected, actual) {
  return typeof expected === typeof actual && Object.is(expected, actual);
}

function positiveInteger(value, fallback) {
  return Number.isInteger(value) && value > 0 ? value : fallback;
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
