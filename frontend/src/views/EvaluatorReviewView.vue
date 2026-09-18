<script setup>
import { computed, ref } from 'vue';
import MermaidChart from '../components/MermaidChart.vue';

const props = defineProps({
  api: { type: Object, required: true },
  session: { type: Object, required: true },
  initialProgress: { type: Object, required: true },
});

const progress = ref(props.initialProgress);
const questionId = ref(progress.value.firstUncompletedQuestionId || progress.value.questions[0]?.id || '');
const phase = ref('overview');
const blockIndex = ref(0);
const observation = ref('');
const opinion = ref('');
const decision = ref('');
const saving = ref('');
const error = ref('');
const pendingSaveCount = ref(0);
const pendingBlockSaves = new Map();
const failedBlockSaves = new Set();
const lastQueuedPayloads = new Map();
const opinionDrafts = ref({});

const question = computed(() => progress.value.questions.find((item) => item.id === questionId.value));
const blocks = computed(() => question.value?.reviewBlocks || question.value?.blocks || []);
const block = computed(() => blocks.value[blockIndex.value]);
const saved = computed(() => Object.fromEntries((question.value?.blockReviews || []).map((item) => [item.blockId, item])));
const isSaving = computed(() => saving.value === 'Salvando...');
const canOpenBlocks = computed(() => Boolean(opinion.value.trim()) && !isSaving.value);
const canAdvanceBlock = computed(() => Boolean(decision.value));

function updateGeneralReview(review) {
  if (!question.value || !review) return;
  question.value.generalReview = {
    opinion: review.opinion,
    updatedAt: review.updatedAt,
  };
}

function updateBlockReview(review) {
  if (!question.value || !review) return;
  const reviews = question.value.blockReviews || [];
  const nextReview = {
    blockId: review.blockId,
    decision: review.decision,
    isCorrect: review.decision === 'correct',
    observation: review.observation || '',
    updatedAt: review.updatedAt,
  };
  const existingIndex = reviews.findIndex((item) => item.blockId === review.blockId);
  question.value.blockReviews = existingIndex < 0
    ? [...reviews, nextReview]
    : reviews.map((item, index) => (index === existingIndex ? nextReview : item));
}

function savedDecision(blockId) {
  const savedReview = saved.value[blockId];
  if (!savedReview) return '';
  if (savedReview.decision === 'partial') return 'incorrect';
  if (savedReview.decision) return savedReview.decision;
  return savedReview.isCorrect ? 'correct' : 'incorrect';
}

function loadQuestionOverview() {
  phase.value = 'overview';
  blockIndex.value = 0;
  opinion.value = opinionDrafts.value[questionId.value] ?? (question.value?.generalReview?.opinion || '');
  observation.value = '';
  decision.value = '';
  error.value = '';
}

function selectQuestion(nextQuestionId) {
  if (!progress.value.questions.some((item) => item.id === nextQuestionId)) return;
  opinionDrafts.value[questionId.value] = opinion.value;
  questionId.value = nextQuestionId;
  loadQuestionOverview();
}

function loadBlockReview() {
  observation.value = saved.value[block.value?.id]?.observation || '';
  decision.value = block.value ? savedDecision(block.value.id) : '';
  error.value = '';
}

function selectNode(node) {
  if (phase.value !== 'blocks') return;
  const index = blocks.value.findIndex((item) => String(item.mermaidNodeId) === String(node.nodeId));
  if (index >= 0) {
    blockIndex.value = index;
    loadBlockReview();
  }
}

async function saveOpinion() {
  if (!opinion.value.trim()) {
    error.value = 'Escreva uma avaliação geral do fluxograma antes de continuar.';
    return false;
  }
  saving.value = 'Salvando...';
  error.value = '';
  try {
    const data = await props.api.saveEvaluatorOpinion(props.session.id, question.value.id, opinion.value.trim());
    updateGeneralReview(data.review);
    opinion.value = data.review?.opinion || opinion.value.trim();
    opinionDrafts.value[question.value.id] = opinion.value;
    saving.value = 'Salvo';
    return true;
  } catch (err) {
    saving.value = '';
    error.value = err.message || 'Não foi possível salvar a avaliação geral.';
    return false;
  }
}

