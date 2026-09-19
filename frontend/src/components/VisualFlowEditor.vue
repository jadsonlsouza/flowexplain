<script setup>
import { computed, markRaw, ref, watch } from 'vue';
import { VueFlow } from '@vue-flow/core';
import '@vue-flow/core/dist/style.css';
import MermaidChart from './MermaidChart.vue';
import VisualFlowNode from './VisualFlowNode.vue';
import { graphToMermaid } from '../lib/visualFlow.js';

const props = defineProps({
  graph: {
    type: Object,
    default: () => ({ nodes: [], edges: [] }),
  },
  readonly: {
    type: Boolean,
    default: false,
  },
});

const emit = defineEmits(['update:graph', 'change']);

const palette = [
  { kind: 'terminal', label: 'Início/Fim', defaultLabel: 'Início' },
  { kind: 'input_output', label: 'Entrada/Saída', defaultLabel: 'Ler dado' },
  { kind: 'process', label: 'Processamento', defaultLabel: 'Novo processo' },
  { kind: 'decision', label: 'Decisão', defaultLabel: 'Nova decisão' },
];

const workingGraph = ref(copyGraph(props.graph));
const selected = ref(null);
const flowInstance = ref(null);
const nodeTypes = { visual: markRaw(VisualFlowNode) };

watch(
  () => props.graph,
  (graph) => {
    workingGraph.value = copyGraph(graph);
  },
  { deep: true },
);

const flowNodes = computed(() => workingGraph.value.nodes.map((node) => ({
  id: node.id,
  type: 'visual',
  position: { x: node.x, y: node.y },
  data: {
    kind: node.kind,
    label: node.label,
    readonly: props.readonly,
    onLabelChange: updateNodeLabel,
    onSelect: selectNode,
  },
  draggable: !props.readonly,
  connectable: !props.readonly,
  selectable: true,
})));

const flowEdges = computed(() => workingGraph.value.edges.map((edge) => ({
  id: edge.id,
  source: edge.source,
  target: edge.target,
  label: edge.label,
  selectable: true,
  animated: false,
})));

const mermaid = computed(() => graphToMermaid(workingGraph.value));
const selectedEdge = computed(() => (
  selected.value?.type === 'edge'
    ? workingGraph.value.edges.find((edge) => edge.id === selected.value.id) || null
    : null
));

function copyGraph(graph) {
  return {
    nodes: Array.isArray(graph?.nodes) ? graph.nodes.map((node) => ({ ...node })) : [],
    edges: Array.isArray(graph?.edges) ? graph.edges.map((edge) => ({ ...edge })) : [],
  };
}

function publishGraph() {
  const graph = copyGraph(workingGraph.value);
  emit('update:graph', graph);
  emit('change', graph);
}

function nextId(prefix) {
  const usedIds = new Set([
    ...workingGraph.value.nodes.map((node) => node.id),
    ...workingGraph.value.edges.map((edge) => edge.id),
  ]);
  let index = 1;
  while (usedIds.has(`${prefix}${index}`)) index += 1;
  return `${prefix}${index}`;
}

function addNode(kind, position = null) {
  if (props.readonly) return;
  const item = palette.find((candidate) => candidate.kind === kind);
  if (!item) return;

  const offset = workingGraph.value.nodes.length * 24;
  const nextPosition = position || { x: 80 + offset, y: 80 + offset };
  const node = {
    id: nextId('n'),
    kind,
    label: item.defaultLabel,
    x: Math.max(0, Math.round(nextPosition.x)),
    y: Math.max(0, Math.round(nextPosition.y)),
  };

  workingGraph.value.nodes.push(node);
  selected.value = { type: 'node', id: node.id };
  publishGraph();
}

function updateNodeLabel(nodeId, label) {
  if (props.readonly) return;
  const node = workingGraph.value.nodes.find((candidate) => candidate.id === nodeId);
  if (!node) return;
  node.label = String(label ?? '');
  selected.value = { type: 'node', id: nodeId };
  publishGraph();
}

function selectNode(nodeId) {
  if (props.readonly) {
    selected.value = { type: 'node', id: nodeId };
    return;
  }

  if (selected.value?.type === 'node' && selected.value.id !== nodeId) {
    addConnection({ source: selected.value.id, target: nodeId });
    return;
  }
  selected.value = { type: 'node', id: nodeId };
}

