<script setup>
import { ref } from 'vue';

const props = defineProps({ api: { type: Object, required: true } });
const selectedFile = ref(null);
const result = ref(null);
const error = ref('');
const loading = ref(false);

function parseCsv(text) {
  const rows = []; let row = []; let value = ''; let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index];
    if (char === '"') { if (quoted && text[index + 1] === '"') { value += char; index += 1; } else quoted = !quoted; }
    else if (char === ',' && !quoted) { row.push(value); value = ''; }
    else if ((char === '\n' || char === '\r') && !quoted) { if (char === '\r' && text[index + 1] === '\n') index += 1; row.push(value); if (row.some((item) => item.trim())) rows.push(row); row = []; value = ''; }
    else value += char;
  }
  if (value || row.length) { row.push(value); rows.push(row); }
  const [header, ...data] = rows;
  if (!header || !['enunciado', 'codigo'].every((name) => header.includes(name))) throw new Error('O CSV deve conter enunciado e codigo.');
  return data.map((cells) => Object.fromEntries(header.map((name, index) => [name, cells[index] || '']))).filter((item) => item.enunciado || item.codigo);
}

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
    result.value = { created: 0, failed: 0, rows: [] };
    const rows = parseCsv(await selectedFile.value.text());
    for (let index = 0; index < rows.length; index += 1) {
      result.value.rows.push({ row: index + 1, state: 'loading' });
      try { const response = await props.api.importEvaluatorRow(rows[index]); result.value.rows[index] = { row: index + 1, state: response.skipped ? 'skipped' : 'created' }; if (response.skipped) result.value.skipped = (result.value.skipped || 0) + 1; else result.value.created += 1; }
      catch (err) { result.value.rows[index] = { row: index + 1, state: 'error', error: err.message }; result.value.failed += 1; }
    }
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
      <p class="muted">Envie um CSV UTF-8 com <code>enunciado</code> e <code>codigo</code>. Use <code>nome</code> para definir o título de cada questão e, opcionalmente, <code>assunto</code>.</p>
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
          <strong>Questão {{ row.row }}</strong>
          <span v-if="row.state === 'loading'" class="muted">Gerando fluxograma...</span>
          <span v-else-if="row.state === 'error'" class="status-error">{{ row.error }}</span>
          <span v-else-if="row.state === 'skipped'" class="muted">Já existia, ignorada.</span>
          <span v-else class="status-success">Criada e disponível para avaliação.</span>
        </article>
      </div>
    </div>
  </section>
</template>
