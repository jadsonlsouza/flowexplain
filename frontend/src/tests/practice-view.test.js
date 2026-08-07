import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import App from '../App.vue';
import { createWorkerClient } from '../lib/pyodideWorkerClient.js';
import CatalogView from '../views/CatalogView.vue';
import PracticeView from '../views/PracticeView.vue';
import MermaidChart from '../components/MermaidChart.vue';
import StudentFlowPanel from '../components/StudentFlowPanel.vue';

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
    const wrapper = mount(App, {
      global: {
        stubs: {
          PracticeView: {
            props: ['exerciseId'],
            template: '<section>Prática aberta: {{ exerciseId }}</section>',
          },
        },
      },
    });
    await flushPromises();

    expect(wrapper.text()).toContain('Assuntos');
    expect(wrapper.text()).toContain('Laços');

    await wrapper.get('button.catalog-card').trigger('click');
    await flushPromises();

    expect(mockApi.listExercises).toHaveBeenCalledWith('loops');
    expect(wrapper.text()).toContain('Soma pares');

    await wrapper.get('button.exercise-card').trigger('click');

    expect(wrapper.text()).toContain('Prática aberta: ex-1');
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
    this.lastMessage = null;
  }

  postMessage(message) {
    this.lastMessage = message;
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

  it('requests a flow tree only through the explicit flow action', async () => {
    const worker = new FakeWorker();
    const client = createWorkerClient(worker);

    await client.generateFlowTree('print(10)');

    expect(worker.lastMessage).toMatchObject({
      type: 'flow',
      payload: { code: 'print(10)' },
    });
  });
});

describe('PracticeView', () => {
  const exercise = {
    id: 'e1',
    title: 'Dobro',
    prompt: 'Leia e dobre.',
    mermaid: 'flowchart TD\nB[/"Ler número"/]',
    blocks: [
      {
        id: 'read',
        mermaidNodeId: 'B',
        label: 'Ler número',
        kind: 'input',
        rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
        hint: 'Leia o número.',
      },
    ],
    examples: [{ label: 'Cinco', stdin: '5\n', expected_stdout: '10\n' }],
  };

  it('shows progress and asks for hints with pending blocks', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(async () => ({ hint: 'Comece lendo a entrada.' })),
      requestFinalReview: vi.fn(async () => ({ feedback: 'Boa solução.' })),
    };
    const workerClient = {
      analyzeCode: vi.fn(async () => ({ syntaxOk: true, calls: [], astNodes: [], operators: [] })),
      runCode: vi.fn(async () => ({ stdout: '', stderr: '', timedOut: false })),
      terminate: vi.fn(),
    };

    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    expect(wrapper.text()).toContain('0 de 1 blocos');
    await wrapper.get('[data-testid="hint-button"]').trigger('click');
    await flushPromises();

    expect(api.requestHint).toHaveBeenCalledWith('e1', {
      studentCode: '',
      pendingBlockIds: ['read'],
    });
    expect(wrapper.text()).toContain('Comece lendo a entrada.');
  });

  it('integrates the student flow panel while preserving the reference flow', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
      generateStudentFlow: vi.fn(),
    };
    const workerClient = {
      analyzeCode: vi.fn(async () => ({ syntaxOk: true, calls: [], astNodes: [], operators: [] })),
      generateFlowTree: vi.fn(),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue('print(10)');
    await flushPromises();

    expect(wrapper.find('[data-testid="reference-flow"]').exists()).toBe(true);
    expect(wrapper.findComponent(MermaidChart).props('code')).toBe(exercise.mermaid);
    expect(wrapper.findComponent(StudentFlowPanel).props('studentCode')).toBe('print(10)');
  });

  it('shows analyzer errors without clearing the pending blocks', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      analyzeCode: vi.fn(async () => {
        throw new Error('Falha no analisador Python.');
      }),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };

    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue('print(10)');
    await flushPromises();

    expect(wrapper.text()).toContain('Falha no analisador Python.');
    expect(wrapper.text()).toContain('0 de 1 blocos');
  });

  it('keeps the last valid progress while the student is typing incomplete Python', async () => {
    const twoInputExercise = {
      ...exercise,
      mermaid: 'flowchart TD\nB[/"Ler nota"/]\nC[/"Ler comentário"/]',
      blocks: [
        {
          id: 'read_note',
          mermaidNodeId: 'B',
          label: 'Ler nota',
          kind: 'input',
          rubric: {
            allOf: [{ type: 'call', name: 'input' }],
            anyOf: [],
          },
          hint: 'Leia a nota.',
        },
        {
          id: 'read_comment',
          mermaidNodeId: 'C',
          label: 'Ler comentário',
          kind: 'input',
          rubric: {
            allOf: [{ type: 'call', name: 'input' }],
            anyOf: [],
          },
          hint: 'Leia o comentário.',
        },
      ],
    };
    const api = {
      getExercise: vi.fn(async () => twoInputExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      analyzeCode: vi.fn()
        .mockResolvedValueOnce({
          syntaxOk: true,
          facts: [
            { id: 'fact-input-note', type: 'call', callName: 'input', target: 'nota', ancestors: [] },
            {
              id: 'fact-input-comment',
              type: 'call',
              callName: 'input',
              target: 'comentario',
              ancestors: [],
            },
          ],
        })
        .mockResolvedValueOnce({
          syntaxOk: false,
          error: 'expected an indented block na linha 3',
        }),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };

    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue('nota = input()\ncomentario = input()');
    await flushPromises();
    expect(wrapper.text()).toContain('2 de 2 blocos');

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(
      "nota = input()\ncomentario = input()\nif nota == 5:",
    );
    await flushPromises();

    expect(wrapper.text()).toContain('expected an indented block na linha 3');
    expect(wrapper.text()).toContain('2 de 2 blocos');
  });
});
