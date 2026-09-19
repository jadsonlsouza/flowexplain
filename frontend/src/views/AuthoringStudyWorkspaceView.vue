<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import VisualFlowEditor from '../components/VisualFlowEditor.vue';

const DRAFT_DELAY_MS = 700;

const props = defineProps({
  api: { type: Object, required: true },
  session: { type: Object, required: true },
  initialProgress: { type: Object, required: true },
});

const progress = ref(copyProgress(props.initialProgress));
const selectedQuestionId = ref(firstQuestionId(progress.value));
const error = ref('');
const saving = ref(false);
const starting = ref(false);
const now = ref(Date.now());
const pendingDrafts = new Map();
const unsavedDrafts = new Map();
const graph = ref(graphForQuestion(currentQuestion()));
let draftTimer = null;
let draftSavePromise = null;
let timerInterval = null;

const question = computed(() => currentQuestion());
const submission = computed(() => question.value?.submission || null);
const isCompleted = computed(() => submission.value?.status === 'completed');
const isStarted = computed(() => Boolean(submission.value?.startedAt));
const canComplete = computed(() => isStarted.value && !isCompleted.value && graph.value.nodes.length > 0 && !starting.value);
const elapsedSeconds = computed(() => secondsSince(submission.value?.startedAt, now.value));

function emptyGraph() {
  return { nodes: [], edges: [] };
}

function copyGraph(value) {
  return {
    nodes: Array.isArray(value?.nodes) ? value.nodes.map((node) => ({ ...node })) : [],
    edges: Array.isArray(value?.edges) ? value.edges.map((edge) => ({ ...edge })) : [],
  };
}

function draftStorageKey(questionId) {
  return `authoring-study-draft:${props.session.id}:${questionId}`;
}

function localDraft(questionId) {
  if (!questionId) return null;
  try {
    const stored = window.sessionStorage.getItem(draftStorageKey(questionId));
    const parsed = stored ? JSON.parse(stored) : null;
    return Array.isArray(parsed?.nodes) && Array.isArray(parsed?.edges) ? copyGraph(parsed) : null;
  } catch {
    return null;
  }
}

function persistLocalDraft(questionId, nextGraph) {
  if (!questionId) return;
  window.sessionStorage.setItem(draftStorageKey(questionId), JSON.stringify(copyGraph(nextGraph)));
}

function clearLocalDraft(questionId) {
  if (questionId) window.sessionStorage.removeItem(draftStorageKey(questionId));
}

function copyProgress(value) {
  return {
    session: value?.session ? {
      id: value.session.id,
      batchId: value.session.batchId,
      studyId: value.session.studyId,
      professorName: value.session.professorName,
    } : null,
    questions: Array.isArray(value?.questions)
      ? value.questions.map((item) => ({
        id: item.id,
        exerciseId: item.exerciseId,
        position: item.position,
        title: item.title,
        prompt: item.prompt,
        referenceCode: item.referenceCode,
        submission: copySubmission(item.submission),
      }))
      : [],
  };
}

function copySubmission(value) {
  if (!value) return null;
  return {
    id: value.id,
    status: value.status,
    graph: copyGraph(value.graph),
    startedAt: value.startedAt,
    completedAt: value.completedAt,
    durationSeconds: value.durationSeconds,
    updatedAt: value.updatedAt,
  };
}

function firstQuestionId(value) {
  return value?.questions?.find((item) => item.submission?.status !== 'completed')?.id || value?.questions?.[0]?.id || '';
}

function currentQuestion() {
  return progress.value.questions.find((item) => item.id === selectedQuestionId.value) || null;
}

function graphForQuestion(nextQuestion) {
  return copyGraph(
    unsavedDrafts.get(nextQuestion?.id)
      || localDraft(nextQuestion?.id)
      || nextQuestion?.submission?.graph
      || emptyGraph(),
  );
}

function secondsSince(startedAt, currentTime) {
  if (!startedAt) return 0;
  const started = Date.parse(startedAt);
  if (Number.isNaN(started)) return 0;
  return Math.max(0, Math.floor((currentTime - started) / 1000));
}

function formatElapsed(seconds) {
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  const remainingSeconds = seconds % 60;
  return [hours, minutes, remainingSeconds].map((item) => String(item).padStart(2, '0')).join(':');
}

function updateSubmission(questionId, nextSubmission) {
  const nextQuestion = progress.value.questions.find((item) => item.id === questionId);
  if (!nextQuestion) return;
  nextQuestion.submission = copySubmission(nextSubmission);
}

