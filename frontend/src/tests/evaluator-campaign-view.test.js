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
