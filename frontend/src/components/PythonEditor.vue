<script setup>
defineProps({
  modelValue: {
    type: String,
    default: '',
  },
});

defineEmits(['update:modelValue']);
</script>

<template>
  <label class="editor-wrap">
    <span>Código Python</span>
    <textarea
      class="python-editor code-font"
      :value="modelValue"
      spellcheck="false"
      aria-label="Código Python do aluno"
      @input="$emit('update:modelValue', $event.target.value)"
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
