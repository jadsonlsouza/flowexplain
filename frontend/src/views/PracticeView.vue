<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import MermaidChart from '../components/MermaidChart.vue';
import PythonEditor from '../components/PythonEditor.vue';
import StudentFlowPanel from '../components/StudentFlowPanel.vue';
import { extractAstFacts } from '../lib/astFacts.js';
import { evaluateBlocks, validateReferenceCandidate } from '../lib/liveValidator.js';
import { hasCompleteStructuralBlocks } from '../lib/structuralMatcher.js';
import { createWorkerClient } from '../lib/pyodideWorkerClient.js';
import { locale } from '../lib/locale.js';
const { t } = locale;

const props = defineProps({
  api: {
    type: Object,
    required: true,
  },
  exerciseId: {
    type: String,
    required: true,
  },
  workerClient: {
    type: Object,
    default: null,
  },
  answerMode: {
    type: String,
    default: 'code',
  },
});
const emit = defineEmits(['answer-modes', 'update:answer-mode']);

const answerModes = computed(() => [
  { value: 'code', label: t('Código Python') },
  { value: 'natural', label: t('Linguagem natural') },
]);

const exercise = ref(null);
const studentCode = ref('');
const naturalLanguageAnswer = ref('');
const naturalLanguageEvaluation = ref(null);
const naturalLanguageLoading = ref(false);
const naturalLanguageError = ref('');
const stdin = ref('');
const runResult = ref(null);
const outputText = ref('');
const hint = ref('');
const finalReview = ref('');
const hintLoading = ref(false);
const reviewLoading = ref(false);
const rubricUpgradeLoading = ref(false);
const rubricUpgradeError = ref('');
const blockExplanation = ref('');
const blockExplanationError = ref('');
const blockExplanationLoading = ref(false);
const explainedBlockId = ref('');
const running = ref(false);
const activeNode = ref(null);
const canonicalStepIndex = ref(0);
const validation = ref({
  completedBlockIds: [],
  completedNodeIds: [],
  partialBlockIds: [],
  partialNodeIds: [],
  pendingBlockIds: [],
  error: '',
});
const worker = props.workerClient || createWorkerClient();
let analyzeRequestId = 0;
let analyzeTimer = null;
const liveParseDebounceMs = 180;

const totalBlocks = computed(() => exercise.value?.blocks?.length || 0);
const completedCount = computed(() => validation.value.completedBlockIds.length);
const activeAnswerMode = computed(() => (
  props.answerMode === 'natural' ? 'natural' : 'code'
));
const availableAnswerModes = computed(() => {
  const configuredModes = exercise.value?.answerModes;
  if (!Array.isArray(configuredModes)) {
    return answerModes.value;
  }

  const configuredValues = new Set(configuredModes);
  const allowedModes = answerModes.value.filter(({ value }) => configuredValues.has(value));
  return allowedModes.length ? allowedModes : answerModes.value;
});
const needsRubricUpgrade = computed(() =>
  !hasCompleteStructuralBlocks(exercise.value?.blocks),
);
const selectedBlock = computed(() => (
  exercise.value?.blocks?.find((block) => (
    String(block.mermaidNodeId) === String(activeNode.value?.nodeId || '')
  )) || null
));
const selectedBlockState = computed(() => {
  if (!selectedBlock.value) {
    return 'pending';
  }
  if (validation.value.completedBlockIds.includes(selectedBlock.value.id)) {
    return 'completed';
  }
  if (validation.value.partialBlockIds.includes(selectedBlock.value.id)) {
    return 'partial';
  }
  return 'pending';
});
const canonicalSteps = computed(() => {
  const blockSteps = (exercise.value?.blocks || [])
    .filter((block) => block?.explanation)
    .map((block) => ({
      id: block.id,
      mermaidNodeId: block.mermaidNodeId,
      label: block.label,
      explanation: block.explanation,
    }));
  if (exercise.value?.terminalExplanation) {
    blockSteps.push({
      id: '__terminal__',
      mermaidNodeId: findTerminalNodeId(exercise.value.mermaid),
      label: t('Fim'),
      explanation: {
        ...exercise.value.terminalExplanation,
        pythonSnippet: exercise.value.terminalExplanation.finalAnswer,
      },
    });
  }
  return blockSteps;
});
const canonicalStep = computed(() => canonicalSteps.value[canonicalStepIndex.value] || null);

