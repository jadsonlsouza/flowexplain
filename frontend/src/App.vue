<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue';
import { locale } from './lib/locale.js';
import { ApiClient } from './api/client.js';
import CatalogView from './views/CatalogView.vue';
import CreateExerciseView from './views/CreateExerciseView.vue';
import CsvImportView from './views/CsvImportView.vue';
import EvaluatorCampaignView from './views/EvaluatorCampaignView.vue';
import EvaluatorAccessView from './views/EvaluatorAccessView.vue';
import EvaluatorReviewView from './views/EvaluatorReviewView.vue';
import AuthoringStudyCampaignView from './views/AuthoringStudyCampaignView.vue';
import AuthoringStudyResultsView from './views/AuthoringStudyResultsView.vue';
import AuthoringStudyReviewView from './views/AuthoringStudyReviewView.vue';
import AuthoringStudyAccessView from './views/AuthoringStudyAccessView.vue';
import AuthoringStudyWorkspaceView from './views/AuthoringStudyWorkspaceView.vue';
import PracticeView from './views/PracticeView.vue';
import ReviewDraftView from './views/ReviewDraftView.vue';

const api = new ApiClient();
const { language, setLanguage, t } = locale;
const currentView = ref('catalog');
const currentDraft = ref(null);
const selectedExerciseId = ref(null);
const practiceAnswerMode = ref('code');
const practiceAnswerModes = ref([]);
const evaluatorSession = ref(null);
const evaluatorProgress = ref(null);
const isEvaluatorPublic = ref(false);
const isAuthoringStudyPublic = ref(false);
const EVALUATOR_PUBLIC_HASH = '#/avaliar';
const AUTHORING_STUDY_PUBLIC_HASH = '#/estudo';
const AUTHORING_STUDY_ACCESS_STORAGE = 'authoring-study-access-code';
const AUTHORING_STUDY_SESSION_STORAGE = 'authoring-study-session-id';
const AUTHORING_ADMIN_KEY_STORAGE = 'authoring-study-admin-key';
const authoringAdminKey = ref(sessionStorage.getItem(AUTHORING_ADMIN_KEY_STORAGE) || '');
const selectedAuthoringStudyId = ref('');
const selectedAuthoringSubmissionId = ref('');
const authoringStudySession = ref(null);
const authoringStudyProgress = ref(null);
let authoringStudyRestoreAttempted = false;

api.setAuthoringAdminKey?.(authoringAdminKey.value);

function syncRouteFromHash() {
  const evaluatorRoute = window.location.hash === EVALUATOR_PUBLIC_HASH;
  const authoringStudyRoute = window.location.hash === AUTHORING_STUDY_PUBLIC_HASH;
  isEvaluatorPublic.value = evaluatorRoute;
  isAuthoringStudyPublic.value = authoringStudyRoute;
  if (evaluatorRoute && !['evaluator-access', 'evaluator-review'].includes(currentView.value)) {
    currentView.value = 'evaluator-access';
  }
  if (authoringStudyRoute && !['authoring-study-access', 'authoring-study-workspace'].includes(currentView.value)) {
    currentView.value = 'authoring-study-access';
  }
  if (authoringStudyRoute) void restoreAuthoringStudySession();
  if (!evaluatorRoute && !authoringStudyRoute && ['evaluator-access', 'evaluator-review', 'authoring-study-access', 'authoring-study-workspace'].includes(currentView.value)) {
    showCatalog();
  }
}

