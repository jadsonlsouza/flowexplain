import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import StudentFlowPanel from '../components/StudentFlowPanel.vue';

const exercise = {
  id: 'exercise-1',
  blocks: [{
    mermaidNodeId: 'B',
    label: 'Exibir resultado',
    kind: 'output',
    rubric: { acceptedEvidence: [{ type: 'call', name: 'print' }] },
  }],
};

function createFlow(label = 'Exibir resultado') {
  return {
    mermaid: `flowchart TD\nS1(["Início"])\nS2[/"${label}"/]\nS3(["Fim"])\nS1 --> S2\nS2 --> S3`,
    nodes: [
      { id: 'S1', label: 'Início', kind: 'start', lines: [], evidence: [] },
      {
        id: 'S2',
        label,
        kind: 'output',
        lines: [1],
        evidence: [{ type: 'call', name: 'print' }],
      },
      { id: 'S3', label: 'Fim', kind: 'end', lines: [], evidence: [] },
    ],
    edges: [
      { from: 'S1', to: 'S2', label: '' },
      { from: 'S2', to: 'S3', label: '' },
    ],
    comparison: {
      matches: [{
        studentNodeId: 'S2',
        referenceNodeId: 'B',
        reason: 'A saída corresponde.',
      }],
      missingReferenceNodeIds: [],
      extraStudentNodeIds: [],
      pathDifferences: [],
      summary: 'Fluxos correspondentes.',
    },
  };
}

function createComparisonFlow() {
  return {
    mermaid: 'flowchart TD\nS1(["Início"])\nS2[/"Exibir resultado"/]\nS3["Validar dados"]\nS4(["Fim"])\nS1 --> S2\nS2 --> S3\nS3 --> S4',
    nodes: [
      { id: 'S1', label: 'Início', kind: 'start', lines: [], evidence: [] },
      {
        id: 'S2',
        label: 'Exibir resultado',
        kind: 'output',
        lines: [1],
        evidence: [{ type: 'call', name: 'print' }],
      },
      {
        id: 'S3',
        label: 'Validar dados',
        kind: 'process',
        lines: [2],
        evidence: [{ type: 'call', name: 'validar' }],
      },
      { id: 'S4', label: 'Fim', kind: 'end', lines: [], evidence: [] },
    ],
    edges: [
      { from: 'S1', to: 'S2', label: '' },
      { from: 'S2', to: 'S3', label: '' },
      { from: 'S3', to: 'S4', label: '' },
    ],
    comparison: {
      matches: [{
        studentNodeId: 'S2',
        referenceNodeId: 'B',
        reason: 'A saída corresponde ao resultado esperado.',
      }],
      missingReferenceNodeIds: ['C'],
      extraStudentNodeIds: ['S3'],
      pathDifferences: [{
        type: 'order',
        earlierReferenceNodeId: 'B',
        earlierStudentNodeId: 'S2',
        laterReferenceNodeId: 'C',
        laterStudentNodeId: 'S3',
      }],
      summary: 'Há uma etapa adicional e uma diferença de caminho.',
    },
  };
}

function moduleTree() {
  return {
    type: 'Module',
    fields: {
      body: [{
        type: 'Expr',
        lineno: 1,
        endLineno: 1,
        fields: {
          value: {
            type: 'Call',
            fields: {
              func: { type: 'Name', fields: { id: 'print' } },
              args: [],
              keywords: [],
            },
          },
        },
      }],
    },
  };
}

function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });

  return { promise, resolve, reject };
}

function mountPanel(overrides = {}) {
  const api = overrides.api || {
    generateStudentFlow: vi.fn(async () => createFlow('Fluxo abstrato')),
  };
  const workerClient = overrides.workerClient || {
    generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: moduleTree() })),
  };
  const wrapper = mount(StudentFlowPanel, {
    props: {
      api,
      exercise,
      studentCode: 'print(10)',
      workerClient,
      ...overrides.props,
    },
    global: {
      stubs: {
        MermaidChart: {
          props: ['code'],
          template: '<div data-testid="mermaid-chart">{{ code }}</div>',
        },
      },
    },
  });

  return { api, workerClient, wrapper };
}