async function openBlockReviews() {
  if (await saveOpinion()) {
    phase.value = 'blocks';
    loadBlockReview();
  }
}

function queueDecisionSave() {
  if (!block.value || !decision.value) return;
  const exerciseId = question.value.id;
  const blockId = block.value.id;
  const payload = { decision: decision.value, observation: observation.value };
  const saveKey = `${exerciseId}:${blockId}`;
  const payloadKey = JSON.stringify(payload);
  if (lastQueuedPayloads.get(saveKey) === payloadKey) {
    return pendingBlockSaves.get(blockId);
  }
  lastQueuedPayloads.set(saveKey, payloadKey);
  updateBlockReview({ blockId, ...payload });
  failedBlockSaves.delete(blockId);
  const previousSave = pendingBlockSaves.get(blockId) || Promise.resolve();
  pendingSaveCount.value += 1;
  saving.value = 'Salvando...';
  error.value = '';
  const request = previousSave
    .catch(() => undefined)
    .then(() => props.api.saveEvaluatorBlockReview(
      props.session.id,
      exerciseId,
      blockId,
      payload,
    ))
    .then((data) => {
      if (lastQueuedPayloads.get(saveKey) === payloadKey) updateBlockReview(data.review);
      failedBlockSaves.delete(blockId);
      return data;
    })
    .catch((err) => {
      failedBlockSaves.add(blockId);
      if (lastQueuedPayloads.get(saveKey) === payloadKey) lastQueuedPayloads.delete(saveKey);
      error.value = err.message || 'Não foi possível salvar esta avaliação.';
      return null;
    })
    .finally(() => {
      pendingSaveCount.value -= 1;
      if (pendingBlockSaves.get(blockId) === request) pendingBlockSaves.delete(blockId);
      saving.value = pendingSaveCount.value > 0 ? 'Salvando...' : 'Salvo';
    });
  pendingBlockSaves.set(blockId, request);
  return request;
}

function saveDecision() {
  queueDecisionSave();
}

async function next() {
  if (!decision.value) {
    error.value = 'Selecione correto ou incorreto para continuar.';
    return;
  }
  const pendingSave = queueDecisionSave();
  if (blockIndex.value < blocks.value.length - 1) {
    blockIndex.value += 1;
    loadBlockReview();
    return;
  }
  saving.value = 'Salvando...';
  error.value = '';
  try {
    if (pendingSave) await pendingSave;
    await Promise.all([...pendingBlockSaves.values()]);
    if (failedBlockSaves.size) {
      saving.value = '';
      error.value = 'Não foi possível salvar uma das avaliações. Tente novamente antes de concluir.';
      return;
    }
    const data = await props.api.completeEvaluatorQuestion(props.session.id, question.value.id);
    if (data.completion) {
      question.value.completedAt = data.completion.completedAt;
      questionId.value = data.completion.nextQuestionId || '';
    } else {
      progress.value = data.progress;
      questionId.value = data.progress.nextQuestionId || '';
    }
    saving.value = '';
    if (questionId.value) loadQuestionOverview();
  } catch (err) {
    saving.value = '';
    error.value = err.message || 'Avalie todos os blocos antes de concluir.';
  }
}

function previous() {
  if (blockIndex.value > 0) {
    blockIndex.value -= 1;
    loadBlockReview();
    return;
  }
  loadQuestionOverview();
}
</script>

