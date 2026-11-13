<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import mermaid from 'mermaid';

const props = defineProps({
  code: {
    type: String,
    required: true,
  },
  completedNodeIds: {
    type: Array,
    default: () => [],
  },
  partialNodeIds: {
    type: Array,
    default: () => [],
  },
  activeNodeId: {
    type: String,
    default: '',
  },
});

const emit = defineEmits(['node-click']);

const chartRoot = ref(null);
const svgContent = ref('');
const renderError = ref('');
let renderCount = 0;

mermaid.initialize({
  startOnLoad: false,
  theme: 'neutral',
  securityLevel: 'strict',
  htmlLabels: true,
  themeCSS: '.node foreignObject div { white-space: normal !important; overflow-wrap: anywhere; }',
  flowchart: {
    htmlLabels: true,
    wrappingWidth: 180,
    curve: 'basis',
    useMaxWidth: true,
  },
});

function normalizeUrlValue(value) {
  return value.replace(/[\u0000-\u001F\u007F\s]+/g, '').toLowerCase();
}

function sanitizeSvg(svg) {
  const template = document.createElement('template');
  template.innerHTML = svg;

  template.content.querySelectorAll('*').forEach((element) => {
    if (['script', 'iframe', 'object', 'embed', 'link', 'meta'].includes(element.localName.toLowerCase())) {
      element.remove();
      return;
    }

    Array.from(element.attributes).forEach((attribute) => {
      const attributeName = attribute.name.toLowerCase();
      const attributeValue = attribute.value;

      if (attributeName.startsWith('on')) {
        element.removeAttribute(attribute.name);
        return;
      }

      if (
        ['href', 'xlink:href', 'src'].includes(attributeName) &&
        normalizeUrlValue(attributeValue).startsWith('javascript:')
      ) {
        element.removeAttribute(attribute.name);
      }
    });
  });

  return template.innerHTML;
}

function cleanMermaidCode(code) {
  return code
    .trim()
    .replace(/^(graph|flowchart)(\s+[A-Za-z]+);(\s|$)/, '$1$2$3');
}

function getNodeId(element) {
  const rawId = element.id || '';
  const flowchartMatch = rawId.match(/(?:^|-)flowchart-(.+)-\d+$/);

  if (flowchartMatch) {
    return flowchartMatch[1];
  }

  return rawId;
}

function getNodeLabel(element) {
  const labelElement = element.querySelector('.nodeLabel');
  return (labelElement?.textContent || element.textContent || '').trim();
}

function applyNodeClasses() {
  const completedIds = new Set(props.completedNodeIds.map(String));
  const partialIds = new Set(props.partialNodeIds.map(String));
  const activeId = props.activeNodeId ? String(props.activeNodeId) : '';

  chartRoot.value?.querySelectorAll('.node').forEach((nodeElement) => {
    const nodeId = nodeElement.dataset.nodeId || getNodeId(nodeElement);

    nodeElement.classList.toggle('is-completed-node', completedIds.has(nodeId));
    nodeElement.classList.toggle(
      'is-partial-node',
      !completedIds.has(nodeId) && partialIds.has(nodeId),
    );
    nodeElement.classList.toggle('is-active-node', Boolean(activeId) && nodeId === activeId);
  });
}

function bindNodeInteractions() {
  chartRoot.value?.querySelectorAll('.node').forEach((nodeElement) => {
    const nodeId = getNodeId(nodeElement);

    nodeElement.dataset.nodeId = nodeId;
    nodeElement.style.cursor = 'pointer';

    if (nodeElement.__mermaidChartClick) {
      nodeElement.removeEventListener('click', nodeElement.__mermaidChartClick);
    }

    nodeElement.__mermaidChartClick = () => {
      emit('node-click', {
        nodeId,
        label: getNodeLabel(nodeElement),
      });
    };
    nodeElement.addEventListener('click', nodeElement.__mermaidChartClick);
  });

  applyNodeClasses();
}

function removeNodeListeners() {
  chartRoot.value?.querySelectorAll('.node').forEach((nodeElement) => {
    if (nodeElement.__mermaidChartClick) {
      nodeElement.removeEventListener('click', nodeElement.__mermaidChartClick);
      delete nodeElement.__mermaidChartClick;
    }
  });
}

