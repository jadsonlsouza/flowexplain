import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import EvaluatorReviewView from '../views/EvaluatorReviewView.vue';

const progress = {
  firstUncompletedQuestionId: 'question-1',
  questions: [{
    id: 'question-1',
    title: 'Somar valores',
    prompt: 'Leia os valores e some.',
    referenceCode: 'total = 0\nprint(total)',
    mermaid: 'flowchart TD\nA[Início] --> B[Fim]',
    generalReview: null,
    blockReviews: [],
    blocks: [{
      id: 'sum',
      mermaidNodeId: 'B',
      label: 'Somar valores',
      explanation: {
        summary: 'Atualiza o total.',
        pythonSnippet: 'total += valor',
        steps: ['Usa o valor atual.', 'Acumula no total.'],
      },
    }, {
      id: 'show',
      mermaidNodeId: 'C',
      label: 'Exibir resultado',
      explanation: {
        summary: 'Comunica a resposta produzida pelo algoritmo.',
        pythonSnippet: 'print(total)',
        steps: ['Apresenta ao usuário o total calculado.'],
      },
    }],
  }],
};

progress.questions[0].reviewBlocks = [
  ...progress.questions[0].blocks,
  {
    id: '__terminal__',
    mermaidNodeId: 'D',
    label: 'Fim',
    kind: 'terminal',
    explanation: {
      summary: 'Conclui a resolução do problema.',
      pythonSnippet: 'print(total)',
      steps: ['Encerra o fluxo após produzir a resposta.'],
    },
  },
];

function mountView(initialProgress = progress) {
  const api = {
    saveEvaluatorOpinion: vi.fn(async (sessionId, exerciseId, opinion) => ({
      review: { exerciseId, opinion, updatedAt: '2026-09-18T12:00:00Z' },
    })),
    saveEvaluatorBlockReview: vi.fn(async (sessionId, exerciseId, blockId, payload) => ({
      review: { exerciseId, blockId, ...payload, isCorrect: payload.decision === 'correct', updatedAt: '2026-09-18T12:00:00Z' },
    })),
    completeEvaluatorQuestion: vi.fn(async () => ({
      completion: { exerciseId: 'question-1', completedAt: '2026-09-18T12:01:00Z', nextQuestionId: null, sessionStatus: 'completed' },
    })),
  };
  const wrapper = mount(EvaluatorReviewView, {
    props: { api, session: { id: 'session-1' }, initialProgress },
    global: { stubs: { MermaidChart: { template: '<div data-testid="mermaid-chart" />' } } },
  });
  return { wrapper, api };
}

function deferred() {
  let resolve;
  const promise = new Promise((done) => { resolve = done; });
  return { promise, resolve };
}

