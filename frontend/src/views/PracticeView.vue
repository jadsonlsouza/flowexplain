<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import MermaidChart from '../components/MermaidChart.vue';
import PythonEditor from '../components/PythonEditor.vue';
import StudentFlowPanel from '../components/StudentFlowPanel.vue';
import { extractAstFacts } from '../lib/astFacts.js';
import { evaluateBlocks, validateReferenceCandidate } from '../lib/liveValidator.js';
import { hasCompleteStructuralBlocks } from '../lib/structuralMatcher.js';
import { createWorkerClient } from '../lib/pyodideWorkerClient.js';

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

const ANSWER_MODES = [
  { value: 'code', label: 'Código Python' },
  { value: 'natural', label: 'Linguagem natural' },
];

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
    return ANSWER_MODES;
  }

  const configuredValues = new Set(configuredModes);
  const allowedModes = ANSWER_MODES.filter(({ value }) => configuredValues.has(value));
  return allowedModes.length ? allowedModes : ANSWER_MODES;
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
    let candidate = await props.api.createRubricCandidate(exercise.value.id);
    let referenceValidation = validateReferenceCandidate(candidate.blocks, parsedReference);

    for (let attempt = 1; !referenceValidation.valid && attempt < 3; attempt += 1) {
      candidate = await props.api.reviseRubricCandidate(
        exercise.value.id,
        candidate.token,
        referenceValidation.failures,
      );
      referenceValidation = validateReferenceCandidate(candidate.blocks, parsedReference);
    }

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
  blockExplanationError.value = '';
  if (nextNodeId !== previousNodeId) {
    blockExplanation.value = '';
    explainedBlockId.value = '';
  }
}

async function requestBlockExplanation() {
  if (!exercise.value || !selectedBlock.value || blockExplanationLoading.value) {
    return;
  }

  blockExplanationError.value = '';
  blockExplanationLoading.value = true;

  try {
    const response = await props.api.requestBlockExplanation(
      exercise.value.id,
      selectedBlock.value.id,
      {
        studentCode: studentCode.value,
        blockState: selectedBlockState.value,
      },
    );
    blockExplanation.value = response.explanation;
    explainedBlockId.value = selectedBlock.value.id;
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
          <p class="eyebrow">Fluxograma vivo</p>
          <h2>{{ exercise?.title || 'Carregando...' }}</h2>
        </div>
        <div class="stack">
          <strong>{{ completedCount }} de {{ totalBlocks }} blocos</strong>
          <button
            v-if="needsRubricUpgrade"
            data-testid="upgrade-rubrics-button"
            class="button secondary"
            type="button"
            :disabled="rubricUpgradeLoading"
            @click="upgradeRubrics"
          >
            {{ rubricUpgradeLoading ? 'Atualizando...' : 'Atualizar critérios' }}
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
      <section v-if="selectedBlock" class="block-explanation-panel" aria-live="polite">
        <div class="block-explanation-panel__header">
          <strong>{{ selectedBlock.label }}</strong>
          <button
            data-testid="explain-block-button"
            class="button secondary"
            type="button"
            :disabled="blockExplanationLoading"
            @click="requestBlockExplanation"
          >
            {{ blockExplanationLoading ? 'Explicando...' : 'Explicar bloco' }}
          </button>
        </div>
        <p
          v-if="explainedBlockId === selectedBlock.id && blockExplanation"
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
      </section>
      <p v-if="validation.error" class="status status-error">{{ validation.error }}</p>
    </aside>

    <section class="work-column panel stack">
      <article v-if="exercise" class="prompt-box">
        <h3>Enunciado</h3>
        <p>{{ exercise.prompt }}</p>
      </article>

      <template>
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
          <span>Entrada de teste</span>
          <textarea v-model="stdin" rows="5" class="code-font" />
        </label>
        <div class="stack">
          <div class="button-row">
            <button class="button secondary" type="button" :disabled="!exercise" @click="loadFirstExample">
              Carregar exemplo
            </button>
            <button class="button primary" type="button" :disabled="running || !exercise" @click="runCode">
              {{ running ? 'Rodando...' : 'Rodar' }}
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
          {{ hintLoading ? 'Pedindo...' : 'Pedir ajuda' }}
        </button>
        <button
          class="button primary"
          type="button"
          :disabled="reviewLoading || !exercise"
          @click="requestFinalReview"
        >
          {{ reviewLoading ? 'Verificando...' : 'Verificar solução' }}
        </button>
      </div>
        <p v-if="hint" class="feedback-box">{{ hint }}</p>
        <p v-if="finalReview" class="feedback-box">{{ finalReview }}</p>
      </template>
    </section>
  </section>

  <section v-else class="practice-natural-layout">
    <article v-if="exercise" class="prompt-box">
      <h3>Enunciado</h3>
      <p>{{ exercise.prompt }}</p>
    </article>

    <section class="practice-natural-response panel">
      <label class="field">
        <span>Explique sua lógica</span>
        <textarea
          v-model="naturalLanguageAnswer"
          data-testid="natural-language-answer"
          rows="10"
          placeholder="Descreva os passos, decisões e repetições..."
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
          {{ naturalLanguageLoading ? 'Avaliando...' : 'Avaliar lógica' }}
        </button>
      </div>
      <p v-if="naturalLanguageError" class="status status-error">{{ naturalLanguageError }}</p>
      <section v-if="naturalLanguageEvaluation" data-testid="natural-language-result" class="natural-language-result">
        <section data-testid="natural-language-feedback" class="natural-language-section feedback-box">
          <h3>Feedback da avaliação</h3>
          <strong>{{ naturalLanguageEvaluation.score }}% {{ naturalLanguageEvaluation.isCorrect ? 'Correta' : '' }}</strong>
          <p>{{ naturalLanguageEvaluation.feedback }}</p>
        </section>
        <section data-testid="natural-language-flow" class="natural-language-section">
          <h3>Seu fluxograma</h3>
          <MermaidChart :code="naturalLanguageEvaluation.studentMermaid" />
        </section>
      </section>
      <section v-if="naturalLanguageEvaluation?.isCorrect && exercise" data-testid="reference-flow" class="feedback-box">
        <strong>Fluxograma do gabarito</strong>
        <MermaidChart :code="exercise.mermaid" />
      </section>
    </section>
  </section>
</template>
