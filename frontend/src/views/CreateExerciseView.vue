<script setup>
import { reactive, ref } from 'vue';

const props = defineProps({
  api: {
    type: Object,
    required: true,
  },
});

const emit = defineEmits(['draft-created']);

const form = reactive({
  subject: '',
  prompt: '',
  referenceCode: '',
});
const examplesText = ref('');
const loading = ref(false);
const error = ref('');

function withTrailingNewline(value) {
  if (!value.trim()) {
    return '';
  }
  return value.endsWith('\n') ? value : `${value}\n`;
}

function parseExamples(text) {
  const examples = [];
  const pattern = /Entrada:\s*([\s\S]*?)\s*Sa[íi]da:\s*([\s\S]*?)(?=\n\s*Entrada:|$)/gi;
  let match;

  while ((match = pattern.exec(text)) !== null) {
    examples.push({
      label: `Exemplo ${examples.length + 1}`,
      stdin: withTrailingNewline(match[1].trim()),
      expected_stdout: withTrailingNewline(match[2].trim()),
    });
  }

  return examples;
}

async function submitDraft() {
  loading.value = true;
  error.value = '';

  try {
    const draft = await props.api.createDraft({
      ...form,
      examples: parseExamples(examplesText.value),
    });
    emit('draft-created', draft);
  } catch (err) {
    error.value = err.message || 'Nao foi possivel criar o rascunho.';
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <section class="panel stack">
    <div class="section-heading">
      <p class="eyebrow">Professor</p>
      <h2>Criar exercício</h2>
    </div>

    <form class="form-grid" @submit.prevent="submitDraft">
      <label class="field">
        <span>Assunto</span>
        <input v-model="form.subject" required placeholder="Ex.: Laços de repetição" />
      </label>

      <label class="field">
        <span>Enunciado</span>
        <textarea v-model="form.prompt" required rows="5" placeholder="Descreva o exercício para gerar o rascunho." />
      </label>

      <label class="field">
        <span>Código de referência</span>
        <textarea v-model="form.referenceCode" required rows="8" class="code-font" placeholder="def solucao():&#10;    ..." />
      </label>

      <label class="field">
        <span>Exemplos opcionais</span>
        <textarea
          v-model="examplesText"
          rows="7"
          class="code-font"
          placeholder="Entrada:&#10;3&#10;Saída:&#10;6"
        />
      </label>

      <p v-if="error" class="status status-error">{{ error }}</p>

      <div class="button-row">
        <button class="button secondary" type="button" @click="examplesText += `${examplesText ? '\n\n' : ''}Entrada:\n\nSaída:\n`">
          Exemplo
        </button>
        <button class="button primary" type="submit" :disabled="loading">
          {{ loading ? 'Criando...' : 'Criar rascunho' }}
        </button>
      </div>
    </form>
  </section>
</template>
