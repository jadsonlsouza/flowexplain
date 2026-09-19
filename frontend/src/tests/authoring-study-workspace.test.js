import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import AuthoringStudyWorkspaceView from '../views/AuthoringStudyWorkspaceView.vue';

vi.mock('../components/VisualFlowEditor.vue', () => ({
  default: {
    props: ['graph', 'readonly'],
    emits: ['update:graph'],
    template: '<div data-testid="visual-flow-editor" :data-readonly="readonly"><button data-testid="editor-change" @click="$emit(\'update:graph\', { nodes: [{ id: \'n1\', kind: \'process\', label: \'Calcular\', x: 1, y: 2 }], edges: [] })">Mudar</button></div>',
  },
}));

const emptyGraph = { nodes: [], edges: [] };
const startedGraph = { nodes: [{ id: 'n1', kind: 'terminal', label: 'Início', x: 10, y: 10 }], edges: [] };

function buildProgress() {
  return {
    questions: [
      {
        id: 'question-1',
        title: 'Primeira questão',
        prompt: 'Leia um valor.',
        referenceCode: 'valor = int(input())',
        submission: null,
      },
      {
        id: 'question-2',
        title: 'Segunda questão',
        prompt: 'Mostre um valor.',
        referenceCode: 'print(valor)',
        submission: { id: 'submission-2', status: 'draft', graph: startedGraph, startedAt: '2026-09-19T12:00:00+00:00', completedAt: null },
      },
    ],
  };
}

function buildApi() {
  return {
    startAuthoringStudySubmission: vi.fn(async () => ({
      id: 'submission-1', status: 'draft', graph: emptyGraph, startedAt: '2026-09-19T12:00:00+00:00', completedAt: null,
    })),
    saveAuthoringStudySubmissionDraft: vi.fn(async (_sessionId, _questionId, graph) => ({
      id: 'submission-1', status: 'draft', graph, startedAt: '2026-09-19T12:00:00+00:00', completedAt: null,
    })),
    completeAuthoringStudySubmission: vi.fn(async (_sessionId, _questionId, graph) => ({
      id: 'submission-1', status: 'completed', graph, startedAt: '2026-09-19T12:00:00+00:00', completedAt: '2026-09-19T12:02:00+00:00', durationSeconds: 120,
    })),
  };
}

function mountWorkspace(options = {}) {
  return mount(AuthoringStudyWorkspaceView, {
    props: {
      api: buildApi(),
      session: { id: 'session-1', professorName: 'Ana' },
      initialProgress: buildProgress(),
      ...options,
    },
  });
}

describe('AuthoringStudyWorkspaceView', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('starts the server timer only after the teacher explicitly clicks Iniciar', async () => {
    const api = buildApi();
    const wrapper = mountWorkspace({ api });

    expect(api.startAuthoringStudySubmission).not.toHaveBeenCalled();
    expect(wrapper.find('[data-testid="visual-flow-editor"]').exists()).toBe(false);

    await wrapper.get('[data-testid="authoring-start-question-1"]').trigger('click');

    expect(api.startAuthoringStudySubmission).toHaveBeenCalledWith('session-1', 'question-1');
    expect(wrapper.find('[data-testid="visual-flow-editor"]').exists()).toBe(true);
    expect(wrapper.text()).toContain('Tempo em andamento');
  });

  it('allows free question navigation and resumes the saved draft graph', async () => {
    const wrapper = mountWorkspace();

    await wrapper.get('[data-testid="authoring-question-nav-question-2"]').trigger('click');

    expect(wrapper.text()).toContain('Segunda questão');
    expect(wrapper.find('[data-testid="visual-flow-editor"]').exists()).toBe(true);
  });

  it('debounces graph drafts and finalizes an imperfect graph with one node', async () => {
    const api = buildApi();
    const wrapper = mountWorkspace({ api });

    await wrapper.get('[data-testid="authoring-start-question-1"]').trigger('click');
    await wrapper.get('[data-testid="editor-change"]').trigger('click');
    expect(api.saveAuthoringStudySubmissionDraft).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(700);
    expect(api.saveAuthoringStudySubmissionDraft).toHaveBeenCalledWith('session-1', 'question-1', expect.objectContaining({
      nodes: [expect.objectContaining({ id: 'n1' })],
    }));

    await wrapper.get('[data-testid="authoring-complete-question-1"]').trigger('click');
    expect(api.completeAuthoringStudySubmission).toHaveBeenCalledWith('session-1', 'question-1', expect.objectContaining({
      nodes: [expect.objectContaining({ id: 'n1' })],
    }));
    expect(wrapper.find('[data-testid="visual-flow-editor"]').attributes('data-readonly')).toBe('true');
  });

  it('preserves a pending draft locally when the workspace closes before debounce', async () => {
    const wrapper = mountWorkspace();

    await wrapper.get('[data-testid="authoring-start-question-1"]').trigger('click');
    await wrapper.get('[data-testid="editor-change"]').trigger('click');
    wrapper.unmount();

    const stored = JSON.parse(sessionStorage.getItem('authoring-study-draft:session-1:question-1'));
    expect(stored.nodes[0]).toMatchObject({ id: 'n1', label: 'Calcular' });
  });

  it('does not render private reference Mermaid, metrics, score, review, or decisions', () => {
    const wrapper = mountWorkspace({
      initialProgress: {
        questions: [{
          ...buildProgress().questions[0],
          referenceMermaid: 'flowchart TD\nA(["Secret"])',
          metrics: { score: 100 },
          review: { decision: 'correct' },
        }],
      },
    });
    const publicMarkup = wrapper.html().toLowerCase();

    expect(publicMarkup).not.toContain('referenceMermaid'.toLowerCase());
    expect(publicMarkup).not.toContain('score');
    expect(publicMarkup).not.toContain('metrics');
    expect(publicMarkup).not.toContain('review');
    expect(publicMarkup).not.toContain('secret');
    expect(wrapper.vm.progress.questions[0]).not.toHaveProperty('referenceMermaid');
    expect(wrapper.vm.progress.questions[0]).not.toHaveProperty('metrics');
    expect(wrapper.vm.progress.questions[0]).not.toHaveProperty('review');
  });
});
