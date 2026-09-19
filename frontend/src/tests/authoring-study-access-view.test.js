import { beforeEach, describe, expect, it, vi } from 'vitest';
import { mount } from '@vue/test-utils';
import AuthoringStudyAccessView from '../views/AuthoringStudyAccessView.vue';

function buildApi() {
  return {
    setAuthoringStudyAccessCode: vi.fn(),
    openAuthoringStudySession: vi.fn(async () => ({
      session: { id: 'session-1', professorName: 'Ana' },
      progress: { questions: [] },
    })),
  };
}

describe('AuthoringStudyAccessView', () => {
  beforeEach(() => {
    window.sessionStorage.clear();
  });

  it('opens the teacher session and persists only its public resume context', async () => {
    const api = buildApi();
    const wrapper = mount(AuthoringStudyAccessView, { props: { api } });

    await wrapper.get('[data-testid="authoring-access-code"]').setValue(' author-123 ');
    await wrapper.get('[data-testid="authoring-professor-name"]').setValue(' Ana Maria ');
    await wrapper.get('form').trigger('submit');

    expect(api.setAuthoringStudyAccessCode).toHaveBeenCalledWith('AUTHOR-123');
    expect(api.openAuthoringStudySession).toHaveBeenCalledWith({
      accessCode: 'AUTHOR-123',
      professorName: 'Ana Maria',
    });
    expect(window.sessionStorage.getItem('authoring-study-access-code')).toBe('AUTHOR-123');
    expect(window.sessionStorage.getItem('authoring-study-session-id')).toBe('session-1');
    expect(wrapper.emitted('opened')?.[0]?.[0]).toMatchObject({
      session: { id: 'session-1' },
      progress: { questions: [] },
    });
  });
});
