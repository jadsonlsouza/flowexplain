<script setup>
import { ref } from 'vue';
import { ApiClient } from './api/client.js';
import CatalogView from './views/CatalogView.vue';
import CreateExerciseView from './views/CreateExerciseView.vue';
import ReviewDraftView from './views/ReviewDraftView.vue';

const api = new ApiClient();
const currentView = ref('catalog');
const currentDraft = ref(null);
const selectedExerciseId = ref(null);

function showCatalog() {
  currentView.value = 'catalog';
  currentDraft.value = null;
  selectedExerciseId.value = null;
}

function showCreate() {
  currentView.value = 'create';
}

function reviewDraft(draft) {
  currentDraft.value = draft;
  currentView.value = 'review';
}

function openExercise(exerciseId) {
  selectedExerciseId.value = exerciseId;
  currentView.value = 'practice';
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
        <button class="nav-button" type="button" data-testid="nav-create" @click="showCreate">
          Criar exercício
        </button>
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
    <ReviewDraftView
      v-else-if="currentView === 'review' && currentDraft"
      :api="api"
      :draft="currentDraft"
      @approved="showCatalog"
    />
    <section v-else class="panel stack">
      <div class="section-heading">
        <p class="eyebrow">Prática</p>
        <h2>Exercício selecionado</h2>
      </div>
      <p class="muted">Área de prática será conectada em uma próxima etapa.</p>
      <p v-if="selectedExerciseId" class="code-pill">ID: {{ selectedExerciseId }}</p>
    </section>
  </main>
</template>
