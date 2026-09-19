import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import AuthoringStudyResultsView from '../views/AuthoringStudyResultsView.vue';

describe('AuthoringStudyResultsView', () => {
  it('shows session progress and opens completed submissions for private review', async () => {
    const api = {
      listAuthoringStudyResults: vi.fn(async () => [{
        id: 'study-1',
        name: 'Piloto',
        sessions: [{
          id: 'session-1', professorName: 'Ana', batchName: 'Piloto - Professor 1',
          submissions: [
            { id: 'submission-1', title: 'Somar valores', status: 'completed', durationSeconds: 42, review: null },
            { id: null, title: 'Calcular média', status: null, durationSeconds: null, review: null },
          ],
        }],
      }]),
      fetchAuthoringStudyExport: vi.fn(async () => ({ blob: new Blob(['csv']), filename: 'piloto.csv' })),
    };
    const wrapper = mount(AuthoringStudyResultsView, { props: { api, studyId: 'study-1' } });
    await flushPromises();

    expect(wrapper.text()).toContain('1 de 2 concluída(s)');
    expect(wrapper.text()).toContain('42 s');
    await wrapper.get('[data-testid="review-authoring-submission-submission-1"]').trigger('click');
    expect(wrapper.emitted('open-review')?.[0]).toEqual(['submission-1']);
  });
});
