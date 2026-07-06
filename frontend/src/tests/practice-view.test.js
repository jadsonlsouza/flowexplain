import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import App from '../App.vue';
import { createWorkerClient } from '../lib/pyodideWorkerClient.js';
import CatalogView from '../views/CatalogView.vue';

let mockApi;

vi.mock('../api/client.js', () => ({
  ApiClient: vi.fn(() => mockApi),
}));

function createDeferred() {
  let resolve;
  let reject;
  const promise = new Promise((promiseResolve, promiseReject) => {
    resolve = promiseResolve;
    reject = promiseReject;
  });

  return { promise, resolve, reject };
}

describe('App teacher workflow', () => {
  beforeEach(() => {
    mockApi = {
      listSubjects: vi.fn(async () => [
        { id: 'loops', name: 'Laços', exercise_count: 1 },
      ]),
      listExercises: vi.fn(async () => [
        { id: 'ex-1', title: 'Soma pares', status: 'Publicado' },
      ]),
      createDraft: vi.fn(async () => ({
        id: 'draft-1',
        title: 'Soma guiada',
        subject: { name: 'Laços' },
        mermaid: 'flowchart TD',
        blocks: [{ id: 'b1', label: 'Entrada', description: 'Ler n' }],
        examples: [{ label: 'Exemplo 1', stdin: '2\n', expected_stdout: '4\n' }],
        generationPayload: {
          title: 'Soma guiada',
          subject: 'Laços',
          prompt: 'Leia um número.',
          referenceCode: 'print(4)',
          mermaid: 'flowchart TD',
          blocks: [{ id: 'b1', label: 'Entrada', description: 'Ler n' }],
          examples: [{ label: 'Exemplo 1', stdin: '2\n', expected_stdout: '4\n' }],
        },
      })),
      updateDraft: vi.fn(async (_id, payload) => ({
        id: 'draft-1',
        ...payload,
        subject: { name: payload.subject },
        generationPayload: payload,
      })),
      approveExercise: vi.fn(async () => ({ id: 'ex-1' })),
    };
  });

  it('loads catalog subjects and opens an exercise from the catalog', async () => {
    const wrapper = mount(App);
    await flushPromises();

    expect(wrapper.text()).toContain('Assuntos');
    expect(wrapper.text()).toContain('Laços');

    await wrapper.get('button.catalog-card').trigger('click');
    await flushPromises();

    expect(mockApi.listExercises).toHaveBeenCalledWith('loops');
    expect(wrapper.text()).toContain('Soma pares');

    await wrapper.get('button.exercise-card').trigger('click');

    expect(wrapper.text()).toContain('Exercício selecionado');
    expect(wrapper.text()).toContain('ID: ex-1');
  });

  it('creates, saves, and approves a draft before returning to the catalog', async () => {
    const wrapper = mount(App);
    await flushPromises();

    await wrapper.get('[data-testid="nav-create"]').trigger('click');

    expect(wrapper.text()).toContain('Criar exercício');

    const inputs = wrapper.findAll('input');
    const textareas = wrapper.findAll('textarea');

    await inputs[0].setValue('Laços');
    await textareas[0].setValue('Crie uma solução.');
    await textareas[1].setValue('print(4)');
    await textareas[2].setValue('Entrada:\n2\nSaída:\n4');
    await wrapper.get('form').trigger('submit');
    await flushPromises();

    expect(mockApi.createDraft).toHaveBeenCalledWith({
      subject: 'Laços',
      prompt: 'Crie uma solução.',
      referenceCode: 'print(4)',
      examples: [{ label: 'Exemplo 1', stdin: '2\n', expected_stdout: '4\n' }],
    });
    expect(wrapper.text()).toContain('Revisar rascunho');

    await wrapper.findAll('input')[0].setValue('Soma editada');
    await wrapper.findAll('textarea')[2].setValue('flowchart LR');
    await wrapper.get('button.secondary').trigger('click');
    await flushPromises();

    expect(mockApi.updateDraft).toHaveBeenCalledWith('draft-1', expect.objectContaining({
      title: 'Soma editada',
      subject: 'Laços',
      prompt: 'Leia um número.',
      referenceCode: 'print(4)',
      mermaid: 'flowchart LR',
      blocks: [{ id: 'b1', label: 'Entrada', description: 'Ler n' }],
      examples: [{ label: 'Exemplo 1', stdin: '2\n', expected_stdout: '4\n' }],
    }));

    await wrapper.get('button.primary').trigger('click');
    await flushPromises();

    expect(mockApi.approveExercise).toHaveBeenCalledWith('draft-1');
    expect(wrapper.text()).toContain('Assuntos');
  });
});

describe('CatalogView', () => {
  it('ignores stale exercise responses when subjects are switched quickly', async () => {
    const slowExercises = createDeferred();
    const fastExercises = createDeferred();
    const api = {
      listSubjects: vi.fn(async () => [
        { id: 'slow', name: 'Laços', exercise_count: 1 },
        { id: 'fast', name: 'Condicionais', exercise_count: 1 },
      ]),
      listExercises: vi
        .fn()
        .mockReturnValueOnce(slowExercises.promise)
        .mockReturnValueOnce(fastExercises.promise),
    };
    const wrapper = mount(CatalogView, { props: { api } });
    await flushPromises();

    const subjectButtons = wrapper.findAll('button.catalog-card');
    await subjectButtons[0].trigger('click');
    await subjectButtons[1].trigger('click');

    fastExercises.resolve([{ id: 'fast-ex', title: 'If simples' }]);
    await flushPromises();

    expect(wrapper.text()).toContain('If simples');

    slowExercises.resolve([{ id: 'slow-ex', title: 'For atrasado' }]);
    await flushPromises();

    expect(wrapper.text()).toContain('If simples');
    expect(wrapper.text()).not.toContain('For atrasado');
  });
});

class FakeWorker {
  constructor() {
    this.listeners = {};
  }

  postMessage(message) {
    queueMicrotask(() => {
      this.listeners.message({
        data: {
          requestId: message.requestId,
          ok: true,
          result: { stdout: '10\n', stderr: '', timedOut: false },
        },
      });
    });
  }

  addEventListener(name, callback) {
    this.listeners[name] = callback;
  }

  terminate() {}
}

describe('pyodide worker client', () => {
  it('resolves worker responses by request id', async () => {
    const client = createWorkerClient(new FakeWorker());

    const result = await client.runCode('print(10)', '');

    expect(result.stdout).toBe('10\n');
  });
});
