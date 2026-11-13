<script setup>
import { locale } from '../lib/locale.js';
const { t } = locale;
import { computed, ref, useId } from 'vue';
import { ChevronDown, ChevronUp } from 'lucide-vue-next';
import MermaidChart from './MermaidChart.vue';
import { compareStudentFlow } from '../lib/flowComparison.js';
import { buildStudentFlow } from '../lib/studentFlow.js';

const props = defineProps({
  api: {
    type: Object,
    required: true,
  },
  exercise: {
    type: Object,
    required: true,
  },
  studentCode: {
    type: String,
    required: true,
  },
  workerClient: {
    type: Object,
    required: true,
  },
});

const isOpen = ref(true);
const activeTab = ref('ast');
const comparisonMode = ref('ast');
const tabList = ref(null);
const astResult = ref(null);
const abstractResult = ref(null);
const astLoading = ref(false);
const abstractLoading = ref(false);
const astError = ref('');
const abstractError = ref('');
let astRequestId = 0;
let abstractRequestId = 0;
const instanceId = useId();
const bodyId = `${instanceId}-student-flow-body`;
const tabOrder = ['ast', 'abstract', 'comparison'];
const tabIds = {
  ast: `${instanceId}-student-flow-tab-ast`,
  abstract: `${instanceId}-student-flow-tab-abstract`,
  comparison: `${instanceId}-student-flow-tab-comparison`,
};
const tabpanelIds = {
  ast: `${instanceId}-student-flow-panel-ast`,
  abstract: `${instanceId}-student-flow-panel-abstract`,
  comparison: `${instanceId}-student-flow-panel-comparison`,
};

const comparisonResult = computed(() => {
  if (comparisonMode.value === 'ast') {
    return astResult.value
      ? compareStudentFlow(
        astResult.value.flow,
        props.exercise.blocks || [],
        props.exercise.mermaid || '',
      )
      : null;
  }
  return abstractResult.value?.flow?.comparison || null;
});

const comparedFlow = computed(() => (
  comparisonMode.value === 'ast' ? astResult.value?.flow : abstractResult.value?.flow
));

const comparedSourceCode = computed(() => (
  comparisonMode.value === 'ast' ? astResult.value?.sourceCode : abstractResult.value?.sourceCode
));

function referenceLabel(nodeId) {
  return props.exercise.blocks?.find((block) => block.mermaidNodeId === nodeId)?.label || nodeId;
}

function studentLabel(nodeId) {
  return comparedFlow.value?.nodes?.find((node) => node.id === nodeId)?.label || nodeId;
}

function pathDifferenceLabel(difference) {
  if (difference.type === 'order') {
    return `Diferença de ordem: ${referenceLabel(difference.earlierReferenceNodeId)} e ${referenceLabel(difference.laterReferenceNodeId)}.`;
  }
  if (difference.type === 'decision-path') {
    return `Caminho incompleto em ${studentLabel(difference.studentNodeId)}: faltam ${(difference.missingLabels || []).join(' e ')}.`;
  }
  if (difference.type === 'edge') {
    const pathLabel = difference.label ? ` "${difference.label}"` : '';
    return `O caminho${pathLabel} entre ${referenceLabel(difference.referenceFrom)} e ${referenceLabel(difference.referenceTo)} está diferente.`;
  }
  return `Diferença de caminho em ${studentLabel(difference.studentNodeId)}.`;
}

function handleTabKeydown(event, currentTab) {
  const currentIndex = tabOrder.indexOf(currentTab);
  let nextIndex;

  if (event.key === 'ArrowRight') {
    nextIndex = (currentIndex + 1) % tabOrder.length;
  } else if (event.key === 'ArrowLeft') {
    nextIndex = (currentIndex - 1 + tabOrder.length) % tabOrder.length;
  } else if (event.key === 'Home') {
    nextIndex = 0;
  } else if (event.key === 'End') {
    nextIndex = tabOrder.length - 1;
  } else {
    return;
  }

  event.preventDefault();
  const nextTab = tabOrder[nextIndex];
  activeTab.value = nextTab;
  tabList.value?.querySelector(`[data-tab="${nextTab}"]`)?.focus();
}

async function generateAst() {
  isOpen.value = true;
  activeTab.value = 'ast';
  const requestId = astRequestId + 1;
  const sourceCode = props.studentCode;
  astRequestId = requestId;
  astError.value = '';

  if (!sourceCode.trim()) {
    astLoading.value = false;
    astError.value = 'Digite um código Python antes de gerar o fluxo AST.';
    return;
  }

  astLoading.value = true;

  try {
    const result = await props.workerClient.generateFlowTree(sourceCode);
    if (requestId !== astRequestId) {
      return;
    }
    if (!result?.syntaxOk || !result.tree) {
      astError.value = result?.error || 'Não foi possível analisar a sintaxe do código.';
      return;
    }

    const flow = buildStudentFlow(result.tree);
    isOpen.value = true;
    activeTab.value = 'ast';
    astResult.value = {
      flow,
      sourceCode,
    };
  } catch (error) {
    if (requestId === astRequestId) {
      astError.value = error?.message || 'Não foi possível gerar o fluxo AST.';
    }
  } finally {
    if (requestId === astRequestId) {
      astLoading.value = false;
    }
  }
}

