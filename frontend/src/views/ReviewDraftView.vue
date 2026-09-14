<script setup>
import { computed, reactive, ref, watch } from 'vue';

const props = defineProps({
  api: {
    type: Object,
    required: true,
  },
  draft: {
    type: Object,
    required: true,
  },
});

const emit = defineEmits(['approved', 'saved', 'cancelled']);

const editable = reactive({
  title: '',
  subject: '',
  prompt: '',
  referenceCode: '',
  mermaid: '',
  blocks: [],
  examples: [],
});
const loading = ref(false);
const error = ref('');
const isPublished = computed(() => props.draft.status === 'approved');

function applyDraft(draft) {
  const payload = draft.generationPayload || {};
  editable.title = draft.title || payload.title || '';
  editable.subject = draft.subject?.name || payload.subject || '';
  editable.prompt = draft.prompt || payload.prompt || '';
  editable.referenceCode = draft.referenceCode || payload.referenceCode || '';
  editable.mermaid = draft.mermaid || payload.mermaid || '';
  editable.blocks = draft.blocks || payload.blocks || [];
  editable.examples = draft.examples || payload.examples || [];
}

watch(() => props.draft, applyDraft, { immediate: true });

function buildUpdatePayload() {
  return {
    ...(props.draft.generationPayload || {}),
    title: editable.title,
    subject: editable.subject,
    prompt: editable.prompt,
    referenceCode: editable.referenceCode,
    mermaid: editable.mermaid,
    blocks: editable.blocks,
    examples: editable.examples,
  };
}

async function saveDraft() {
  loading.value = true;
  error.value = '';

  try {
    const saved = await props.api.updateDraft(props.draft.id, buildUpdatePayload());
    applyDraft(saved || props.draft);
    emit('saved', saved || props.draft);
  } catch (err) {
    error.value = err.message || 'Nao foi possivel salvar o rascunho.';
  } finally {
    loading.value = false;
  }
}

async function approveDraft() {
  loading.value = true;
  error.value = '';

  try {
    const exercise = await props.api.approveExercise(props.draft.id);
    emit('approved', exercise);
  } catch (err) {
    error.value = err.message || 'Nao foi possivel aprovar o exercicio.';
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <section class="panel stack">
    <div class="section-heading">
      <p class="eyebrow">Revisão</p>
      <h2>{{ isPublished ? 'Editar questão' : 'Revisar rascunho' }}</h2>
    </div>

    <div class="form-grid">
      <label class="field">
        <span>Título</span>
        <input v-model="editable.title" />
      </label>

      <label class="field">
        <span>Assunto</span>
        <input v-model="editable.subject" />
      </label>

      <label class="field">
        <span>Enunciado</span>
        <textarea v-model="editable.prompt" rows="5" />
      </label>

      <label class="field">
        <span>Código de referência</span>
        <textarea v-model="editable.referenceCode" rows="8" class="code-font" />
      </label>

      <label class="field">
        <span>Mermaid</span>
        <textarea v-model="editable.mermaid" rows="8" class="code-font" />
      </label>
    </div>

    <div class="stack">
      <h3 class="subheading">Blocos</h3>
      <div class="mini-card-grid">
        <article v-for="(block, index) in editable.blocks" :key="block.id || index" class="mini-card">
          <strong>{{ block.label || block.title || `Bloco ${index + 1}` }}</strong>
          <p>{{ block.description || block.text || block.kind || 'Sem descrição.' }}</p>
        </article>
        <p v-if="!editable.blocks.length" class="muted">Nenhum bloco gerado.</p>
      </div>
    </div>

    <div class="stack">
      <h3 class="subheading">Exemplos</h3>
      <div class="mini-card-grid">
        <article v-for="(example, index) in editable.examples" :key="example.label || index" class="mini-card">
          <strong>{{ example.label || `Exemplo ${index + 1}` }}</strong>
          <pre>{{ example.stdin }}{{ example.expected_stdout }}</pre>
        </article>
        <p v-if="!editable.examples.length" class="muted">Nenhum exemplo informado.</p>
      </div>
    </div>

    <p v-if="error" class="status status-error">{{ error }}</p>
    <p v-if="isPublished" class="status status-info">
      Alterações em enunciado, código, Mermaid, blocos ou exemplos exigem nova aprovação.
    </p>

    <div class="button-row">
      <button class="button secondary" type="button" :disabled="loading" @click="emit('cancelled')">
        Cancelar
      </button>
      <button class="button secondary" type="button" :disabled="loading" @click="saveDraft">
        {{ loading ? 'Salvando...' : 'Salvar alterações' }}
      </button>
      <button v-if="!isPublished" class="button primary" type="button" :disabled="loading" @click="approveDraft">
        {{ loading ? 'Aprovando...' : 'Aprovar exercício' }}
      </button>
    </div>
  </section>
</template>