function addConnection(connection) {
  if (props.readonly || !connection?.source || !connection?.target || connection.source === connection.target) return;
  const exists = workingGraph.value.edges.some((edge) => (
    edge.source === connection.source && edge.target === connection.target
  ));
  if (exists) return;

  const edge = {
    id: nextId('e'),
    source: connection.source,
    target: connection.target,
    label: '',
  };
  workingGraph.value.edges.push(edge);
  selected.value = { type: 'edge', id: edge.id };
  publishGraph();
}

function updateEdgeLabel(label) {
  if (props.readonly || !selectedEdge.value) return;
  selectedEdge.value.label = String(label ?? '');
  publishGraph();
}

function selectEdge(edge) {
  selected.value = { type: 'edge', id: edge.id };
}

function handleEdgeClick({ edge }) {
  if (edge) selectEdge(edge);
}

function deleteSelection() {
  if (props.readonly || !selected.value) return;
  if (selected.value.type === 'edge') {
    workingGraph.value.edges = workingGraph.value.edges.filter((edge) => edge.id !== selected.value.id);
  } else {
    const nodeId = selected.value.id;
    workingGraph.value.nodes = workingGraph.value.nodes.filter((node) => node.id !== nodeId);
    workingGraph.value.edges = workingGraph.value.edges.filter((edge) => edge.source !== nodeId && edge.target !== nodeId);
  }
  selected.value = null;
  publishGraph();
}

function handleNodesChange(changes) {
  if (props.readonly || !Array.isArray(changes)) return;
  let hasChange = false;
  for (const change of changes) {
    if (change.type === 'remove') {
      workingGraph.value.nodes = workingGraph.value.nodes.filter((node) => node.id !== change.id);
      workingGraph.value.edges = workingGraph.value.edges.filter((edge) => (
        edge.source !== change.id && edge.target !== change.id
      ));
      if (selected.value?.type === 'node' && selected.value.id === change.id) selected.value = null;
      hasChange = true;
    } else if (change.type === 'position' && change.position) {
      const node = workingGraph.value.nodes.find((candidate) => candidate.id === change.id);
      if (node) {
        node.x = Math.max(0, Math.round(change.position.x));
        node.y = Math.max(0, Math.round(change.position.y));
        hasChange = true;
      }
    }
  }
  if (hasChange) publishGraph();
}

function handleEdgesChange(changes) {
  if (props.readonly || !Array.isArray(changes)) return;
  const removedIds = new Set(changes.filter((change) => change.type === 'remove').map((change) => change.id));
  if (!removedIds.size) return;
  workingGraph.value.edges = workingGraph.value.edges.filter((edge) => !removedIds.has(edge.id));
  if (selected.value?.type === 'edge' && removedIds.has(selected.value.id)) selected.value = null;
  publishGraph();
}

function dragStart(event, kind) {
  if (props.readonly) return;
  event.dataTransfer?.setData('application/flow-kind', kind);
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move';
}

function dropNode(event) {
  if (props.readonly) return;
  const kind = event.dataTransfer?.getData('application/flow-kind');
  if (!kind) return;

  const bounds = event.currentTarget.getBoundingClientRect();
  const screenPosition = { x: event.clientX, y: event.clientY };
  const flowPosition = flowInstance.value?.screenToFlowCoordinate?.(screenPosition) || {
    x: screenPosition.x - bounds.left,
    y: screenPosition.y - bounds.top,
  };
  addNode(kind, { x: flowPosition.x - 90, y: flowPosition.y - 42 });
}

function onPaneReady(instance) {
  flowInstance.value = instance;
}
</script>

