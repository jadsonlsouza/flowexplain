<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue';
import { ApiClient } from './api/client.js';
import CatalogView from './views/CatalogView.vue';
import CreateExerciseView from './views/CreateExerciseView.vue';
import CsvImportView from './views/CsvImportView.vue';
import EvaluatorCampaignView from './views/EvaluatorCampaignView.vue';
import EvaluatorAccessView from './views/EvaluatorAccessView.vue';
import EvaluatorReviewView from './views/EvaluatorReviewView.vue';
import PracticeView from './views/PracticeView.vue';
import ReviewDraftView from './views/ReviewDraftView.vue';

const api = new ApiClient();
const currentView = ref('catalog');
const currentDraft = ref(null);
const selectedExerciseId = ref(null);
const practiceAnswerMode = ref('code');
const practiceAnswerModes = ref([]);
const evaluatorSession = ref(null);
const evaluatorProgress = ref(null);
const isEvaluatorPublic = ref(false);
const EVALUATOR_PUBLIC_HASH = '#/avaliar';

function syncRouteFromHash() {
  const evaluatorRoute = window.location.hash === EVALUATOR_PUBLIC_HASH;
  isEvaluatorPublic.value = evaluatorRoute;
  if (evaluatorRoute && !['evaluator-access', 'evaluator-review'].includes(currentView.value)) {
    currentView.value = 'evaluator-access';
  }
  if (!evaluatorRoute && ['evaluator-access', 'evaluator-review'].includes(currentView.value)) {
    showCatalog();
  }
}

function showCatalog() {
  currentView.value = 'catalog';
  currentDraft.value = null;
  selectedExerciseId.value = null;
  practiceAnswerMode.value = 'code';
  practiceAnswerModes.value = [];
}

function showCreate() {
  currentView.value = 'create';
}

function showCsvImport() {
  currentView.value = 'evaluator-import';
}

function showEvaluatorCampaigns() {
  currentView.value = 'evaluator-campaigns';
}

function showEvaluatorAccess() {
  if (window.location.hash !== EVALUATOR_PUBLIC_HASH) {
    window.location.hash = EVALUATOR_PUBLIC_HASH;
  }
  syncRouteFromHash();
}
function openEvaluatorSession(payload) {
  evaluatorSession.value = payload.session;
  evaluatorProgress.value = payload.progress;
  currentView.value = 'evaluator-review';
}

function reviewDraft(draft) {
  currentDraft.value = draft;
  currentView.value = 'review';
}

function openExercise(exerciseId) {
  selectedExerciseId.value = exerciseId;
  practiceAnswerMode.value = 'code';
  practiceAnswerModes.value = [];
  currentView.value = 'practice';
}

async function editExercise(exerciseId) {
  try {
    currentDraft.value = await api.getExercise(exerciseId);
    currentView.value = 'review';
  } catch {
    currentView.value = 'catalog';
  }
}

function setPracticeAnswerModes(modes) {
  practiceAnswerModes.value = Array.isArray(modes) ? modes : [];
  if (!practiceAnswerModes.value.some(({ value }) => value === practiceAnswerMode.value)) {
    practiceAnswerMode.value = practiceAnswerModes.value[0]?.value || 'code';
  }
}

onMounted(() => {
  syncRouteFromHash();
  window.addEventListener('hashchange', syncRouteFromHash);
});

onBeforeUnmount(() => {
  window.removeEventListener('hashchange', syncRouteFromHash);
});
</script>

<template>
  <main class="app-shell">
    <header v-if="!isEvaluatorPublic" class="topbar">
      <div>
        <p class="eyebrow">Fluxograma Live</p>
        <h1>Exercícios Python com fluxograma vivo</h1>
      </div>
      <nav class="topnav" aria-label="Navegação principal">
        <button class="nav-button" type="button" data-testid="nav-catalog" @click="showCatalog">
          Catálogo
        </button>
        <select
          v-if="currentView === 'practice' && practiceAnswerModes.length > 1"
          v-model="practiceAnswerMode"
          data-testid="app-answer-mode-select"
          class="topnav-select"
          aria-label="Modo de resposta"
        >
          <option v-for="mode in practiceAnswerModes" :key="mode.value" :value="mode.value">
            {{ mode.label }}
          </option>
        </select>
        <button class="nav-button" type="button" data-testid="nav-create" @click="showCreate">
          Criar exercício
        </button>
        <button class="nav-button" type="button" data-testid="nav-evaluator-import" @click="showCsvImport">
          Importar questões
        </button>
        <button class="nav-button" type="button" data-testid="nav-evaluator-campaigns" @click="showEvaluatorCampaigns">
          Avaliações
        </button>
        <a class="nav-button" :href="EVALUATOR_PUBLIC_HASH">Acessar avaliação</a>
      </nav>
    </header>
    <header v-else class="topbar evaluator-public-topbar">
      <div>
        <p class="eyebrow">Fluxograma Live</p>
        <h1>Avaliação de fluxogramas</h1>
      </div>
    </header>

    <CatalogView
      v-if="currentView === 'catalog'"
      :api="api"
      @open-exercise="openExercise"
      @edit-exercise="editExercise"
    />
    <CreateExerciseView
      v-else-if="currentView === 'create'"
      :api="api"
      @draft-created="reviewDraft"
    />
    <CsvImportView
      v-else-if="currentView === 'evaluator-import'"
      :api="api"
    />
    <EvaluatorCampaignView
      v-else-if="currentView === 'evaluator-campaigns'"
      :api="api"
    />
    <EvaluatorAccessView v-else-if="currentView === 'evaluator-access'" :api="api" @opened="openEvaluatorSession" />
    <EvaluatorReviewView v-else-if="currentView === 'evaluator-review' && evaluatorSession && evaluatorProgress" :api="api" :session="evaluatorSession" :initial-progress="evaluatorProgress" />
    <ReviewDraftView
      v-else-if="currentView === 'review' && currentDraft"
      :api="api"
      :draft="currentDraft"
      @approved="showCatalog"
      @saved="reviewDraft"
      @cancelled="showCatalog"
    />
    <PracticeView
      v-else
      :api="api"
      :exercise-id="selectedExerciseId"
      :answer-mode="practiceAnswerMode"
      @answer-modes="setPracticeAnswerModes"
      @update:answer-mode="practiceAnswerMode = $event"
    />
  </main>
</template>
