<script setup>
import { computed, onMounted, ref } from 'vue';
import { RefreshCw, Trash2 } from 'lucide-vue-next';

const props = defineProps({ api: { type: Object, required: true } });
const exercises = ref([]);
const batches = ref([]);
const selectedIds = ref([]);
const batchName = ref('');
const createdBatch = ref(null);
const randomBatch = ref({ name: '', reviewerCount: 1, questionsPerReviewer: 1 });
const generatedRandomBatches = ref([]);
const error = ref('');
const loading = ref(false);
const refreshingBatches = ref(false);
const refreshError = ref('');

const selectedCount = computed(() => selectedIds.value.length);

async function load() {
  loading.value = true;
  error.value = '';
  try {
    [exercises.value, batches.value] = await Promise.all([
      props.api.listEvaluatorExercises(),
      props.api.listEvaluatorBatches(),
    ]);
  } catch (err) {
    error.value = err.message || 'Não foi possível carregar as avaliações.';
  } finally {
    loading.value = false;
  }
}

async function refreshBatches() {
  refreshingBatches.value = true;
  refreshError.value = '';
  try {
    batches.value = await props.api.listEvaluatorBatches();
  } catch (err) {
    refreshError.value = err.message || 'Não foi possível atualizar o progresso.';
  } finally {
    refreshingBatches.value = false;
  }
}

async function createBatch() {
  if (!batchName.value.trim() || !selectedIds.value.length) return;
  loading.value = true;
  error.value = '';
  try {
    createdBatch.value = await props.api.createEvaluatorBatch({
      name: batchName.value.trim(),
      exerciseIds: selectedIds.value,
    });
    batchName.value = '';
    selectedIds.value = [];
    batches.value = await props.api.listEvaluatorBatches();
  } catch (err) {
    error.value = err.message || 'Não foi possível criar o lote.';
  } finally {
    loading.value = false;
  }
}

async function createRandomBatches() {
  const payload = {
    name: randomBatch.value.name.trim(),
    reviewerCount: Number(randomBatch.value.reviewerCount),
    questionsPerReviewer: Number(randomBatch.value.questionsPerReviewer),
  };
  if (!payload.name || payload.reviewerCount < 1 || payload.questionsPerReviewer < 1) return;
  loading.value = true;
  error.value = '';
  try {
    generatedRandomBatches.value = await props.api.createRandomEvaluatorBatches(payload);
    randomBatch.value = { name: '', reviewerCount: 1, questionsPerReviewer: 1 };
    batches.value = await props.api.listEvaluatorBatches();
  } catch (err) {
    error.value = err.message || 'Não foi possível gerar as avaliações aleatórias.';
  } finally {
    loading.value = false;
  }
}

async function deleteBatch(batch) {
  const confirmed = window.confirm(
    `Excluir o lote "${batch.name}"? As avaliações e observações dos avaliadores deste lote serão apagadas. As questões do catálogo permanecerão disponíveis.`,
  );
  if (!confirmed) return;

  loading.value = true;
  error.value = '';
  try {
    await props.api.deleteEvaluatorBatch(batch.id);
    batches.value = batches.value.filter((item) => item.id !== batch.id);
    if (createdBatch.value?.id === batch.id) createdBatch.value = null;
  } catch (err) {
    error.value = err.message || 'Não foi possível excluir o lote.';
  } finally {
    loading.value = false;
  }
}

onMounted(load);
</script>

