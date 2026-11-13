<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { Eye, Pencil, Trash2 } from 'lucide-vue-next';
import { locale } from '../lib/locale.js';
const { t } = locale;

const props = defineProps({
  api: { type: Object, required: true },
});

const emit = defineEmits(['open-exercise', 'edit-exercise']);
const subjects = ref([]);
const exercises = ref([]);
const selectedSubjectId = ref('');
const selectedExerciseIds = ref([]);
const page = ref(1);
const total = ref(0);
const totalPages = ref(1);
const loading = ref(false);
const deleting = ref(false);
const error = ref('');
let catalogRequestToken = 0;

const allCurrentExercisesSelected = computed(
  () => exercises.value.length > 0 && exercises.value.every(({ id }) => selectedExerciseIds.value.includes(id)),
);

function isSelected(exerciseId) {
  return selectedExerciseIds.value.includes(exerciseId);
}

function toggleExercise(exerciseId, checked) {
  if (checked && !isSelected(exerciseId)) selectedExerciseIds.value = [...selectedExerciseIds.value, exerciseId];
  if (!checked) selectedExerciseIds.value = selectedExerciseIds.value.filter((id) => id !== exerciseId);
}

function toggleAllExercises(checked) {
  selectedExerciseIds.value = checked ? exercises.value.map(({ id }) => id) : [];
}

async function loadExercises(nextPage = page.value) {
  const requestToken = catalogRequestToken + 1;
  catalogRequestToken = requestToken;
  loading.value = true;
  error.value = '';
  try {
    const result = await props.api.listCatalogExercises({
      page: nextPage,
      perPage: 20,
      subjectId: selectedSubjectId.value || undefined,
      language: locale.language.value,
    });
    if (requestToken !== catalogRequestToken) return;
    exercises.value = result.exercises || [];
    subjects.value = result.subjects || subjects.value;
    page.value = result.page || nextPage;
    total.value = result.total || 0;
    totalPages.value = result.totalPages || 1;
    selectedExerciseIds.value = [];
  } catch (err) {
    if (requestToken !== catalogRequestToken) return;
    error.value = err.message || 'Não foi possível carregar as questões.';
  } finally {
    if (requestToken === catalogRequestToken) loading.value = false;
  }
}

function applySubjectFilter() {
  loadExercises(1);
}

async function deleteSelectedExercises() {
  if (!selectedExerciseIds.value.length || deleting.value) return;
  const count = selectedExerciseIds.value.length;
  const questionWord = count === 1 ? 'questão selecionada' : 'questões selecionadas';
  const confirmed = window.confirm(
    `Excluir ${count} ${questionWord}? Esta ação também removerá as avaliações e campanhas que ficarem sem questões. Não é possível desfazer.`,
  );
  if (!confirmed) return;

  deleting.value = true;
  error.value = '';
  try {
    const result = await props.api.deleteExercises(selectedExerciseIds.value);
    const allRowsRemoved = result.deletedExerciseIds?.length === exercises.value.length;
    await loadExercises(allRowsRemoved && page.value > 1 ? page.value - 1 : page.value);
  } catch (err) {
    error.value = err.message || 'Não foi possível excluir as questões selecionadas.';
  } finally {
    deleting.value = false;
  }
}

function statusLabel(status) {
  return t(status === 'approved' ? 'Aprovada' : 'Rascunho');
}

onMounted(() => {
  loadExercises();
});
watch(locale.language, () => {
  selectedSubjectId.value = '';
  exercises.value = [];
  subjects.value = [];
  selectedExerciseIds.value = [];
  total.value = 0;
  loadExercises(1);
});
</script>

