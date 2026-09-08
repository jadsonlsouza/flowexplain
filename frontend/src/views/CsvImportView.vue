<script setup>
import { ref } from 'vue';

const props = defineProps({ api: { type: Object, required: true } });
const selectedFile = ref(null);
const result = ref(null);
const error = ref('');
const loading = ref(false);

function chooseFile(event) {
  selectedFile.value = event.target.files?.[0] || null;
  result.value = null;
  error.value = '';
}

async function importCsv() {
  if (!selectedFile.value) return;
  loading.value = true;
  error.value = '';
  try {
    result.value = await props.api.importEvaluatorCsv(selectedFile.value);
  } catch (err) {
    error.value = err.message || 'Não foi possível importar o arquivo.';
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <section class="panel stack">
    <div class="section-heading">
      <p class="eyebrow">Avaliadores</p>
      <h2>Importar questões</h2>
      <p class="muted">Envie um CSV UTF-8 com as colunas <code>enunciado</code>, <code>codigo</code> e, opcionalmente, <code>assunto</code>.</p>
    </div>
    <div class="form-grid">
      <label class="field">
        <span>Arquivo CSV</span>
        <input data-testid="evaluator-csv-input" type="file" accept=".csv,text/csv" @change="chooseFile" />
      </label>
      <div class="button-row">
        <button data-testid="import-evaluator-csv" class="button primary" type="button" :disabled="!selectedFile || loading" @click="importCsv">
          {{ loading ? 'Gerando fluxogramas...' : 'Importar e gerar' }}
        </button>
      </div>
    </div>
    <p v-if="error" class="status status-error">{{ error }}</p>
    <div v-if="result" class="stack">
      <p class="status">{{ result.created }} questão(ões) aprovada(s) e {{ result.failed }} com falha.</p>
      <div class="import-result-list">
        <article v-for="row in result.rows" :key="row.row" class="mini-card">
          <strong>Linha {{ row.row }}{{ row.title ? `: ${row.title}` : '' }}</strong>
          <span v-if="row.error" class="status-error">{{ row.error }}</span>
          <span v-else class="status-success">Fluxograma gerado e disponível para avaliação.</span>
        </article>
      </div>
    </div>
  </section>
</template>