<template>
  <section class="stack">
    <section class="panel stack">
      <div class="section-heading">
        <p class="eyebrow">Distribuição automática</p>
        <h2>Gerar avaliações aleatórias</h2>
        <p class="muted">Cada questão será atribuída a apenas um avaliador.</p>
      </div>
      <div class="form-grid two-columns">
        <label class="field">
          <span>Nome-base da campanha</span>
          <input v-model="randomBatch.name" data-testid="random-batch-name" placeholder="Ex.: Avaliação piloto" />
        </label>
        <label class="field">
          <span>Número de avaliadores</span>
          <input v-model.number="randomBatch.reviewerCount" data-testid="random-reviewer-count" type="number" min="1" step="1" />
        </label>
        <label class="field">
          <span>Questões por avaliador</span>
          <input v-model.number="randomBatch.questionsPerReviewer" data-testid="random-questions-per-reviewer" type="number" min="1" step="1" />
        </label>
      </div>
      <p class="field-note">Serão necessárias {{ randomBatch.reviewerCount * randomBatch.questionsPerReviewer }} questões com explicações disponíveis.</p>
      <p v-if="error" class="status status-error">{{ error }}</p>
      <div class="button-row">
        <button
          data-testid="create-random-evaluator-batches"
          class="button primary"
          type="button"
          :disabled="loading || !randomBatch.name.trim() || randomBatch.reviewerCount < 1 || randomBatch.questionsPerReviewer < 1"
          @click="createRandomBatches"
        >
          Gerar códigos
        </button>
      </div>
      <div v-if="generatedRandomBatches.length" class="access-code-list">
        <div v-for="batch in generatedRandomBatches" :key="batch.id" class="access-code-box">
          <span>{{ batch.name }} · {{ batch.exerciseCount }} questão(ões)</span>
          <strong>{{ batch.accessCode }}</strong>
        </div>
      </div>
    </section>
    <section class="panel stack">
      <div class="section-heading">
        <p class="eyebrow">Avaliadores</p>
        <h2>Criar lote de avaliação</h2>
        <p class="muted">Selecione os fluxogramas que o grupo deverá revisar.</p>
      </div>
      <label class="field">
        <span>Nome do lote</span>
        <input v-model="batchName" placeholder="Ex.: Avaliação piloto - turma A" />
      </label>
      <div class="selection-list">
        <label v-for="exercise in exercises" :key="exercise.id" class="selection-row">
          <input
            v-model="selectedIds"
            :data-testid="`evaluator-exercise-${exercise.id}`"
            type="checkbox"
            :value="exercise.id"
            :disabled="!exercise.canonicalExplanationAvailable"
          />
          <span>
            <strong>{{ exercise.title }}</strong>
            <small>{{ exercise.subject?.name || exercise.subjectName || 'Sem assunto' }}</small>
            <small v-if="!exercise.canonicalExplanationAvailable">Gere novamente para incluir as explicações.</small>
          </span>
        </label>
        <p v-if="!loading && !exercises.length" class="muted">Nenhuma questão aprovada com fluxograma disponível.</p>
      </div>
      <p v-if="error" class="status status-error">{{ error }}</p>
      <div class="button-row">
        <button data-testid="create-evaluator-batch" class="button primary" type="button" :disabled="loading || !batchName.trim() || !selectedCount" @click="createBatch">
          Criar código de acesso
        </button>
        <span class="muted">{{ selectedCount }} selecionada(s)</span>
      </div>
      <div v-if="createdBatch" class="access-code-box">
        <span>Código para os avaliadores</span>
        <strong data-testid="evaluator-access-code">{{ createdBatch.accessCode }}</strong>
      </div>
    </section>
    <section class="panel stack">
      <div class="section-heading">
        <h2>Lotes criados</h2>
        <button
          data-testid="refresh-evaluator-progress"
          class="icon-button"
          type="button"
          :disabled="refreshingBatches"
          aria-label="Atualizar progresso das avaliações"
          title="Atualizar progresso das avaliações"
          @click="refreshBatches"
        >
          <RefreshCw :size="17" aria-hidden="true" />
        </button>
        <a class="button secondary download-link" :href="props.api.evaluatorAllBatchesExportUrl()">Baixar todas as avaliações</a>
      </div>
      <p v-if="refreshError" class="status status-error">{{ refreshError }}</p>
      <div class="mini-card-grid">
        <article v-for="batch in batches" :key="batch.id" class="mini-card">
          <strong>{{ batch.name }}</strong>
          <span>{{ batch.exerciseCount }} questão(ões)</span>
          <code class="code-pill">{{ batch.accessCode }}</code>
          <div v-if="batch.reviewerProgress?.length" class="evaluator-progress-list">
            <div v-for="reviewer in batch.reviewerProgress" :key="reviewer.reviewerName" class="evaluator-progress">
              <div class="evaluator-progress__heading">
                <strong>{{ reviewer.reviewerName }}</strong>
                <span>{{ reviewer.percent.toLocaleString('pt-BR') }}%</span>
              </div>
              <div
                class="evaluator-progress__track"
                role="progressbar"
                :aria-label="`Progresso de ${reviewer.reviewerName}`"
                :aria-valuenow="reviewer.percent"
                aria-valuemin="0"
                aria-valuemax="100"
              >
                <span class="evaluator-progress__fill" :class="{ 'is-complete': reviewer.percent === 100 }" :style="{ width: `${reviewer.percent}%` }" />
              </div>
              <small>{{ reviewer.completedCount }} de {{ reviewer.totalCount }} questões concluídas</small>
            </div>
          </div>
          <p v-else class="muted evaluator-progress__empty">Nenhum avaliador iniciou este lote.</p>
          <a class="button secondary download-link" :href="props.api.evaluatorBatchExportUrl(batch.id)">Baixar CSV</a>
          <button
            class="icon-button danger"
            type="button"
            :disabled="loading"
            :aria-label="`Excluir lote ${batch.name}`"
            :title="`Excluir lote ${batch.name}`"
            @click="deleteBatch(batch)"
          >
            <Trash2 :size="17" aria-hidden="true" />
          </button>
        </article>
      </div>
    </section>
  </section>
</template>