<template>
  <section class="panel stack">
    <div class="section-heading split-heading">
      <div>
        <p class="eyebrow">{{ t('Catálogo') }}</p>
        <h2>{{ t('Questões cadastradas') }}</h2>
      </div>
      <button class="button secondary" type="button" :disabled="loading" @click="loadExercises(1)">
        {{ t(loading ? 'Atualizando...' : 'Atualizar') }}
      </button>
    </div>

    <p v-if="error" class="status status-error">{{ error }}</p>

    <div class="catalog-toolbar">
      <label class="catalog-filter-label" for="catalog-subject-filter">
        {{ t('Assunto') }}
        <select id="catalog-subject-filter" v-model="selectedSubjectId" data-testid="catalog-subject-filter" :disabled="loading" @change="applySubjectFilter">
          <option value="">{{ t('Todos os assuntos') }}</option>
          <option v-for="subject in subjects" :key="subject.id" :value="subject.id">
            {{ subject.name }} ({{ subject.exercise_count || 0 }})
          </option>
        </select>
      </label>
      <p class="muted">{{ total }} {{ t(total === 1 ? 'questão' : 'questões') }}</p>
      <button class="button danger" type="button" data-testid="delete-selected-exercises" :disabled="!selectedExerciseIds.length || deleting" @click="deleteSelectedExercises">
        <Trash2 :size="17" aria-hidden="true" />
        {{ deleting ? t('Excluindo...') : (locale.language.value === 'en' ? `Delete selected (${selectedExerciseIds.length})` : `Excluir selecionadas (${selectedExerciseIds.length})`) }}
      </button>
    </div>

    <div class="catalog-table-wrap">
      <table class="catalog-table">
        <thead>
          <tr>
            <th class="catalog-selection">
              <input :checked="allCurrentExercisesSelected" type="checkbox" aria-label="Selecionar todas as questões desta página" data-testid="select-all-exercises" :disabled="!exercises.length" @change="toggleAllExercises($event.target.checked)">
            </th>
            <th>{{ t('Questão') }}</th>
            <th>{{ t('Assunto') }}</th>
            <th>Status</th>
            <th class="catalog-actions-heading">{{ t('Ações') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="exercise in exercises" :key="exercise.id">
            <td class="catalog-selection">
              <input :checked="isSelected(exercise.id)" type="checkbox" :aria-label="`Selecionar ${exercise.title}`" @change="toggleExercise(exercise.id, $event.target.checked)">
            </td>
            <td>
              <button class="catalog-title-button" type="button" :data-testid="`open-exercise-${exercise.id}`" @click="emit('open-exercise', exercise.id)">
                {{ exercise.title || t('Exercício sem título') }}
              </button>
            </td>
            <td>{{ exercise.subjectName }}</td>
            <td><span class="catalog-status" :class="exercise.status">{{ statusLabel(exercise.status) }}</span></td>
            <td class="catalog-actions">
              <button class="icon-button" type="button" :aria-label="`Abrir ${exercise.title}`" title="Abrir questão" @click="emit('open-exercise', exercise.id)">
                <Eye :size="17" aria-hidden="true" />
              </button>
              <button class="icon-button" type="button" :aria-label="`Editar ${exercise.title || 'exercício'}`" title="Editar questão" :data-testid="`edit-exercise-${exercise.id}`" @click="emit('edit-exercise', exercise.id)">
                <Pencil :size="17" aria-hidden="true" />
              </button>
            </td>
          </tr>
          <tr v-if="loading"><td colspan="5" class="catalog-empty">{{ t('Carregando questões...') }}</td></tr>
          <tr v-else-if="!exercises.length"><td colspan="5" class="catalog-empty">{{ t('Nenhuma questão encontrada.') }}</td></tr>
        </tbody>
      </table>
    </div>

    <div class="catalog-pagination" aria-label="Paginação do catálogo">
      <button class="button secondary" type="button" :disabled="loading || page <= 1" @click="loadExercises(page - 1)">{{ t('Anterior') }}</button>
      <span>{{ t('Página') }} {{ page }} {{ t('de') }} {{ totalPages }}</span>
      <button class="button secondary" type="button" :disabled="loading || page >= totalPages" @click="loadExercises(page + 1)">{{ t('Próxima') }}</button>
    </div>
  </section>
</template>