describe('EvaluatorReviewView', () => {
  it('navigates directly between questions and marks completed questions green', async () => {
    const multipleQuestions = JSON.parse(JSON.stringify(progress));
    multipleQuestions.questions.push({
      ...JSON.parse(JSON.stringify(progress.questions[0])),
      id: 'question-2',
      title: 'Calcular média',
      completedAt: '2026-09-18T12:03:00Z',
    });
    const { wrapper } = mountView(multipleQuestions);

    const first = wrapper.get('[data-testid="evaluator-question-nav-question-1"]');
    const second = wrapper.get('[data-testid="evaluator-question-nav-question-2"]');
    expect(first.classes()).toContain('is-current');
    expect(second.classes()).toContain('is-completed');

    await wrapper.get('[data-testid="general-review-opinion"]').setValue('Rascunho da primeira questão.');
    await second.trigger('click');

    expect(wrapper.text()).toContain('Calcular média');
    expect(second.attributes('aria-current')).toBe('page');

    await first.trigger('click');
    expect(wrapper.get('[data-testid="general-review-opinion"]').element.value).toBe('Rascunho da primeira questão.');
  });

  it('requires a general opinion before opening the block explanations', async () => {
    const { wrapper, api } = mountView();

    expect(wrapper.get('[data-testid="general-review-next"]').attributes('disabled')).toBeDefined();

    await wrapper.get('[data-testid="general-review-opinion"]').setValue('O fluxo apresenta a lógica completa.');
    await wrapper.get('[data-testid="general-review-next"]').trigger('click');
    await flushPromises();

    expect(api.saveEvaluatorOpinion).toHaveBeenCalledWith(
      'session-1',
      'question-1',
      'O fluxo apresenta a lógica completa.',
    );
    expect(wrapper.get('[data-testid="block-review"]').text()).toContain('Somar valores');
    expect(wrapper.text()).toContain('Observação opcional');
  });

  it('offers only correct and incorrect decisions for the current block', async () => {
    const { wrapper, api } = mountView();

    await wrapper.get('[data-testid="general-review-opinion"]').setValue('O fluxo apresenta a lógica completa.');
    await wrapper.get('[data-testid="general-review-next"]').trigger('click');
    await flushPromises();
    expect(wrapper.find('[data-testid="decision-partial"]').exists()).toBe(false);
    expect(wrapper.findAll('input[type="radio"]')).toHaveLength(2);

    await wrapper.get('input[value="incorrect"]').setValue();
    await flushPromises();

    expect(api.saveEvaluatorBlockReview).toHaveBeenCalledWith(
      'session-1',
      'question-1',
      'sum',
      { decision: 'incorrect', observation: '' },
    );
    expect(wrapper.get('.button.primary').attributes('disabled')).toBeUndefined();
  });

  it('navigates between pedagogical explanations while highlighting the active block', async () => {
    const { wrapper } = mountView();

    await wrapper.get('[data-testid="general-review-opinion"]').setValue('O fluxo está completo.');
    await wrapper.get('[data-testid="general-review-next"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="block-purpose"]').text()).toContain('Atualiza o total');
    expect(wrapper.get('[data-testid="block-code"]').text()).toContain('total += valor');
    expect(wrapper.get('[data-testid="mermaid-chart"]').attributes('active-node-id')).toBe('B');

    await wrapper.get('input[value="incorrect"]').setValue();
    await flushPromises();
    await wrapper.get('[data-testid="block-next"]').trigger('click');

    expect(wrapper.get('[data-testid="block-purpose"]').text()).toContain('Comunica a resposta');
    expect(wrapper.get('[data-testid="block-code"]').text()).toContain('print(total)');
  });

  it('allows moving to the next block while the decision is still being persisted', async () => {
    const pending = deferred();
    const { wrapper, api } = mountView();
    api.saveEvaluatorBlockReview.mockImplementationOnce(() => pending.promise);

    await wrapper.get('[data-testid="general-review-opinion"]').setValue('O fluxo está completo.');
    await wrapper.get('[data-testid="general-review-next"]').trigger('click');
    await flushPromises();
    await wrapper.get('input[value="correct"]').setValue();

    expect(wrapper.get('[data-testid="block-next"]').attributes('disabled')).toBeUndefined();
    await wrapper.get('[data-testid="block-next"]').trigger('click');
    expect(wrapper.get('[data-testid="block-review"]').text()).toContain('Exibir resultado');

    pending.resolve({ review: { blockId: 'sum', decision: 'correct', isCorrect: true, observation: '' } });
    await flushPromises();
  });

  it('includes the terminal explanation as the final reviewable step', async () => {
    const { wrapper } = mountView();

    await wrapper.get('[data-testid="general-review-opinion"]').setValue('O fluxo está completo.');
    await wrapper.get('[data-testid="general-review-next"]').trigger('click');
    await flushPromises();

    for (let index = 0; index < 2; index += 1) {
      await wrapper.get('input[value="incorrect"]').setValue();
      await flushPromises();
      await wrapper.get('[data-testid="block-next"]').trigger('click');
    }

    expect(wrapper.get('[data-testid="block-review"]').text()).toContain('Fim');
    expect(wrapper.get('[data-testid="block-purpose"]').text()).toContain('Conclui a resolução');
    expect(wrapper.get('[data-testid="mermaid-chart"]').attributes('active-node-id')).toBe('D');
    expect(wrapper.get('[data-testid="block-next"]').text()).toContain('Concluir questão');
  });
});