function selectQuestion(questionId) {
  if (!progress.value.questions.some((item) => item.id === questionId)) return;
  selectedQuestionId.value = questionId;
  graph.value = graphForQuestion(currentQuestion());
  error.value = '';
}

async function startQuestion() {
  if (!question.value || isStarted.value || isCompleted.value || starting.value) return;
  starting.value = true;
  error.value = '';
  try {
    const nextSubmission = await props.api.startAuthoringStudySubmission(props.session.id, question.value.id);
    updateSubmission(question.value.id, nextSubmission);
    graph.value = graphForQuestion(question.value);
  } catch (err) {
    error.value = err.message || 'Não foi possível iniciar esta questão.';
  } finally {
    starting.value = false;
  }
}

function scheduleDraft(nextGraph) {
  if (!question.value || !isStarted.value || isCompleted.value) return;
  graph.value = copyGraph(nextGraph);
  unsavedDrafts.set(question.value.id, copyGraph(nextGraph));
  pendingDrafts.set(question.value.id, copyGraph(nextGraph));
  persistLocalDraft(question.value.id, nextGraph);
  error.value = '';
  if (draftTimer) window.clearTimeout(draftTimer);
  draftTimer = window.setTimeout(() => {
    draftTimer = null;
    void flushDrafts();
  }, DRAFT_DELAY_MS);
}

async function flushDrafts() {
  if (draftTimer) {
    window.clearTimeout(draftTimer);
    draftTimer = null;
  }
  if (draftSavePromise) return draftSavePromise;
  const next = pendingDrafts.entries().next();
  if (next.done) return undefined;

  const [questionId, graphToSave] = next.value;
  pendingDrafts.delete(questionId);
  saving.value = true;
  draftSavePromise = props.api.saveAuthoringStudySubmissionDraft(props.session.id, questionId, graphToSave)
    .then((nextSubmission) => {
      updateSubmission(questionId, nextSubmission);
      unsavedDrafts.delete(questionId);
      clearLocalDraft(questionId);
    })
    .catch((err) => {
      unsavedDrafts.set(questionId, copyGraph(graphToSave));
      error.value = err.message || 'Não foi possível salvar o rascunho. Tente novamente.';
    })
    .finally(() => {
      draftSavePromise = null;
      saving.value = false;
    });

  await draftSavePromise;
  if (pendingDrafts.size) return flushDrafts();
  return undefined;
}

function retryDraft() {
  if (!question.value || !unsavedDrafts.has(question.value.id) || isCompleted.value) return;
  pendingDrafts.set(question.value.id, copyGraph(unsavedDrafts.get(question.value.id)));
  error.value = '';
  void flushDrafts();
}

async function completeQuestion() {
  if (!question.value || !canComplete.value) {
    error.value = 'Adicione ao menos um bloco ao fluxograma antes de finalizar.';
    return;
  }
  await flushDrafts();
  saving.value = true;
  error.value = '';
  try {
    const nextSubmission = await props.api.completeAuthoringStudySubmission(props.session.id, question.value.id, graph.value);
    updateSubmission(question.value.id, nextSubmission);
    unsavedDrafts.delete(question.value.id);
    pendingDrafts.delete(question.value.id);
    clearLocalDraft(question.value.id);
    graph.value = copyGraph(nextSubmission.graph);
  } catch (err) {
    error.value = err.message || 'Não foi possível finalizar o fluxograma.';
  } finally {
    saving.value = false;
  }
}

watch(
  () => props.initialProgress,
  (nextProgress) => {
    progress.value = copyProgress(nextProgress);
    selectedQuestionId.value = firstQuestionId(progress.value);
    graph.value = graphForQuestion(currentQuestion());
  },
  { deep: true },
);

onMounted(() => {
  timerInterval = window.setInterval(() => {
    now.value = Date.now();
  }, 1000);
});

onBeforeUnmount(() => {
  if (draftTimer) window.clearTimeout(draftTimer);
  if (timerInterval) window.clearInterval(timerInterval);
});
</script>

