<script setup>
import { computed, onMounted, ref, watch } from 'vue';

const props = defineProps({ api: { type: Object, required: true }, studyId: { type: String, required: true } });
const emit = defineEmits(['back', 'open-review']);
const results = ref([]);
const loading = ref(false);
const error = ref('');
const study = computed(() => results.value[0] || null);

function formatDuration(value) {
  return Number.isFinite(Number(value)) ? `${Number(value)} s` : 'Ainda não iniciada';
}

function completedCount(session) {
  return (session.submissions || []).filter((submission) => submission.status === 'completed').length;
}

async function load() {
  loading.value = true;
  error.value = '';
  try {
    results.value = await props.api.listAuthoringStudyResults(props.studyId);
  } catch (err) {
    error.value = err.message || 'Não foi possível carregar o progresso.';
  } finally {
    loading.value = false;
  }
}

async function downloadExport() {
  try {
    const { blob, filename } = await props.api.fetchAuthoringStudyExport(props.studyId);
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    error.value = err.message || 'Não foi possível baixar o CSV.';
  }
}

watch(() => props.studyId, load);
onMounted(load);
</script>

<template>
  <section class="stack">
    <div class="button-row"><button class="button secondary" type="button" @click="emit('back')">Voltar aos estudos</button><button class="button secondary" type="button" @click="downloadExport">Baixar CSV deste estudo</button></div>
    <section class="panel stack">
      <div class="section-heading"><p class="eyebrow">Acompanhamento</p><h2>{{ study?.name || 'Estudo de autoria' }}</h2></div>
      <p v-if="error" class="status status-error">{{ error }}</p>
      <p v-if="loading" class="muted">Carregando respostas...</p>
      <div v-for="session in study?.sessions || []" :key="session.id" class="mini-card">
        <div class="section-heading"><h3>{{ session.professorName }}</h3><p class="muted">{{ session.batchName }} · {{ completedCount(session) }} de {{ session.submissions.length }} concluída(s)</p></div>
        <div v-for="submission in session.submissions" :key="submission.studyExerciseId" class="selection-row">
          <span><strong>{{ submission.title }}</strong><small>{{ submission.status === 'completed' ? `Concluída · ${formatDuration(submission.durationSeconds)}` : 'Ainda não concluída' }}</small></span>
          <button v-if="submission.status === 'completed'" :data-testid="`review-authoring-submission-${submission.id}`" class="button secondary" type="button" @click="emit('open-review', submission.id)">{{ submission.review ? 'Rever' : 'Revisar' }}</button>
        </div>
      </div>
      <p v-if="!loading && !study?.sessions?.length" class="muted">Nenhum professor iniciou este estudo ainda.</p>
    </section>
  </section>
</template>
