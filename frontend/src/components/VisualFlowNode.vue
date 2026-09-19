<script setup>
import { Handle, Position } from '@vue-flow/core';

const props = defineProps({
  id: {
    type: String,
    required: true,
  },
  data: {
    type: Object,
    required: true,
  },
  selected: {
    type: Boolean,
    default: false,
  },
});

function updateLabel(event) {
  props.data.onLabelChange?.(props.id, event.target.value);
}

function selectNode() {
  props.data.onSelect?.(props.id);
}
</script>

<template>
  <div
    class="visual-flow-node"
    :class="[`visual-flow-node--${data.kind}`, { 'is-selected': selected }]"
    :data-node-id="id"
    tabindex="0"
    role="group"
    :aria-label="`Bloco ${data.kind}: ${data.label || 'sem texto'}`"
    @click.stop="selectNode"
    @keydown.enter.prevent="selectNode"
  >
    <Handle
      v-if="!data.readonly"
      type="target"
      :position="Position.Top"
      class="visual-flow-node__handle"
    />
    <input
      class="visual-flow-node__label nodrag"
      :value="data.label"
      :readonly="data.readonly"
      :aria-label="`Texto do bloco ${data.kind}`"
      @click.stop
      @mousedown.stop
      @pointerdown.stop
      @input="updateLabel"
    >
    <Handle
      v-if="!data.readonly"
      type="source"
      :position="Position.Bottom"
      class="visual-flow-node__handle"
    />
  </div>
</template>

<style scoped>
.visual-flow-node {
  position: relative;
  box-sizing: border-box;
  display: grid;
  place-items: center;
  width: 190px;
  min-height: 86px;
  padding: 16px 20px;
  border: 2px solid #334155;
  background: #fff;
  color: #172033;
  cursor: pointer;
  transition: border-color 140ms ease, box-shadow 140ms ease;
}

.visual-flow-node.is-selected {
  border-color: #2563eb;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.2);
}

.visual-flow-node--terminal {
  border-radius: 999px;
}

.visual-flow-node--input_output {
  clip-path: polygon(12% 0, 100% 0, 88% 100%, 0 100%);
  padding-inline: 32px;
}

.visual-flow-node--decision {
  width: 172px;
  min-height: 120px;
  padding-inline: 38px;
  clip-path: polygon(50% 0, 100% 50%, 50% 100%, 0 50%);
}

.visual-flow-node__label {
  width: 100%;
  border: 0;
  outline: 0;
  background: transparent;
  color: inherit;
  font: inherit;
  line-height: 1.3;
  text-align: center;
}

.visual-flow-node__label[readonly] {
  pointer-events: none;
}

.visual-flow-node__handle {
  width: 10px;
  height: 10px;
  border: 2px solid #1d4ed8;
  background: #fff;
}
</style>