function findTerminalNodeId(mermaid) {
  const terminalIds = String(mermaid || '')
    .split('\n')
    .map((line) => line.match(/^\s*([A-Za-z][\w-]*)\s*\(\[/)?.[1])
    .filter(Boolean);
  return terminalIds.at(-1) || '';
}

function keepProgressWithError(message) {
  validation.value = {
    ...validation.value,
    error: message || 'Nao foi possivel analisar o codigo Python.',
  };
}

onMounted(async () => {
  exercise.value = await props.api.getExercise(props.exerciseId);
  validation.value = evaluateBlocks(exercise.value.blocks || [], {
    syntaxOk: true,
    facts: [],
  });
  showCanonicalStep(0);
  emit('answer-modes', availableAnswerModes.value);
});

async function analyzeStudentCode(code, requestId) {
  if (!exercise.value) {
    return;
  }

  let parsed;

  try {
    parsed = await worker.generateFlowTree(code);
  } catch (err) {
    if (requestId !== analyzeRequestId) {
      return;
    }
    keepProgressWithError(err.message);
    return;
  }

  if (requestId === analyzeRequestId) {
    if (!parsed?.syntaxOk) {
      keepProgressWithError(parsed?.error);
      return;
    }
    validation.value = evaluateBlocks(exercise.value.blocks || [], {
      syntaxOk: true,
      ...extractAstFacts(parsed.tree),
    });
  }
}

function scheduleStudentAnalysis(code) {
  analyzeRequestId += 1;
  const requestId = analyzeRequestId;
  if (analyzeTimer !== null) {
    clearTimeout(analyzeTimer);
  }
  analyzeTimer = setTimeout(() => {
    analyzeTimer = null;
    void analyzeStudentCode(code, requestId);
  }, liveParseDebounceMs);
}

async function analyzeStudentCodeImmediately(code) {
  if (analyzeTimer !== null) {
    clearTimeout(analyzeTimer);
    analyzeTimer = null;
  }
  analyzeRequestId += 1;
  await analyzeStudentCode(code, analyzeRequestId);
}

watch(studentCode, scheduleStudentAnalysis);
watch(naturalLanguageAnswer, () => { naturalLanguageEvaluation.value = null; naturalLanguageError.value = ''; });
watch(availableAnswerModes, (modes) => {
  emit('answer-modes', modes);
  if (!modes.some(({ value }) => value === activeAnswerMode.value)) {
    emit('update:answer-mode', modes[0].value);
  }
}, { immediate: true });

async function evaluateNaturalLanguage() {
  if (!exercise.value || !naturalLanguageAnswer.value.trim()) return;
  naturalLanguageLoading.value = true;
  naturalLanguageError.value = '';
  try { naturalLanguageEvaluation.value = await props.api.evaluateNaturalLanguage(exercise.value.id, naturalLanguageAnswer.value); }
  catch (error) { naturalLanguageError.value = error.message || 'Não foi possível avaliar a lógica.'; }
  finally { naturalLanguageLoading.value = false; }
}

async function upgradeRubrics() {
  if (!exercise.value) {
    return;
  }

  rubricUpgradeError.value = '';
  rubricUpgradeLoading.value = true;

  try {
    const parsedReference = await worker.generateFlowTree(exercise.value.referenceCode);
    const candidate = await props.api.createRubricCandidate(exercise.value.id);
    const referenceValidation = validateReferenceCandidate(candidate.blocks, parsedReference);

    if (!referenceValidation.valid) {
      rubricUpgradeError.value = `Os critérios não passaram no gabarito: ${referenceValidation.failures.map((failure) => failure.label).filter(Boolean).join(', ')}.`;
      return;
    }

    exercise.value = await props.api.commitRubricCandidate(exercise.value.id, candidate.token);
    validation.value = {
      completedBlockIds: [],
      completedNodeIds: [],
      partialBlockIds: [],
      partialNodeIds: [],
      pendingBlockIds: [],
      error: '',
    };
    await analyzeStudentCodeImmediately(studentCode.value);
  } catch (err) {
    const detail = err?.message || 'O serviço de critérios não respondeu.';
    rubricUpgradeError.value = `Não foi possível atualizar os critérios. ${detail} Tente novamente.`;
  } finally {
    rubricUpgradeLoading.value = false;
  }
}

function loadFirstExample() {
  const example = exercise.value?.examples?.[0];

  if (example) {
    stdin.value = example.stdin;
  }
}

async function runCode() {
  running.value = true;

  try {
    runResult.value = await worker.runCode(studentCode.value, stdin.value);
    outputText.value = runResult.value.stderr || runResult.value.stdout || 'Sem saída.';
  } finally {
    running.value = false;
  }
}

async function requestHint() {
  if (!exercise.value) {
    return;
  }

  hintLoading.value = true;

  try {
    const response = await props.api.requestHint(exercise.value.id, {
      studentCode: studentCode.value,
      pendingBlockIds: validation.value.pendingBlockIds,
    });
    hint.value = response.hint;
  } finally {
    hintLoading.value = false;
  }
}

function selectReferenceNode(node) {
  const nextNodeId = String(node?.nodeId || '');
  const previousNodeId = String(activeNode.value?.nodeId || '');

  activeNode.value = node;
  const stepIndex = canonicalSteps.value.findIndex(
    (step) => String(step.mermaidNodeId) === nextNodeId,
  );
  if (stepIndex >= 0) {
    canonicalStepIndex.value = stepIndex;
  }
  blockExplanationError.value = '';
  if (nextNodeId !== previousNodeId) {
    blockExplanation.value = '';
    explainedBlockId.value = '';
  }
}

function showCanonicalStep(index) {
  if (!canonicalSteps.value.length) return;
  canonicalStepIndex.value = Math.max(0, Math.min(index, canonicalSteps.value.length - 1));
  const step = canonicalSteps.value[canonicalStepIndex.value];
  activeNode.value = step.mermaidNodeId ? { nodeId: step.mermaidNodeId } : null;
  blockExplanation.value = '';
  blockExplanationError.value = '';
  explainedBlockId.value = '';
}

async function requestBlockExplanation() {
  if (!exercise.value || !selectedBlock.value || blockExplanationLoading.value) {
    return;
  }

  blockExplanationError.value = '';
  blockExplanationLoading.value = true;
  const requestedBlockId = selectedBlock.value.id;

  try {
    const response = await props.api.requestBlockExplanation(
      exercise.value.id,
      requestedBlockId,
      {
        studentCode: studentCode.value,
        blockState: selectedBlockState.value,
      },
    );
    if (selectedBlock.value?.id !== requestedBlockId) {
      return;
    }
    blockExplanation.value = response.explanation;
    explainedBlockId.value = requestedBlockId;
  } catch (_err) {
    blockExplanation.value = '';
    explainedBlockId.value = '';
    blockExplanationError.value = 'Não foi possível explicar este bloco. Tente novamente.';
  } finally {
    blockExplanationLoading.value = false;
  }
}

async function requestFinalReview() {
  if (!exercise.value) {
    return;
  }

  reviewLoading.value = true;

  try {
    const response = await props.api.requestFinalReview(exercise.value.id, {
      studentCode: studentCode.value,
      runResult: runResult.value || {},
    });
    finalReview.value = response.feedback;
  } finally {
    reviewLoading.value = false;
  }
}

onBeforeUnmount(() => {
  analyzeRequestId += 1;
  if (analyzeTimer !== null) {
    clearTimeout(analyzeTimer);
    analyzeTimer = null;
  }
  worker.terminate?.();
});
</script>

<template>
  <section v-if="activeAnswerMode === 'code'" class="practice-grid">
    <aside class="flow-column panel">
      <div class="panel-header">
        <div>
          <p class="eyebrow">{{ t('Fluxograma vivo') }}</p>
          <h2>{{ exercise?.title || t('Carregando...') }}</h2>
        </div>
        <div class="stack">
          <strong>{{ completedCount }} {{ t('de') }} {{ totalBlocks }} {{ t('blocos') }}</strong>
          <button
            v-if="needsRubricUpgrade"
            data-testid="upgrade-rubrics-button"
            class="button secondary"
            type="button"
            :disabled="rubricUpgradeLoading"
            @click="upgradeRubrics"
          >
            {{ t(rubricUpgradeLoading ? 'Atualizando...' : 'Atualizar critérios') }}
          </button>
        </div>
      </div>

      <p
        v-if="rubricUpgradeError"
        data-testid="upgrade-rubrics-error"
        class="status status-error"
        aria-live="polite"
      >
        {{ rubricUpgradeError }}
      </p>

      <div v-if="exercise" data-testid="reference-flow">
        <MermaidChart
          v-if="exercise"
          :code="exercise.mermaid"
          :completed-node-ids="validation.completedNodeIds"
          :partial-node-ids="validation.partialNodeIds"
          :active-node-id="activeNode?.nodeId || ''"
          @node-click="selectReferenceNode"
        />
      </div>
      <section
        v-if="canonicalStep || selectedBlock"
        data-testid="canonical-explanation"
        class="block-explanation-panel canonical-guide"
        aria-live="polite"
      >
        <div class="block-explanation-panel__header">
          <div>
            <p v-if="canonicalStep" class="eyebrow">{{ t('Passo') }} {{ canonicalStepIndex + 1 }} {{ t('de') }} {{ canonicalSteps.length }}</p>
            <strong>{{ canonicalStep?.label || selectedBlock?.label }}</strong>
          </div>
          <button
            v-if="selectedBlock"
            data-testid="explain-block-button"
            class="button secondary"
            type="button"
            :disabled="blockExplanationLoading"
            @click="requestBlockExplanation"
          >
            {{ t(blockExplanationLoading ? 'Explicando...' : 'Relacionar ao meu código') }}
          </button>
        </div>
        <div v-if="canonicalStep" class="canonical-guide__content">
          <div>
            <h3>{{ t('O que este passo resolve') }}</h3>
            <p>{{ canonicalStep.explanation.summary }}</p>
          </div>
          <div v-if="canonicalStep.explanation.pythonSnippet">
            <h3>{{ t('Trecho do gabarito') }}</h3>
            <pre data-testid="canonical-python-snippet" class="reference-code">{{ canonicalStep.explanation.pythonSnippet }}</pre>
          </div>
          <div>
            <h3>{{ t('Passo a passo') }}</h3>
            <ol class="explanation-steps">
              <li v-for="step in canonicalStep.explanation.steps || []" :key="step">{{ step }}</li>
            </ol>
          </div>
        </div>
        <p
          v-if="explainedBlockId === selectedBlock?.id && blockExplanation"
          data-testid="block-explanation"
          class="block-explanation-panel__text"
        >
          {{ blockExplanation }}
        </p>
        <p
          v-if="blockExplanationError"
          data-testid="block-explanation-error"
          class="status status-error"
        >
          {{ blockExplanationError }}
        </p>
        <div v-if="canonicalStep" class="button-row canonical-guide__navigation">
          <button
            data-testid="canonical-previous"
            class="button secondary"
            type="button"
            :disabled="canonicalStepIndex === 0"
            @click="showCanonicalStep(canonicalStepIndex - 1)"
          >
            {{ t('Anterior') }}
          </button>
          <button
            data-testid="canonical-next"
            class="button primary"
            type="button"
            :disabled="canonicalStepIndex === canonicalSteps.length - 1"
            @click="showCanonicalStep(canonicalStepIndex + 1)"
          >
            {{ t('Próximo') }}
          </button>
        </div>
      </section>
      <p v-if="validation.error" class="status status-error">{{ validation.error }}</p>
    </aside>

    <section class="work-column panel stack">
      <article v-if="exercise" class="prompt-box">
        <h3>{{ t('Enunciado') }}</h3>
        <p>{{ exercise.prompt }}</p>
      </article>

      <PythonEditor v-model="studentCode" />

      <StudentFlowPanel
        v-if="exercise"
        :api="api"
        :exercise="exercise"
        :student-code="studentCode"
        :worker-client="worker"
      />

      <div class="execution-grid">
        <label class="field">
          <span>{{ t('Entrada de teste') }}</span>
          <textarea v-model="stdin" rows="5" class="code-font" />
        </label>
        <div class="stack">
          <div class="button-row">
            <button class="button secondary" type="button" :disabled="!exercise" @click="loadFirstExample">
              {{ t('Carregar exemplo') }}
            </button>
            <button class="button primary" type="button" :disabled="running || !exercise" @click="runCode">
              {{ t(running ? 'Rodando...' : 'Rodar') }}
            </button>
          </div>
          <pre class="output-box">{{ outputText }}</pre>
        </div>
      </div>

      <div class="button-row">
        <button
          data-testid="hint-button"
          class="button secondary"
          type="button"
          :disabled="hintLoading || !exercise"
          @click="requestHint"
        >
          {{ t(hintLoading ? 'Pedindo...' : 'Pedir ajuda') }}
        </button>
        <button
          class="button primary"
          type="button"
          :disabled="reviewLoading || !exercise"
          @click="requestFinalReview"
        >
          {{ t(reviewLoading ? 'Verificando...' : 'Verificar solução') }}
        </button>
      </div>
      <p v-if="hint" class="feedback-box">{{ hint }}</p>
      <p v-if="finalReview" class="feedback-box">{{ finalReview }}</p>
    </section>
  </section>

  <section v-else class="practice-natural-layout">
    <article v-if="exercise" class="prompt-box">
      <h3>{{ t('Enunciado') }}</h3>
      <p>{{ exercise.prompt }}</p>
    </article>

    <section class="practice-natural-response panel">
      <label class="field">
        <span>{{ t('Explique sua lógica') }}</span>
        <textarea
          v-model="naturalLanguageAnswer"
          data-testid="natural-language-answer"
          rows="10"
          :placeholder="t('Descreva os passos, decisões e repetições...')"
        />
      </label>
      <div class="button-row">
        <button
          data-testid="evaluate-natural-language"
          class="button primary"
          type="button"
          :disabled="naturalLanguageLoading || !naturalLanguageAnswer.trim()"
          @click="evaluateNaturalLanguage"
        >
          {{ t(naturalLanguageLoading ? 'Avaliando...' : 'Avaliar lógica') }}
        </button>
      </div>
      <p v-if="naturalLanguageError" class="status status-error">{{ naturalLanguageError }}</p>
      <section v-if="naturalLanguageEvaluation" data-testid="natural-language-result" class="natural-language-result">
        <section data-testid="natural-language-feedback" class="natural-language-section feedback-box">
          <h3>{{ t('Feedback da avaliação') }}</h3>
          <strong>{{ naturalLanguageEvaluation.score }}% {{ naturalLanguageEvaluation.isCorrect ? t('Correta') : '' }}</strong>
          <p>{{ naturalLanguageEvaluation.feedback }}</p>
        </section>
        <section data-testid="natural-language-flow" class="natural-language-section">
          <h3>{{ t('Seu fluxograma') }}</h3>
          <MermaidChart :code="naturalLanguageEvaluation.studentMermaid" />
        </section>
      </section>
      <section v-if="naturalLanguageEvaluation?.isCorrect && exercise" data-testid="reference-flow" class="feedback-box">
        <strong>{{ t('Fluxograma do gabarito') }}</strong>
        <MermaidChart :code="exercise.mermaid" />
      </section>
    </section>
  </section>
</template>
