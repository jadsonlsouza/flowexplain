<script setup>
import { reactive, ref } from 'vue';
const props = defineProps({ api: { type: Object, required: true } });
const emit = defineEmits(['opened']);
const form = reactive({ accessCode: '', reviewerName: '' });
const error = ref(''); const loading = ref(false);
async function open() {
  loading.value = true; error.value = '';
  try {
    const key = `fluxograma-live:evaluator-session:${form.accessCode.trim().toUpperCase()}`;
    const savedSessionId = window.localStorage.getItem(key);
    if (savedSessionId) {
      const response = await props.api.getEvaluatorSession(savedSessionId);
      emit('opened', { session: response.progress.session, progress: response.progress });
      return;
    }
    const response = await props.api.openEvaluatorSession(form);
    window.localStorage.setItem(key, response.session.id);
    emit('opened', response);
  } catch (err) { error.value = err.message || 'Não foi possível abrir a avaliação.'; } finally { loading.value = false; }
}
</script>
<template><section class="panel evaluator-access"><div class="section-heading"><p class="eyebrow">Avaliadores</p><h2>Acessar avaliação</h2><p class="muted">Informe o código recebido e seu nome para iniciar ou retomar sua revisão.</p></div><form class="form-grid" @submit.prevent="open"><label class="field"><span>Código de acesso</span><input v-model="form.accessCode" required autocomplete="off" /></label><label class="field"><span>Seu nome</span><input v-model="form.reviewerName" required autocomplete="name" /></label><p v-if="error" class="status status-error">{{ error }}</p><button class="button primary" type="submit" :disabled="loading">{{ loading ? 'Abrindo...' : 'Abrir questões' }}</button></form></section></template>