<template>
  <section v-if="question" class="evaluator-review">
    <nav class="question-navigator" aria-label="Navegação de questões">
      <span class="question-navigator__label">Questões</span>
      <div class="question-navigator__items">
        <button
          v-for="(item, index) in progress.questions"
          :key="item.id"
          :data-testid="`evaluator-question-nav-${item.id}`"
          class="question-navigator__item"
          :class="{ 'is-current': item.id === questionId, 'is-completed': Boolean(item.completedAt) }"
          type="button"
          :aria-current="item.id === questionId ? 'page' : undefined"
          :aria-label="`Questão ${index + 1}: ${item.title}${item.completedAt ? ', concluída' : ''}`"
          @click="selectQuestion(item.id)"
        >
          {{ index + 1 }}
        </button>
      </div>
    </nav>
    <section class="panel stack evaluator-assessment">
      <div class="section-heading">
        <p class="eyebrow">Questão em avaliação</p>
        <h2>{{ question.title }}</h2>
      </div>
      <div class="prompt-box">
        <h3>Enunciado</h3>
        <p>{{ question.prompt }}</p>
      </div>
      <pre class="reference-code">{{ question.referenceCode }}</pre>

      <template v-if="phase === 'overview'">
        <div class="section-heading compact-heading">
          <p class="eyebrow">Etapa 1 de 2</p>
          <h2>Avaliação geral do fluxograma</h2>
          <p class="muted">Observe o fluxo completo antes de avaliar cada explicação.</p>
        </div>
        <label class="field">
          <span>Avaliação geral</span>
          <textarea
            v-model="opinion"
            data-testid="general-review-opinion"
            rows="7"
            placeholder="Descreva se o fluxograma representa corretamente a solução."
          />
        </label>
        <p class="field-note">Resposta obrigatória para seguir para as explicações.</p>
        <p v-if="error" class="status status-error">{{ error }}</p>
        <p class="muted">{{ saving }}</p>
        <div class="button-row">
          <button
            class="button primary"
            data-testid="general-review-next"
            type="button"
            :disabled="!canOpenBlocks"
            @click="openBlockReviews"
          >
            Avaliar explicações
          </button>
        </div>
      </template>

      <template v-else>
        <section data-testid="block-review" class="stack">
          <div class="section-heading compact-heading">
            <p class="eyebrow">Etapa 2 de 2 · Bloco {{ blockIndex + 1 }} de {{ blocks.length }}</p>
            <h2>{{ block?.label }}</h2>
          </div>
          <div data-testid="block-purpose" class="explanation-part">
            <h3>O que este passo resolve</h3>
            <p>{{ block?.explanation?.summary || 'Explicação ainda indisponível.' }}</p>
          </div>
          <div class="explanation-part">
            <h3>Trecho do código gabarito</h3>
            <pre data-testid="block-code" class="reference-code">{{ block?.explanation?.pythonSnippet || '' }}</pre>
          </div>
          <div class="explanation-part">
            <h3>Passo a passo</h3>
            <ol class="explanation-steps">
              <li v-for="step in block?.explanation?.steps || []" :key="step">{{ step }}</li>
            </ol>
          </div>
          <fieldset class="decision-group">
            <legend>Avaliação da explicação</legend>
            <label class="decision-option">
              <input v-model="decision" type="radio" value="correct" @change="saveDecision" />
              <span>Correto</span>
            </label>
            <label class="decision-option">
              <input v-model="decision" type="radio" value="incorrect" @change="saveDecision" />
              <span>Incorreto</span>
            </label>
          </fieldset>
          <label class="field">
            <span>Observação opcional</span>
            <textarea v-model="observation" rows="4" placeholder="Registre um detalhe que ajude a revisar esta explicação." />
          </label>
          <p class="muted">{{ saving }}</p>
          <p v-if="error" class="status status-error">{{ error }}</p>
          <div class="button-row">
            <button class="button secondary" type="button" @click="previous">Anterior</button>
            <button data-testid="block-next" class="button primary" type="button" :disabled="!canAdvanceBlock" @click="next">
              {{ blockIndex === blocks.length - 1 ? 'Concluir questão' : 'Próximo' }}
            </button>
          </div>
        </section>
      </template>
    </section>

    <aside class="panel stack evaluator-flow-panel">
      <div class="section-heading compact-heading">
        <p class="eyebrow">Fluxograma do gabarito</p>
        <h2>{{ phase === 'overview' ? 'Visão completa' : 'Bloco em análise' }}</h2>
      </div>
      <MermaidChart
        :code="question.mermaid"
        :active-node-id="phase === 'blocks' ? block?.mermaidNodeId : ''"
        @node-click="selectNode"
      />
    </aside>
  </section>
  <section v-else class="panel">
    <h2>Avaliação concluída</h2>
    <p>Suas respostas foram salvas.</p>
  </section>
</template>
