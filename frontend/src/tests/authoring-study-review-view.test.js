import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import AuthoringStudyReviewView from '../views/AuthoringStudyReviewView.vue';

describe('AuthoringStudyReviewView', () => {
  it('shows private comparison data and saves a correct or incorrect review immediately', async () => {
    const api = {
      getAuthoringStudySubmission: vi.fn(async () => ({
        id: 'submission-1', status: 'completed', mermaid: 'flowchart TD\nA(["Início"])', durationSeconds: 38,
        exercise: {
          title: 'Somar valores', prompt: 'Leia e some valores.', referenceCode: 'total = 0',
          referenceMermaid: 'flowchart TD\nA(["Início"])',
        },
        metrics: { score: 84, stepCoverage: 90, shapeFidelity: 80 },
        review: null,
      })),
      saveAuthoringStudyReview: vi.fn(async (id, payload) => ({
        review: { submissionId: id, ...payload, reviewedAt: '2026-09-19T10:00:00Z' },
      })),
    };
    const wrapper = mount(AuthoringStudyReviewView, {
      props: { api, submissionId: 'submission-1' },
      global: { stubs: { MermaidChart: { template: '<div data-testid="mermaid-chart" />' } } },
    });
    await flushPromises();

    expect(wrapper.text()).toContain('84%');
    expect(wrapper.text()).toContain('Leia e some valores.');
    await wrapper.get('[data-testid="authoring-review-correct"]').setValue();
    await flushPromises();
    expect(api.saveAuthoringStudyReview).toHaveBeenCalledWith('submission-1', {
      decision: 'correct', comment: '',
    });

    await wrapper.get('[data-testid="authoring-review-comment"]').setValue('Representação clara.');
    await wrapper.get('[data-testid="save-authoring-review-comment"]').trigger('click');
    await flushPromises();
    expect(api.saveAuthoringStudyReview).toHaveBeenLastCalledWith('submission-1', {
      decision: 'correct', comment: 'Representação clara.',
    });
  });
});
