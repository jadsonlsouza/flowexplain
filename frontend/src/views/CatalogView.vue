<script setup>
import { onMounted, ref } from 'vue';
import { Pencil } from 'lucide-vue-next';

const props = defineProps({
  api: {
    type: Object,
    required: true,
  },
});

const emit = defineEmits(['open-exercise', 'edit-exercise']);

const subjects = ref([]);
const exercises = ref([]);
const selectedSubject = ref(null);
const loadingSubjects = ref(false);
const loadingExercises = ref(false);
const error = ref('');
let exerciseRequestToken = 0;

async function loadSubjects() {
  loadingSubjects.value = true;
  error.value = '';

  try {
    subjects.value = await props.api.listSubjects();
  } catch (err) {
    error.value = err.message || 'Nao foi possivel carregar os assuntos.';
  } finally {
    loadingSubjects.value = false;
  }
}

async function selectSubject(subject) {
  const requestToken = exerciseRequestToken + 1;
  exerciseRequestToken = requestToken;
  selectedSubject.value = subject;
  loadingExercises.value = true;
  exercises.value = [];
  error.value = '';

  try {
    const loadedExercises = await props.api.listExercises(subject.id);
    if (requestToken !== exerciseRequestToken || selectedSubject.value?.id !== subject.id) {
      return;
    }
    exercises.value = loadedExercises;
  } catch (err) {
    if (requestToken !== exerciseRequestToken || selectedSubject.value?.id !== subject.id) {
      return;
    }
    error.value = err.message || 'Nao foi possivel carregar os exercicios.';
  } finally {
    if (requestToken === exerciseRequestToken && selectedSubject.value?.id === subject.id) {
      loadingExercises.value = false;
    }
  }
}

onMounted(loadSubjects);
</script>

<template>
  <section class="panel stack">
    <div class="section-heading split-heading">
      <div>
        <p class="eyebrow">Catálogo</p>
        <h2>Assuntos</h2>
      </div>
      <button class="button secondary" type="button" :disabled="loadingSubjects" @click="loadSubjects">
        {{ loadingSubjects ? 'Atualizando...' : 'Atualizar' }}
      </button>
    </div>

    <p v-if="error" class="status status-error">{{ error }}</p>

    <div class="catalog-grid">
      <button
        v-for="subject in subjects"
        :key="subject.id"
        class="catalog-card"
        :class="{ active: selectedSubject?.id === subject.id }"
        type="button"
        @click="selectSubject(subject)"
      >
        <strong>{{ subject.name }}</strong>
        <span>{{ subject.exercise_count || 0 }} exercícios</span>
      </button>
      <p v-if="!loadingSubjects && !subjects.length" class="muted">Nenhum assunto encontrado.</p>
    </div>

    <div v-if="selectedSubject" class="stack">
      <h3 class="subheading">{{ selectedSubject.name }}</h3>
      <div class="catalog-grid">
        <article
          v-for="exercise in exercises"
          :key="exercise.id"
          class="exercise-card"
        >
          <button class="exercise-card-open" type="button" @click="emit('open-exercise', exercise.id)">
            <strong>{{ exercise.title || exercise.name || 'Exercício sem título' }}</strong>
            <span>{{ exercise.status || 'Publicado' }}</span>
          </button>
          <button
            class="icon-button"
            type="button"
            :aria-label="`Editar ${exercise.title || exercise.name || 'exercício'}`"
            title="Editar questão"
            :data-testid="`edit-exercise-${exercise.id}`"
            @click="emit('edit-exercise', exercise.id)"
          >
            <Pencil :size="17" aria-hidden="true" />
          </button>
        </article>
        <p v-if="loadingExercises" class="muted">Carregando exercícios...</p>
        <p v-else-if="!exercises.length" class="muted">Nenhum exercício neste assunto.</p>
      </div>
    </div>
  </section>
</template>