describe('StudentFlowPanel explicit generation', () => {
  it('calls generators only from their explicit commands', async () => {
    const { api, workerClient, wrapper } = mountPanel();

    expect(workerClient.generateFlowTree).not.toHaveBeenCalled();
    expect(api.generateStudentFlow).not.toHaveBeenCalled();

    await wrapper.get('[data-testid="collapse-flow-panel"]').trigger('click');
    await wrapper.get('[data-testid="collapse-flow-panel"]').trigger('click');
    await wrapper.get('[data-testid="tab-abstract"]').trigger('click');
    await wrapper.get('[data-testid="tab-comparison"]').trigger('click');
    await wrapper.get('[data-testid="tab-ast"]').trigger('click');

    expect(workerClient.generateFlowTree).not.toHaveBeenCalled();
    expect(api.generateStudentFlow).not.toHaveBeenCalled();

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await flushPromises();

    expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(1);
    expect(workerClient.generateFlowTree).toHaveBeenCalledWith('print(10)');
    expect(api.generateStudentFlow).not.toHaveBeenCalled();

    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await flushPromises();

    expect(api.generateStudentFlow).toHaveBeenCalledTimes(1);
    expect(api.generateStudentFlow).toHaveBeenCalledWith('exercise-1', {
      studentCode: 'print(10)',
    });
    expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(1);
  });

  it('opens the panel and selects the generated flow when a collapsed command runs', async () => {
    const { wrapper } = mountPanel();

    await wrapper.get('[data-testid="collapse-flow-panel"]').trigger('click');
    expect(wrapper.get('[data-testid="collapse-flow-panel"]').attributes('aria-expanded')).toBe('false');

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="collapse-flow-panel"]').attributes('aria-expanded')).toBe('true');
    expect(wrapper.get('[data-testid="tab-ast"]').attributes('aria-selected')).toBe('true');

    await wrapper.get('[data-testid="collapse-flow-panel"]').trigger('click');
    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="collapse-flow-panel"]').attributes('aria-expanded')).toBe('true');
    expect(wrapper.get('[data-testid="tab-abstract"]').attributes('aria-selected')).toBe('true');
  });

  it('preserves generated flows across tabs and collapse cycles', async () => {
    const { wrapper } = mountPanel();

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await flushPromises();
    expect(wrapper.get('[data-testid="generate-ast"]').text()).toBe('Gerar novamente');
    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Exibir saída');

    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await flushPromises();
    expect(wrapper.get('[data-testid="generate-abstract"]').text()).toBe('Gerar novamente');
    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Fluxo abstrato');

    await wrapper.get('[data-testid="tab-ast"]').trigger('click');
    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Exibir saída');

    await wrapper.get('[data-testid="collapse-flow-panel"]').trigger('click');
    expect(wrapper.find('[data-testid="mermaid-chart"]').exists()).toBe(false);
    await wrapper.get('[data-testid="collapse-flow-panel"]').trigger('click');

    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Exibir saída');
  });

  it('marks each saved result as stale after code changes without generating again', async () => {
    const { api, workerClient, wrapper } = mountPanel();

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await flushPromises();
    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await flushPromises();

    await wrapper.setProps({ studentCode: 'print(20)' });

    expect(wrapper.get('[data-testid="stale-result"]').text()).toBe('Desatualizado');
    expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(1);
    expect(api.generateStudentFlow).toHaveBeenCalledTimes(1);

    await wrapper.get('[data-testid="tab-ast"]').trigger('click');
    expect(wrapper.get('[data-testid="stale-result"]').text()).toBe('Desatualizado');
    expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(1);
    expect(api.generateStudentFlow).toHaveBeenCalledTimes(1);
  });

  it('keeps the last successful flows when regeneration fails', async () => {
    const api = {
      generateStudentFlow: vi.fn()
        .mockResolvedValueOnce(createFlow('Abstrato válido'))
        .mockRejectedValueOnce(new Error('Serviço abstrato indisponível.')),
    };
    const workerClient = {
      generateFlowTree: vi.fn()
        .mockResolvedValueOnce({ syntaxOk: true, tree: moduleTree() })
        .mockResolvedValueOnce({ syntaxOk: false, error: 'Erro de sintaxe na linha 2.' }),
    };
    const { wrapper } = mountPanel({ api, workerClient });

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await flushPromises();
    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="ast-error"]').text()).toContain('Erro de sintaxe na linha 2.');
    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Exibir saída');

    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await flushPromises();
    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="abstract-error"]').text()).toContain('Serviço abstrato indisponível.');
    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Abstrato válido');
  });

  it('keeps AST and abstract requests independent when they overlap', async () => {
    const astRequest = createDeferred();
    const abstractRequest = createDeferred();
    const { wrapper } = mountPanel({
      api: { generateStudentFlow: vi.fn(() => abstractRequest.promise) },
      workerClient: { generateFlowTree: vi.fn(() => astRequest.promise) },
    });

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');

    abstractRequest.resolve(createFlow('Abstrato concorrente'));
    await flushPromises();
    astRequest.resolve({ syntaxOk: true, tree: moduleTree() });
    await flushPromises();

    expect(wrapper.get('[data-testid="generate-ast"]').text()).toBe('Gerar novamente');
    expect(wrapper.get('[data-testid="generate-abstract"]').text()).toBe('Gerar novamente');
  });

  it('ignores older responses from each generator', async () => {
    const oldAst = createDeferred();
    const newAst = createDeferred();
    const oldAbstract = createDeferred();
    const newAbstract = createDeferred();
    const api = {
      generateStudentFlow: vi.fn()
        .mockReturnValueOnce(oldAbstract.promise)
        .mockReturnValueOnce(newAbstract.promise),
    };
    const workerClient = {
      generateFlowTree: vi.fn()
        .mockReturnValueOnce(oldAst.promise)
        .mockReturnValueOnce(newAst.promise),
    };
    const { wrapper } = mountPanel({ api, workerClient });

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    newAst.resolve({ syntaxOk: true, tree: moduleTree() });
    await flushPromises();
    oldAst.resolve({ syntaxOk: false, error: 'Erro antigo.' });
    await flushPromises();

    expect(wrapper.find('[data-testid="ast-error"]').exists()).toBe(false);
    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Exibir saída');

    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    newAbstract.resolve(createFlow('Abstrato novo'));
    await flushPromises();
    oldAbstract.resolve(createFlow('Abstrato antigo'));
    await flushPromises();

    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).toContain('Abstrato novo');
    expect(wrapper.get('[data-testid="mermaid-chart"]').text()).not.toContain('Abstrato antigo');
  });

  it('switches between local AST and remote abstract comparisons with four sections', async () => {
    const comparisonExercise = {
      ...exercise,
      blocks: [
        exercise.blocks[0],
        {
          mermaidNodeId: 'C',
          label: 'Ler entrada',
          kind: 'input',
          rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
        },
      ],
    };
    const { wrapper } = mountPanel({
      api: { generateStudentFlow: vi.fn(async () => createComparisonFlow()) },
      props: { exercise: comparisonExercise },
    });

    await wrapper.get('[data-testid="generate-ast"]').trigger('click');
    await flushPromises();
    await wrapper.get('[data-testid="generate-abstract"]').trigger('click');
    await flushPromises();
    await wrapper.get('[data-testid="tab-comparison"]').trigger('click');

    expect(wrapper.get('[data-testid="comparison-mode-ast"]').attributes('aria-pressed')).toBe('true');
    expect(wrapper.get('[data-testid="comparison-matches"]').text()).toContain('Exibir saída');
    expect(wrapper.get('[data-testid="comparison-missing"]').text()).toContain('Ler entrada');
    expect(wrapper.get('[data-testid="comparison-extras"]').exists()).toBe(true);
    expect(wrapper.get('[data-testid="comparison-paths"]').exists()).toBe(true);

    await wrapper.get('[data-testid="comparison-mode-abstract"]').trigger('click');

    expect(wrapper.get('[data-testid="comparison-mode-abstract"]').attributes('aria-pressed')).toBe('true');
    expect(wrapper.get('[data-testid="comparison-matches"]').text()).toContain('A saída corresponde');
    expect(wrapper.get('[data-testid="comparison-missing"]').text()).toContain('Ler entrada');
    expect(wrapper.get('[data-testid="comparison-extras"]').text()).toContain('Validar dados');
    expect(wrapper.get('[data-testid="comparison-extras"]').text()).toContain('Informativo');
    expect(wrapper.get('[data-testid="comparison-paths"]').text()).toContain('Diferença de ordem');
  });
});