async function generateAbstract() {
  isOpen.value = true;
  activeTab.value = 'abstract';
  const requestId = abstractRequestId + 1;
  const sourceCode = props.studentCode;
  abstractRequestId = requestId;
  abstractLoading.value = true;
  abstractError.value = '';

  try {
    const flow = await props.api.generateStudentFlow(props.exercise.id, {
      studentCode: sourceCode,
    });
    if (requestId !== abstractRequestId) {
      return;
    }

    isOpen.value = true;
    activeTab.value = 'abstract';
    abstractResult.value = { flow, sourceCode };
  } catch (error) {
    if (requestId === abstractRequestId) {
      abstractError.value = error?.message || 'Não foi possível gerar o fluxo abstrato.';
    }
  } finally {
    if (requestId === abstractRequestId) {
      abstractLoading.value = false;
    }
  }
}
</script>

<template>
  <section class="student-flow-panel">
    <header class="student-flow-panel__header">
      <h3>{{ t('Análise do código') }}</h3>
      <div class="student-flow-panel__header-controls">
        <div class="student-flow-panel__actions">
          <button
            data-testid="generate-ast"
            class="button secondary"
            type="button"
            :aria-busy="astLoading"
            @click="generateAst"
          >
            {{ t(astLoading ? 'Gerando fluxo AST...' : (astResult ? 'Gerar novamente' : 'Gerar fluxo AST')) }}
          </button>
          <button
            data-testid="generate-abstract"
            class="button secondary"
            type="button"
            :aria-busy="abstractLoading"
            @click="generateAbstract"
          >
            {{ t(abstractLoading ? 'Gerando fluxo abstrato...' : (abstractResult ? 'Gerar novamente' : 'Gerar fluxo abstrato')) }}
          </button>
        </div>
        <button
          data-testid="collapse-flow-panel"
          class="student-flow-panel__toggle"
          type="button"
          :aria-label="t(isOpen ? 'Recolher análise do código' : 'Expandir análise do código')"
          :title="t(isOpen ? 'Recolher análise do código' : 'Expandir análise do código')"
          :aria-expanded="isOpen"
          :aria-controls="bodyId"
          @click="isOpen = !isOpen"
        >
          <ChevronUp v-if="isOpen" :size="18" aria-hidden="true" />
          <ChevronDown v-else :size="18" aria-hidden="true" />
        </button>
      </div>
    </header>

    <div v-if="isOpen" :id="bodyId" class="student-flow-panel__body">
      <div ref="tabList" class="student-flow-panel__tabs" role="tablist" :aria-label="t('Tipos de análise')">
        <button
          :id="tabIds.ast"
          data-testid="tab-ast"
          data-tab="ast"
          role="tab"
          type="button"
          :aria-selected="activeTab === 'ast'"
          :aria-controls="tabpanelIds.ast"
          :tabindex="activeTab === 'ast' ? 0 : -1"
          @click="activeTab = 'ast'"
          @keydown="handleTabKeydown($event, 'ast')"
        >
          {{ t('Meu AST') }}
        </button>
        <button
          :id="tabIds.abstract"
          data-testid="tab-abstract"
          data-tab="abstract"
          role="tab"
          type="button"
          :aria-selected="activeTab === 'abstract'"
          :aria-controls="tabpanelIds.abstract"
          :tabindex="activeTab === 'abstract' ? 0 : -1"
          @click="activeTab = 'abstract'"
          @keydown="handleTabKeydown($event, 'abstract')"
        >
          {{ t('Abstrato') }}
        </button>
        <button
          :id="tabIds.comparison"
          data-testid="tab-comparison"
          data-tab="comparison"
          role="tab"
          type="button"
          :aria-selected="activeTab === 'comparison'"
          :aria-controls="tabpanelIds.comparison"
          :tabindex="activeTab === 'comparison' ? 0 : -1"
          @click="activeTab = 'comparison'"
          @keydown="handleTabKeydown($event, 'comparison')"
        >
          {{ t('Comparação') }}
        </button>
      </div>

      <div
        v-if="activeTab === 'ast'"
        :id="tabpanelIds.ast"
        role="tabpanel"
        :aria-labelledby="tabIds.ast"
      >
        <div v-if="astResult" class="student-flow-panel__result-heading">
          <span v-if="astResult.sourceCode !== studentCode" data-testid="stale-result">{{ t('Desatualizado') }}</span>
        </div>
        <p v-if="astError" data-testid="ast-error" class="status status-error" role="alert">{{ astError }}</p>
        <MermaidChart v-if="astResult" :code="astResult.flow.mermaid" />
        <p v-else>{{ t(astLoading ? 'Gerando fluxo AST...' : 'Gere o fluxo AST para visualizar a análise.') }}</p>
      </div>
      <div
        v-else-if="activeTab === 'abstract'"
        :id="tabpanelIds.abstract"
        role="tabpanel"
        :aria-labelledby="tabIds.abstract"
      >
        <div v-if="abstractResult" class="student-flow-panel__result-heading">
          <span v-if="abstractResult.sourceCode !== studentCode" data-testid="stale-result">{{ t('Desatualizado') }}</span>
        </div>
        <p v-if="abstractError" data-testid="abstract-error" class="status status-error" role="alert">{{ abstractError }}</p>
        <MermaidChart v-if="abstractResult" :code="abstractResult.flow.mermaid" />
        <p v-else>{{ t(abstractLoading ? 'Gerando fluxo abstrato...' : 'Gere o fluxo abstrato para visualizar a análise.') }}</p>
      </div>
      <div
        v-else
        :id="tabpanelIds.comparison"
        class="student-flow-comparison"
        role="tabpanel"
        :aria-labelledby="tabIds.comparison"
      >
        <div class="student-flow-panel__segment" :aria-label="t('Origem da comparação')">
          <button
            data-testid="comparison-mode-ast"
            type="button"
            :aria-pressed="comparisonMode === 'ast'"
            @click="comparisonMode = 'ast'"
          >
            AST
          </button>
          <button
            data-testid="comparison-mode-abstract"
            type="button"
            :aria-pressed="comparisonMode === 'abstract'"
            @click="comparisonMode = 'abstract'"
          >
            {{ t('Abstrato') }}
          </button>
        </div>

        <p
          v-if="comparedSourceCode && comparedSourceCode !== studentCode"
          data-testid="stale-result"
          class="student-flow-panel__stale"
        >
          {{ t('Desatualizado') }}
        </p>

        <template v-if="comparisonResult">
          <p v-if="comparisonResult.summary" class="student-flow-comparison__summary">
            {{ comparisonResult.summary }}
          </p>
          <ul class="student-flow-comparison__legend" :aria-label="t('Legenda da comparação')">
            <li class="is-match">{{ t('Correspondente') }}</li>
            <li class="is-path">{{ t('Diferença de caminho') }}</li>
            <li class="is-missing">{{ t('Ausente') }}</li>
            <li class="is-extra">{{ t('Extra informativo') }}</li>
          </ul>

          <div class="student-flow-comparison__sections">
            <section data-testid="comparison-matches" class="student-flow-comparison__section is-match">
              <h4>{{ t('Correspondentes') }}</h4>
              <ul v-if="comparisonResult.matches.length">
                <li v-for="match in comparisonResult.matches" :key="`${match.studentNodeId}-${match.referenceNodeId}`">
                  <strong>{{ studentLabel(match.studentNodeId) }}</strong>
                  <span>{{ t('Corresponde a') }} {{ referenceLabel(match.referenceNodeId) }}.</span>
                  <small>{{ match.reason }}</small>
                </li>
              </ul>
              <p v-else>{{ t('Nenhuma correspondência.') }}</p>
            </section>

            <section data-testid="comparison-missing" class="student-flow-comparison__section is-missing">
              <h4>{{ t('Ausentes') }}</h4>
              <ul v-if="comparisonResult.missingReferenceNodeIds.length">
                <li v-for="nodeId in comparisonResult.missingReferenceNodeIds" :key="nodeId">
                  {{ referenceLabel(nodeId) }}
                </li>
              </ul>
              <p v-else>{{ t('Nenhuma etapa ausente.') }}</p>
            </section>

            <section data-testid="comparison-extras" class="student-flow-comparison__section is-extra">
              <h4>{{ t('Extras') }}</h4>
              <ul v-if="comparisonResult.extraStudentNodeIds.length">
                <li v-for="nodeId in comparisonResult.extraStudentNodeIds" :key="nodeId">
                  <span>{{ studentLabel(nodeId) }}</span>
                  <small>{{ t('Informativo') }}</small>
                </li>
              </ul>
              <p v-else>{{ t('Nenhuma etapa extra.') }}</p>
            </section>

            <section data-testid="comparison-paths" class="student-flow-comparison__section is-path">
              <h4>{{ t('Diferenças de caminho') }}</h4>
              <ul v-if="comparisonResult.pathDifferences.length">
                <li v-for="(difference, index) in comparisonResult.pathDifferences" :key="`${difference.type}-${index}`">
                  {{ pathDifferenceLabel(difference) }}
                </li>
              </ul>
              <p v-else>{{ t('Nenhuma diferença de caminho.') }}</p>
            </section>
          </div>
        </template>
        <p v-else>
          {{ t(comparisonMode === 'ast' ? 'Gere o fluxo AST para comparar com o exercício.' : 'Gere o fluxo abstrato para comparar com o exercício.') }}
        </p>
      </div>
    </div>
  </section>
</template>
