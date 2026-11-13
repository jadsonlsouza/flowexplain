<script setup>
import { nextTick } from 'vue';
import { locale } from '../lib/locale.js';
const { t } = locale;

defineProps({
  modelValue: {
    type: String,
    default: '',
  },
});

const emit = defineEmits(['update:modelValue']);

const indent = '    ';

function handleKeydown(event) {
  if (event.key !== 'Tab') {
    return;
  }

  event.preventDefault();

  const textarea = event.target;
  const start = textarea.selectionStart;
  const end = textarea.selectionEnd;
  const nextValue = `${textarea.value.slice(0, start)}${indent}${textarea.value.slice(end)}`;
  emit('update:modelValue', nextValue);

  nextTick(() => {
    textarea.selectionStart = start + indent.length;
    textarea.selectionEnd = start + indent.length;
  });
}
</script>

<template>
  <label class="editor-wrap">
    <span>{{ t('Código Python') }}</span>
    <textarea
      class="python-editor code-font"
      :value="modelValue"
      spellcheck="false"
      :aria-label="t('Código Python do aluno')"
      @input="$emit('update:modelValue', $event.target.value)"
      @keydown="handleKeydown"
    />
  </label>
</template>

<style scoped>
.editor-wrap {
  min-height: 100%;
}

.python-editor {
  min-height: 360px;
  resize: vertical;
  tab-size: 4;
}
</style>