<template>
  <section v-if="question" class="authoring-study-workspace">
    <nav class="question-navigator" aria-label="Navegação de questões do estudo">
      <span class="question-navigator__label">Questões</span>
      <div class="question-navigator__items">
        <button
          v-for="(item, index) in progress.questions"
          :key="item.id"
          :data-testid="`authoring-question-nav-${item.id}`"
          class="question-navigator__item"
          :class="{ 'is-current': item.id === question.id, 'is-completed': item.submission?.status === 'completed', 'is-started': item.submission?.startedAt && item.submission?.status !== 'completed' }"
          type="button"
          :aria-current="item.id === question.id ? 'page' : undefined"
          :aria-label="`Questão ${index + 1}: ${item.title}`"
          @click="selectQuestion(item.id)"
        >
          {{ index + 1 }}
        </button>
      </div>
    </nav>

    <div class="authoring-study-workspace__layout">
      <aside class="authoring-study-workspace__context stack">
        <section class="panel stack">
          <div class="section-heading"><p class="eyebrow">Questão {{ question.position || 1 }}</p><h2>{{ question.title }}</h2></div>
          <div class="prompt-box"><h3>Enunciado</h3><p>{{ question.prompt }}</p></div>
          <section><h3>Código de referência</h3><pre class="reference-code">{{ question.referenceCode }}</pre></section>
        </section>
        <section class="panel stack">
          <div class="section-heading"><p class="eyebrow">Legenda</p><h2>Formas do fluxograma</h2></div>
          <ul class="authoring-study-workspace__legend">
            <li><strong>Início/Fim</strong><span>Marca o começo ou o encerramento.</span></li>
            <li><strong>Entrada/Saída</strong><span>Representa ler, receber, imprimir ou exibir dados.</span></li>
            <li><strong>Processamento</strong><span>Representa cálculos, atribuições e transformações.</span></li>
            <li><strong>Decisão</strong><span>Representa uma condição ou desvio de fluxo.</span></li>
          </ul>
        </section>
      </aside>

      <section class="panel stack authoring-study-workspace__editor-panel">
        <div class="section-heading split-heading">
          <div><p class="eyebrow">Seu fluxograma</p><h2>{{ isCompleted ? 'Fluxograma finalizado' : 'Construa a solução visualmente' }}</h2></div>
          <p v-if="isStarted" class="authoring-study-workspace__timer" aria-live="polite">Tempo em andamento: {{ formatElapsed(elapsedSeconds) }}</p>
        </div>
        <template v-if="!isStarted">
          <p class="muted">O cronômetro começará somente quando você clicar em iniciar. Depois, use os blocos, conexões e textos para representar a lógica da solução.</p>
          <div class="button-row"><button :data-testid="`authoring-start-${question.id}`" class="button primary" type="button" :disabled="starting" @click="startQuestion">{{ starting ? 'Iniciando...' : 'Iniciar' }}</button></div>
        </template>
        <template v-else>
          <VisualFlowEditor
            :graph="graph"
            :readonly="isCompleted"
            @update:graph="scheduleDraft"
          />
          <p v-if="saving" class="muted" aria-live="polite">Salvando rascunho...</p>
          <p v-if="error" class="status status-error">{{ error }}</p>
          <div class="button-row">
            <button v-if="unsavedDrafts.has(question.id) && !isCompleted" class="button secondary" type="button" @click="retryDraft">Tentar salvar novamente</button>
            <button :data-testid="`authoring-complete-${question.id}`" class="button primary" type="button" :disabled="!canComplete" @click="completeQuestion">Finalizar fluxograma</button>
          </div>
        </template>
      </section>
    </div>
  </section>
  <section v-else class="panel"><h2>Não há questões neste estudo.</h2></section>
</template>

<style scoped>
.authoring-study-workspace {
  display: grid;
  gap: 18px;
}

.authoring-study-workspace__layout {
  display: grid;
  grid-template-columns: minmax(280px, 0.75fr) minmax(0, 1.65fr);
  gap: 18px;
  align-items: start;
}

.authoring-study-workspace__context {
  position: sticky;
  top: 18px;
}

.authoring-study-workspace__editor-panel {
  min-width: 0;
}

.authoring-study-workspace__timer {
  margin: 0;
  color: #1d4ed8;
  font-weight: 700;
  white-space: nowrap;
}

.authoring-study-workspace__legend {
  display: grid;
  gap: 10px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.authoring-study-workspace__legend li {
  display: grid;
  gap: 2px;
}

.authoring-study-workspace__legend span {
  color: #64748b;
  font-size: 0.9rem;
}

@media (max-width: 900px) {
  .authoring-study-workspace__layout {
    grid-template-columns: 1fr;
  }

  .authoring-study-workspace__context {
    position: static;
  }
}
</style>