async function renderChart() {
  const renderId = `mermaid-chart-${Date.now()}-${renderCount}`;
  const currentRender = ++renderCount;
  renderError.value = '';

  try {
    const rendered = await mermaid.render(renderId, cleanMermaidCode(props.code));

    if (currentRender !== renderCount) {
      return;
    }

    removeNodeListeners();
    svgContent.value = sanitizeSvg(rendered.svg);
    await nextTick();
    bindNodeInteractions();
  } catch (err) {
    if (currentRender !== renderCount) {
      return;
    }

    removeNodeListeners();
    svgContent.value = '';
    renderError.value = err.message || 'Nao foi possivel renderizar o fluxograma.';
  }
}

onMounted(renderChart);
onBeforeUnmount(removeNodeListeners);

watch(() => props.code, renderChart);
watch(
  () => [props.completedNodeIds, props.partialNodeIds, props.activeNodeId],
  () => {
    applyNodeClasses();
  },
  { deep: true },
);
</script>

<template>
  <div class="mermaid-chart">
    <p v-if="renderError" class="mermaid-error" role="alert">{{ renderError }}</p>
    <div v-else ref="chartRoot" class="mermaid-chart-canvas" v-html="svgContent" />
  </div>
</template>

<style scoped>
.mermaid-chart {
  width: 100%;
  overflow-x: auto;
}

.mermaid-chart-canvas {
  min-width: 100%;
}

.mermaid-chart-canvas :deep(svg) {
  display: block;
  width: 100%;
  max-width: 100%;
  height: auto;
}

@media (max-width: 600px) {
  .mermaid-chart-canvas {
    min-width: 500px;
  }
}

.mermaid-chart-canvas :deep(.node) {
  transition: filter 140ms ease, opacity 140ms ease;
}

.mermaid-chart-canvas :deep(.label),
.mermaid-chart-canvas :deep(.nodeLabel),
.mermaid-chart-canvas :deep(text) {
  color: #111827 !important;
  fill: #111827 !important;
  line-height: 1.25;
}

.mermaid-chart-canvas :deep(.node.is-completed-node rect),
.mermaid-chart-canvas :deep(.node.is-completed-node polygon),
.mermaid-chart-canvas :deep(.node.is-completed-node circle),
.mermaid-chart-canvas :deep(.node.is-completed-node ellipse),
.mermaid-chart-canvas :deep(.node.is-completed-node path) {
  fill: #dcfce7 !important;
  stroke: #16a34a !important;
  stroke-width: 2px !important;
}

.mermaid-chart-canvas :deep(.node.is-completed-node .nodeLabel) {
  color: #14532d !important;
}

.mermaid-chart-canvas :deep(.node.is-partial-node rect),
.mermaid-chart-canvas :deep(.node.is-partial-node polygon),
.mermaid-chart-canvas :deep(.node.is-partial-node circle),
.mermaid-chart-canvas :deep(.node.is-partial-node ellipse),
.mermaid-chart-canvas :deep(.node.is-partial-node path) {
  fill: #ffedd5 !important;
  stroke: #ea580c !important;
  stroke-width: 2px !important;
}

.mermaid-chart-canvas :deep(.node.is-partial-node .nodeLabel) {
  color: #9a3412 !important;
}

.mermaid-chart-canvas :deep(.node.is-active-node) {
  filter: drop-shadow(0 0 8px rgba(37, 99, 235, 0.45));
}

.mermaid-chart-canvas :deep(.node.is-active-node rect),
.mermaid-chart-canvas :deep(.node.is-active-node polygon),
.mermaid-chart-canvas :deep(.node.is-active-node circle),
.mermaid-chart-canvas :deep(.node.is-active-node ellipse),
.mermaid-chart-canvas :deep(.node.is-active-node path) {
  stroke: #2563eb !important;
  stroke-width: 3px !important;
}

.mermaid-error {
  margin: 0;
  border: 1px solid #fecaca;
  border-radius: 8px;
  background: #fef2f2;
  color: #991b1b;
  padding: 12px 14px;
  font-weight: 700;
}
</style>
