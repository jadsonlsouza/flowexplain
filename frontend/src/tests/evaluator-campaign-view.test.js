import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import EvaluatorCampaignView from '../views/EvaluatorCampaignView.vue';

function createApi() {
  return {
    listEvaluatorExercises: vi.fn(async () => Array.from({ length: 6 }, (_, index) => ({
      id: `exercise-${index + 1}`,
      title: `Questão ${index + 1}`,
      canonicalExplanationAvailable: true,
    }))),
    listEvaluatorBatches: vi.fn(async () => []),
    createEvaluatorBatch: vi.fn(),
    deleteEvaluatorBatch: vi.fn(),
    evaluatorAllBatchesExportUrl: vi.fn(() => '#all'),
    evaluatorBatchExportUrl: vi.fn(() => '#batch'),
    createRandomEvaluatorBatches: vi.fn(async () => [
      { id: 'batch-1', name: 'Piloto - Avaliador 1', accessCode: 'CODE-1', exerciseCount: 3 },
      { id: 'batch-2', name: 'Piloto - Avaliador 2', accessCode: 'CODE-2', exerciseCount: 3 },
    ]),
  };
}

describe('EvaluatorCampaignView', () => {
  it('shows each reviewer completion percentage and question count inside the batch card', async () => {
    const api = createApi();
    api.listEvaluatorBatches.mockResolvedValue([{
      id: 'batch-1', name: 'Piloto', accessCode: 'CODE-1', exerciseCount: 100,
      reviewerProgress: [
        { reviewerName: 'Ana', completedCount: 10, totalCount: 100, percent: 10 },
        { reviewerName: 'Bruno', completedCount: 100, totalCount: 100, percent: 100 },
      ],
    }]);
    const wrapper = mount(EvaluatorCampaignView, { props: { api } });
    await flushPromises();

    const progress = wrapper.findAll('[role="progressbar"]');
    expect(progress).toHaveLength(2);
    expect(progress[0].attributes('aria-valuenow')).toBe('10');
    expect(progress[1].attributes('aria-valuenow')).toBe('100');
    expect(wrapper.text()).toContain('10 de 100 questões');
    expect(wrapper.text()).toContain('Ana');
    expect(wrapper.text()).toContain('Bruno');
  });

  it('refreshes reviewer progress without changing the batch or saved evaluations', async () => {
    const api = createApi();
    const batch = { id: 'batch-1', name: 'Piloto', accessCode: 'CODE-1', exerciseCount: 2 };
    api.listEvaluatorBatches
      .mockResolvedValueOnce([{ ...batch, reviewerProgress: [{
        reviewerName: 'Ana', completedCount: 0, totalCount: 2, percent: 0,
      }] }])
      .mockResolvedValueOnce([{ ...batch, reviewerProgress: [{
        reviewerName: 'Ana', completedCount: 1, totalCount: 2, percent: 50,
      }] }]);
    const wrapper = mount(EvaluatorCampaignView, { props: { api } });
    await flushPromises();

    await wrapper.get('[data-testid="refresh-evaluator-progress"]').trigger('click');
    await flushPromises();

    expect(api.listEvaluatorBatches).toHaveBeenCalledTimes(2);
    expect(wrapper.text()).toContain('1 de 2 questões concluídas');
    expect(wrapper.get('[role="progressbar"]').attributes('aria-valuenow')).toBe('50');
  });

  it('creates one non-repeating random batch for each evaluator', async () => {
    const api = createApi();
    const wrapper = mount(EvaluatorCampaignView, { props: { api } });
    await flushPromises();

    await wrapper.get('[data-testid="random-batch-name"]').setValue('Piloto');
    await wrapper.get('[data-testid="random-reviewer-count"]').setValue('2');
    await wrapper.get('[data-testid="random-questions-per-reviewer"]').setValue('3');
    await wrapper.get('[data-testid="create-random-evaluator-batches"]').trigger('click');
    await flushPromises();

    expect(api.createRandomEvaluatorBatches).toHaveBeenCalledWith({
      name: 'Piloto', reviewerCount: 2, questionsPerReviewer: 3,
    });
    expect(wrapper.text()).toContain('CODE-1');
    expect(wrapper.text()).toContain('CODE-2');
  });
});
