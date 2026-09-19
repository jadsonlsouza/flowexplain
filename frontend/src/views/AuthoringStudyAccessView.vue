<script setup>
import { reactive, ref } from 'vue';

const ACCESS_CODE_STORAGE = 'authoring-study-access-code';
const SESSION_ID_STORAGE = 'authoring-study-session-id';
const PROFESSOR_NAME_STORAGE = 'authoring-study-professor-name';

const props = defineProps({ api: { type: Object, required: true } });
const emit = defineEmits(['opened']);
const form = reactive({
  accessCode: window.sessionStorage.getItem(ACCESS_CODE_STORAGE) || '',
  professorName: window.sessionStorage.getItem(PROFESSOR_NAME_STORAGE) || '',
});
const error = ref('');
const loading = ref(false);

function normalizeAccessCode(value) {
  return String(value || '').trim().toUpperCase();
}

async function open() {
  const accessCode = normalizeAccessCode(form.accessCode);
  const professorName = String(form.professorName || '').trim();
  if (!accessCode || !professorName) return;

  loading.value = true;
  error.value = '';
  try {
    props.api.setAuthoringStudyAccessCode(accessCode);
    const payload = await props.api.openAuthoringStudySession({ accessCode, professorName });
    window.sessionStorage.setItem(ACCESS_CODE_STORAGE, accessCode);
    window.sessionStorage.setItem(PROFESSOR_NAME_STORAGE, professorName);
    window.sessionStorage.setItem(SESSION_ID_STORAGE, payload.session.id);
    emit('opened', payload);
  } catch (err) {
    error.value = err.message || 'Não foi possível abrir o estudo.';
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <section class="panel authoring-study-access">
    <div class="section-heading">
      <p class="eyebrow">Estudo de autoria</p>
      <h2>Construção visual de fluxogramas</h2>
      <p class="muted">Informe o código recebido e seu nome para iniciar ou retomar suas questões.</p>
    </div>
    <form class="form-grid" @submit.prevent="open">
      <label class="field">
        <span>Código de acesso</span>
        <input v-model="form.accessCode" data-testid="authoring-access-code" required autocomplete="off" />
      </label>
      <label class="field">
        <span>Seu nome</span>
        <input v-model="form.professorName" data-testid="authoring-professor-name" required autocomplete="name" />
      </label>
      <p v-if="error" class="status status-error">{{ error }}</p>
      <button class="button primary" type="submit" :disabled="loading">
        {{ loading ? 'Abrindo...' : 'Abrir questões' }}
      </button>
    </form>
  </section>
</template>

<style scoped>
.authoring-study-access {
  width: min(620px, 100%);
  margin: 8vh auto 0;
}
</style>
