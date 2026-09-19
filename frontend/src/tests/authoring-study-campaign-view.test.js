import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import AuthoringStudyCampaignView from '../views/AuthoringStudyCampaignView.vue';

function createApi() {
  return {
    setAuthoringAdminKey: vi.fn(),
    listAuthoringStudyExercises: vi.fn(async () => [
      { id: 'exercise-1', title: 'Somar valores', subjectName: 'Laços' },
      { id: 'exercise-2', title: 'Calcular média', subjectName: 'Condições' },
    ]),
    listAuthoringStudies: vi.fn(async () => [{
      id: 'study-1',
      name: 'Piloto',
      batches: [{ id: 'batch-1', name: 'Piloto - Professor 1', accessCode: 'STUDY-1', exerciseCount: 2 }],
    }]),
    createAuthoringStudy: vi.fn(async () => ({
      study: { id: 'study-2', name: 'Manual' },
      batches: [{ id: 'batch-2', name: 'Manual - Professor 1', accessCode: 'MANUAL-1', exerciseCount: 1 }],
    })),
    createRandomAuthoringStudy: vi.fn(async () => ({
      study: { id: 'study-3', name: 'Aleatório' },
      batches: [
        { id: 'batch-3', name: 'Aleatório - Professor 1', accessCode: 'RANDOM-1', exerciseCount: 1 },
        { id: 'batch-4', name: 'Aleatório - Professor 2', accessCode: 'RANDOM-2', exerciseCount: 1 },
      ],
    })),
    deleteAuthoringStudy: vi.fn(async () => ({ deletedStudyId: 'study-1' })),
    fetchAuthoringStudyExport: vi.fn(async () => ({ blob: new Blob(['csv']), filename: 'autoria.csv' })),
  };
}

describe('AuthoringStudyCampaignView', () => {
  it('keeps the administrator key only in session storage and creates manual and random studies', async () => {
    const api = createApi();
    const wrapper = mount(AuthoringStudyCampaignView, { props: { api, adminKey: '' } });

    await wrapper.get('[data-testid="authoring-admin-key"]').setValue('runtime-key');
    expect(wrapper.find('[data-testid="authoring-study-name"]').exists()).toBe(false);
    await wrapper.get('[data-testid="authoring-admin-key-save"]').trigger('click');
    await flushPromises();
    expect(sessionStorage.getItem('authoring-study-admin-key')).toBe('runtime-key');
    expect(wrapper.emitted('update:admin-key')?.[0]).toEqual(['runtime-key']);

    await wrapper.get('[data-testid="authoring-study-name"]').setValue('Manual');
    await wrapper.get('[data-testid="authoring-exercise-exercise-1"]').setValue();
    await wrapper.get('[data-testid="create-authoring-study"]').trigger('click');
    await flushPromises();
    expect(api.createAuthoringStudy).toHaveBeenCalledWith({ name: 'Manual', exerciseIds: ['exercise-1'] });
    expect(wrapper.text()).toContain('MANUAL-1');

    await wrapper.get('[data-testid="authoring-random-name"]').setValue('Aleatório');
    await wrapper.get('[data-testid="authoring-professor-count"]').setValue('2');
    await wrapper.get('[data-testid="authoring-questions-per-professor"]').setValue('1');
    await wrapper.get('[data-testid="create-random-authoring-study"]').trigger('click');
    await flushPromises();
    expect(api.createRandomAuthoringStudy).toHaveBeenCalledWith({
      name: 'Aleatório', professorCount: 2, questionsPerProfessor: 1,
    });
    expect(wrapper.text()).toContain('RANDOM-2');
  });

  it('requires confirmation before deleting and lets the administrator open progress', async () => {
    const api = createApi();
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    const wrapper = mount(AuthoringStudyCampaignView, { props: { api, adminKey: 'runtime-key' } });
    await flushPromises();

    await wrapper.get('[role="tablist"] button:last-child').trigger('click');

    await wrapper.get('[data-testid="authoring-study-progress-study-1"]').trigger('click');
    expect(wrapper.emitted('open-results')?.[0]).toEqual(['study-1']);

    await wrapper.get('[data-testid="delete-authoring-study-study-1"]').trigger('click');
    await flushPromises();
    expect(confirmSpy).toHaveBeenCalled();
    expect(api.deleteAuthoringStudy).toHaveBeenCalledWith('study-1');
  });
});
