<script setup>
import { ref } from 'vue';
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

function showEvaluatorAccess() { currentView.value = 'evaluator-access'; }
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

function setPracticeAnswerModes(modes) {
  practiceAnswerModes.value = Array.isArray(modes) ? modes : [];
  if (!practiceAnswerModes.value.some(({ value }) => value === practiceAnswerMode.value)) {
    practiceAnswerMode.value = practiceAnswerModes.value[0]?.value || 'code';
  }
}
</script>

<template>
  <main class="app-shell">
    <header class="topbar">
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
        <button class="nav-button" type="button" @click="showEvaluatorAccess">Acessar avaliação</button>
      </nav>
    </header>

    <CatalogView
      v-if="currentView === 'catalog'"
      :api="api"
      @open-exercise="openExercise"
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