<template>
  <section class="visual-flow-editor" :class="{ 'is-readonly': readonly }">
    <div v-if="!readonly" class="visual-flow-editor__palette" aria-label="Formas do fluxograma">
      <button
        v-for="item in palette"
        :key="item.kind"
        type="button"
        class="visual-flow-editor__palette-item"
        :data-flow-kind="item.kind"
        draggable="true"
        :aria-label="`Adicionar bloco ${item.label}`"
        @click="addNode(item.kind)"
        @dragstart="dragStart($event, item.kind)"
      >
        {{ item.label }}
      </button>
    </div>

    <div
      class="visual-flow-editor__canvas"
      aria-label="Área de criação do fluxograma"
      @dragover.prevent
      @drop.prevent="dropNode"
    >
      <VueFlow
        :nodes="flowNodes"
        :edges="flowEdges"
        :node-types="nodeTypes"
        :nodes-draggable="!readonly"
        :nodes-connectable="!readonly"
        :elements-selectable="true"
        :delete-key-code="readonly ? null : 'Delete'"
        fit-view-on-init
        @connect="addConnection"
        @nodes-change="handleNodesChange"
        @edges-change="handleEdgesChange"
        @edge-click="handleEdgeClick"
        @pane-ready="onPaneReady"
      >
      </VueFlow>
    </div>

    <div v-if="!readonly" class="visual-flow-editor__inspector">
      <label v-if="selectedEdge" class="visual-flow-editor__edge-label">
        Texto da conexão
        <input
          :value="selectedEdge.label"
          data-edge-label
          maxlength="80"
          placeholder="Ex.: Sim"
          @input="updateEdgeLabel($event.target.value)"
        >
      </label>
      <div v-if="workingGraph.edges.length" class="visual-flow-editor__edge-list" aria-label="Conexões">
        <button
          v-for="edge in workingGraph.edges"
          :key="edge.id"
          type="button"
          :data-edge-id="edge.id"
          :class="{ 'is-selected': selected?.type === 'edge' && selected.id === edge.id }"
          @click="selectEdge(edge)"
        >
          {{ edge.source }} → {{ edge.target }}<span v-if="edge.label">: {{ edge.label }}</span>
        </button>
      </div>
      <button
        v-if="selected"
        type="button"
        class="visual-flow-editor__delete"
        data-delete-selection
        @click="deleteSelection"
      >
        Excluir seleção
      </button>
    </div>

    <div class="visual-flow-editor__preview" data-mermaid-preview>
      <h3>Prévia Mermaid</h3>
      <MermaidChart :code="mermaid" />
    </div>
  </section>
</template>

<style scoped>
.visual-flow-editor {
  display: grid;
  gap: 14px;
  min-width: 0;
}

.visual-flow-editor__palette,
.visual-flow-editor__inspector,
.visual-flow-editor__edge-list {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.visual-flow-editor__palette-item,
.visual-flow-editor__edge-list button,
.visual-flow-editor__delete {
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #fff;
  color: #1e293b;
  font: inherit;
  cursor: pointer;
}

.visual-flow-editor__palette-item {
  min-height: 38px;
  padding: 7px 10px;
}

.visual-flow-editor__palette-item:focus-visible,
.visual-flow-editor__edge-list button:focus-visible,
.visual-flow-editor__delete:focus-visible,
.visual-flow-editor__edge-label input:focus-visible {
  outline: 3px solid rgba(37, 99, 235, 0.3);
  outline-offset: 2px;
}

.visual-flow-editor__canvas {
  position: relative;
  min-height: 480px;
  overflow: hidden;
  border: 1px solid #cbd5e1;
  border-radius: 6px;
  background: #f8fafc;
}

.visual-flow-editor__canvas :deep(.vue-flow) {
  min-height: 480px;
}

.visual-flow-editor__inspector {
  justify-content: space-between;
  min-height: 42px;
}

.visual-flow-editor__edge-label {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  color: #334155;
  font-weight: 600;
}

.visual-flow-editor__edge-label input {
  width: 160px;
  min-height: 34px;
  border: 1px solid #94a3b8;
  border-radius: 4px;
  padding: 4px 8px;
  font: inherit;
}

.visual-flow-editor__edge-list button {
  padding: 5px 8px;
}

.visual-flow-editor__edge-list button.is-selected {
  border-color: #2563eb;
  background: #dbeafe;
}

.visual-flow-editor__delete {
  margin-left: auto;
  min-height: 36px;
  padding: 6px 10px;
  border-color: #dc2626;
  color: #b91c1c;
}

.visual-flow-editor__preview {
  min-width: 0;
  border-top: 1px solid #e2e8f0;
  padding-top: 14px;
}

.visual-flow-editor__preview h3 {
  margin: 0 0 10px;
  color: #1e293b;
  font-size: 1rem;
}

.is-readonly .visual-flow-editor__canvas {
  min-height: 360px;
}

@media (max-width: 640px) {
  .visual-flow-editor__canvas,
  .visual-flow-editor__canvas :deep(.vue-flow) {
    min-height: 380px;
  }

  .visual-flow-editor__inspector {
    align-items: flex-start;
    flex-direction: column;
  }

  .visual-flow-editor__delete {
    margin-left: 0;
  }
}
</style>