async function restoreAuthoringStudySession() {
  if (authoringStudyRestoreAttempted || authoringStudySession.value) return;
  authoringStudyRestoreAttempted = true;
  const accessCode = sessionStorage.getItem(AUTHORING_STUDY_ACCESS_STORAGE);
  const sessionId = sessionStorage.getItem(AUTHORING_STUDY_SESSION_STORAGE);
  if (!accessCode || !sessionId) return;
  try {
    api.setAuthoringStudyAccessCode(accessCode);
    const response = await api.getAuthoringStudySession(sessionId);
    authoringStudySession.value = response.progress.session;
    authoringStudyProgress.value = response.progress;
    currentView.value = 'authoring-study-workspace';
  } catch {
    sessionStorage.removeItem(AUTHORING_STUDY_SESSION_STORAGE);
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

function showAuthoringStudies() {
  currentView.value = 'authoring-campaigns';
}

function updateAuthoringAdminKey(key) {
  authoringAdminKey.value = key;
  api.setAuthoringAdminKey?.(key);
}

function openAuthoringResults(studyId) {
  selectedAuthoringStudyId.value = studyId;
  currentView.value = 'authoring-results';
}

function openAuthoringReview(submissionId) {
  selectedAuthoringSubmissionId.value = submissionId;
  currentView.value = 'authoring-review';
}

function showEvaluatorAccess() {
  if (window.location.hash !== EVALUATOR_PUBLIC_HASH) {
    window.location.hash = EVALUATOR_PUBLIC_HASH;
  }
  syncRouteFromHash();
}

function openAuthoringStudySession(payload) {
  authoringStudySession.value = payload.session;
  authoringStudyProgress.value = payload.progress;
  currentView.value = 'authoring-study-workspace';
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
    <header v-if="!isEvaluatorPublic && !isAuthoringStudyPublic" class="topbar">
      <div>
        <p class="eyebrow">Fluxograma Live</p>
        <h1>{{ t('Exercícios Python com fluxograma vivo') }}</h1>
      </div>
      <nav class="topnav" :aria-label="t('Navegação principal')">
        <button class="nav-button" type="button" data-testid="nav-catalog" @click="showCatalog">
          {{ t('Catálogo') }}
        </button>
        <select
          v-if="currentView === 'practice' && practiceAnswerModes.length > 1"
          v-model="practiceAnswerMode"
          data-testid="app-answer-mode-select"
          class="topnav-select"
          :aria-label="t('Modo de resposta')"
        >
          <option v-for="mode in practiceAnswerModes" :key="mode.value" :value="mode.value">
            {{ mode.label }}
          </option>
        </select>
        <button class="nav-button" type="button" data-testid="nav-create" @click="showCreate">
          {{ t('Criar exercício') }}
        </button>
        <button class="nav-button" type="button" data-testid="nav-evaluator-import" @click="showCsvImport">
          {{ t('Importar questões') }}
        </button>
        <button class="nav-button" type="button" data-testid="nav-evaluator-campaigns" @click="showEvaluatorCampaigns">
          {{ t('Avaliações') }}
        </button>
        <button class="nav-button" type="button" data-testid="nav-authoring-studies" @click="showAuthoringStudies">
          {{ t('Estudos de autoria') }}
        </button>
        <a class="nav-button" :href="EVALUATOR_PUBLIC_HASH">{{ t('Acessar avaliação') }}</a>
        <a class="nav-button" :href="AUTHORING_STUDY_PUBLIC_HASH">{{ t('Participar de estudo') }}</a>
        <select class="topnav-select" :value="language" aria-label="Language / Idioma" @change="setLanguage($event.target.value)">
          <option value="pt">Português</option><option value="en">English</option>
        </select>
      </nav>
    </header>
    <header v-else class="topbar evaluator-public-topbar">
      <div>
        <p class="eyebrow">Fluxograma Live</p>
        <h1>{{ t(isAuthoringStudyPublic ? 'Estudo de autoria visual' : 'Avaliação de fluxogramas') }}</h1>
      </div>
      <select class="topnav-select" :value="language" aria-label="Language / Idioma" @change="setLanguage($event.target.value)">
        <option value="pt">Português</option><option value="en">English</option>
      </select>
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
    <AuthoringStudyCampaignView
      v-else-if="currentView === 'authoring-campaigns'"
      :api="api"
      :admin-key="authoringAdminKey"
      @update:admin-key="updateAuthoringAdminKey"
      @open-results="openAuthoringResults"
    />
    <AuthoringStudyResultsView
      v-else-if="currentView === 'authoring-results' && selectedAuthoringStudyId"
      :api="api"
      :study-id="selectedAuthoringStudyId"
      @back="showAuthoringStudies"
      @open-review="openAuthoringReview"
    />
    <AuthoringStudyReviewView
      v-else-if="currentView === 'authoring-review' && selectedAuthoringSubmissionId"
      :api="api"
      :submission-id="selectedAuthoringSubmissionId"
      @back="currentView = 'authoring-results'"
    />
    <AuthoringStudyAccessView
      v-else-if="currentView === 'authoring-study-access'"
      :api="api"
      @opened="openAuthoringStudySession"
    />
    <AuthoringStudyWorkspaceView
      v-else-if="currentView === 'authoring-study-workspace' && authoringStudySession && authoringStudyProgress"
      :api="api"
      :session="authoringStudySession"
      :initial-progress="authoringStudyProgress"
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
