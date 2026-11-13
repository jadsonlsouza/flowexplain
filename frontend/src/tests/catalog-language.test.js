import { afterEach, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import CatalogView from '../views/CatalogView.vue';
import PracticeView from '../views/PracticeView.vue';
import { locale } from '../lib/locale.js';

afterEach(() => locale.setLanguage('pt'));

it('reloads and clears the catalog when the interface language changes', async () => {
  locale.setLanguage('pt');
  const api = { listCatalogExercises: vi.fn(async ({ language }) => ({
    exercises: language === 'pt' ? [{ id: '1', title: 'Questão portuguesa' }] : [],
    subjects: [], page: 1, totalPages: 1, total: language === 'pt' ? 1 : 0,
  })) };
  const wrapper = mount(CatalogView, { props: { api } });
  await flushPromises();
  expect(wrapper.text()).toContain('Questão portuguesa');
  locale.setLanguage('en');
  await flushPromises();
  expect(api.listCatalogExercises).toHaveBeenLastCalledWith(expect.objectContaining({ language: 'en' }));
  expect(wrapper.text()).not.toContain('Questão portuguesa');
  expect(wrapper.text()).toContain('No questions found.');
  wrapper.unmount();
});

it('translates question controls while preserving the original statement', async () => {
  locale.setLanguage('en');
  const api = { getExercise: vi.fn(async () => ({ id: '1', title: 'Questão', prompt: 'Leia um número.', blocks: [], mermaid: 'flowchart TD' })) };
  const workerClient = { terminate: vi.fn() };
  const wrapper = mount(PracticeView, {
    props: { api, exerciseId: '1', workerClient },
    global: { stubs: { MermaidChart: true, StudentFlowPanel: true } },
  });
  await flushPromises();
  expect(wrapper.text()).toContain('Problem statement');
  expect(wrapper.text()).toContain('Leia um número.');
  expect(wrapper.text()).toContain('Python code');
  expect(wrapper.text()).toContain('Check solution');
  wrapper.unmount();
});
