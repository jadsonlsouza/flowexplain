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

const astNode = (type, fields = {}, lineno = 1, endLineno = lineno) => ({
  type,
  lineno,
  endLineno,
  fields,
});

const astName = (id, lineno) => astNode('Name', { id }, lineno);
const astConstant = (value, lineno) => astNode('Constant', { value }, lineno);
const astCall = (name, args, lineno) => astNode('Call', {
  func: astName(name, lineno),
  args,
  keywords: [],
}, lineno);
const astBinary = (left, operator, right, lineno) => astNode('BinOp', {
  left,
  op: astNode(operator, {}, lineno),
  right,
}, lineno);
const astAssignment = (target, value, lineno) => astNode('Assign', {
  targets: [astName(target, lineno)],
  value,
}, lineno);
const astAugAssignment = (target, operator, value, lineno) => astNode('AugAssign', {
  target: astName(target, lineno),
  op: astNode(operator, {}, lineno),
  value,
}, lineno);
const astInputAssignment = (target, lineno) => astNode('Assign', {
  targets: [astName(target, lineno)],
  value: astCall('int', [astCall('input', [], lineno)], lineno),
}, lineno);
const astComparison = (target, operator, constant, lineno) => astNode('Compare', {
  left: astName(target, lineno),
  ops: [astNode(operator, {}, lineno)],
  comparators: [astConstant(constant, lineno)],
}, lineno);
const astPrint = (text, lineno) => astNode('Expr', {
  value: astCall('print', [astConstant(text, lineno)], lineno),
}, lineno);
const astControl = (type, test, body, lineno) => astNode(type, {
  test,
  body,
  orelse: [],
}, lineno, lineno + body.length);
const astModule = (body = []) => astNode('Module', { body }, 1, body.length || 1);

function completedNodeIds(wrapper) {
  return wrapper.findComponent(MermaidChart).props('completedNodeIds');
}

function partialNodeIds(wrapper) {
  return wrapper.findComponent(MermaidChart).props('partialNodeIds');
}

async function flushLiveAnalysis() {
  await new Promise((resolve) => setTimeout(resolve, 220));
  await flushPromises();
}

describe('App teacher workflow', () => {
  beforeEach(() => {
    mockApi = {
      listSubjects: vi.fn(async () => [
        { id: 'loops', name: 'Laços', exercise_count: 1 },
      ]),
      listCatalogExercises: vi.fn(async () => ({
        exercises: [{ id: 'ex-1', title: 'Soma pares', subjectName: 'Laços', status: 'approved' }],
        page: 1,
        perPage: 20,
        total: 1,
        totalPages: 1,
      })),
      deleteExercises: vi.fn(async () => ({ deletedExerciseIds: ['ex-1'] })),
      getExercise: vi.fn(async () => ({
        id: 'ex-1',
        status: 'approved',
        title: 'Soma pares',
        subject: { name: 'Laços' },
        prompt: 'Leia números e some os pares.',
        referenceCode: 'print(4)',
        mermaid: 'flowchart TD',
        blocks: [{ id: 'b1', label: 'Entrada', description: 'Ler n' }],
        examples: [],
        generationPayload: {
          title: 'Soma pares',
          subject: 'Laços',
          prompt: 'Leia números e some os pares.',
          referenceCode: 'print(4)',
          mermaid: 'flowchart TD',
          blocks: [{ id: 'b1', label: 'Entrada', description: 'Ler n' }],
          examples: [],
        },
      })),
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

    expect(wrapper.text()).toContain('Questões cadastradas');
    expect(wrapper.text()).toContain('Soma pares');

    await wrapper.get('[data-testid="open-exercise-ex-1"]').trigger('click');

    expect(wrapper.text()).toContain('Prática aberta: ex-1');
  });

  it('opens a catalog exercise in the full editor', async () => {
    const wrapper = mount(App);
    await flushPromises();

    await wrapper.get('[data-testid="edit-exercise-ex-1"]').trigger('click');
    await flushPromises();

    expect(mockApi.getExercise).toHaveBeenCalledWith('ex-1');
    expect(wrapper.text()).toContain('Editar questão');
    expect(wrapper.find('input').element.value).toBe('Soma pares');
    expect(wrapper.findAll('textarea')[0].element.value).toBe('Leia números e some os pares.');
  });

  it('opens the evaluator-only experience from the public hash link', async () => {
    const previousHash = window.location.hash;
    window.location.hash = '#/avaliar';
    const wrapper = mount(App, {
      global: {
        stubs: {
          EvaluatorAccessView: {
            template: '<section data-testid="public-evaluator-access">Acesso do avaliador</section>',
          },
        },
      },
    });
    await flushPromises();

    expect(wrapper.get('[data-testid="public-evaluator-access"]').text()).toContain('Acesso do avaliador');
    expect(wrapper.find('.topnav').exists()).toBe(false);
    expect(wrapper.text()).not.toContain('Criar exercício');
    expect(wrapper.text()).not.toContain('Importar questões');

    wrapper.unmount();
    window.location.hash = previousHash;
  });

  it('shows the answer mode select in the navigation only while practicing', async () => {
    const wrapper = mount(App, {
      global: {
        stubs: {
          PracticeView: {
            props: ['exerciseId', 'answerMode'],
            emits: ['answer-modes'],
            template: `
              <section>
                <button data-testid="emit-answer-modes" @click="$emit('answer-modes', [
                  { value: 'code', label: 'Código Python' },
                  { value: 'natural', label: 'Linguagem natural' },
                ])">Carregar modos</button>
                <span data-testid="practice-mode">{{ answerMode }}</span>
              </section>
            `,
          },
        },
      },
    });
    await flushPromises();

    expect(wrapper.find('[data-testid="app-answer-mode-select"]').exists()).toBe(false);

    await wrapper.get('[data-testid="open-exercise-ex-1"]').trigger('click');
    await wrapper.get('[data-testid="emit-answer-modes"]').trigger('click');

    expect(wrapper.find('[data-testid="app-answer-mode-select"]').exists()).toBe(true);
    expect(wrapper.get('[data-testid="app-answer-mode-select"]').element.nextElementSibling?.textContent)
      .toContain('Criar exercício');

    await wrapper.get('[data-testid="app-answer-mode-select"]').setValue('natural');

    expect(wrapper.get('[data-testid="practice-mode"]').text()).toBe('natural');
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
    await wrapper.findAll('button').find((button) => button.text() === 'Salvar alterações').trigger('click');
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
    expect(wrapper.text()).toContain('Questões cadastradas');
  });
});

describe('CatalogView', () => {
  it('keeps the latest catalog response when filters change quickly', async () => {
    const slowCatalog = createDeferred();
    const fastCatalog = createDeferred();
    const api = {
      listSubjects: vi.fn(async () => [
        { id: 'slow', name: 'Laços', exercise_count: 1 },
        { id: 'fast', name: 'Condicionais', exercise_count: 1 },
      ]),
      listCatalogExercises: vi
        .fn()
        .mockReturnValueOnce(slowCatalog.promise)
        .mockReturnValueOnce(fastCatalog.promise),
      deleteExercises: vi.fn(),
    };
    const wrapper = mount(CatalogView, { props: { api } });
    await wrapper.get('[data-testid="catalog-subject-filter"]').setValue('fast');

    fastCatalog.resolve({
      exercises: [{ id: 'fast-ex', title: 'If simples', subjectName: 'Condicionais', status: 'approved' }],
      page: 1, perPage: 20, total: 1, totalPages: 1,
    });
    await flushPromises();

    expect(wrapper.text()).toContain('If simples');

    slowCatalog.resolve({
      exercises: [{ id: 'slow-ex', title: 'For atrasado', subjectName: 'Laços', status: 'approved' }],
      page: 1, perPage: 20, total: 1, totalPages: 1,
    });
    await flushPromises();

    expect(wrapper.text()).toContain('If simples');
    expect(wrapper.text()).not.toContain('For atrasado');
  });

  it('confirms and deletes every selected exercise', async () => {
    const confirmSpy = vi.spyOn(window, 'confirm').mockReturnValue(true);
    const api = {
      listSubjects: vi.fn(async () => []),
      listCatalogExercises: vi.fn()
        .mockResolvedValueOnce({
          exercises: [
            { id: 'one', title: 'Uma', subjectName: 'Entrada', status: 'approved' },
            { id: 'two', title: 'Duas', subjectName: 'Laços', status: 'draft' },
          ],
          page: 1, perPage: 20, total: 2, totalPages: 1,
        })
        .mockResolvedValueOnce({
          exercises: [], page: 1, perPage: 20, total: 0, totalPages: 1,
        }),
      deleteExercises: vi.fn(async () => ({ deletedExerciseIds: ['one', 'two'] })),
    };
    const wrapper = mount(CatalogView, { props: { api } });
    await flushPromises();

    await wrapper.get('[data-testid="select-all-exercises"]').setValue(true);
    await wrapper.get('[data-testid="delete-selected-exercises"]').trigger('click');
    await flushPromises();

    expect(confirmSpy).toHaveBeenCalledOnce();
    expect(api.deleteExercises).toHaveBeenCalledWith(['one', 'two']);
    expect(wrapper.text()).toContain('Nenhuma questão encontrada.');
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

  const preciseSalesExercise = {
    id: 'sales-1',
    title: 'Vendas',
    prompt: 'Leia vendas ate receber zero.',
    mermaid: 'flowchart TD\nB[Entrada]\nC[Loop]\nD[Acumular]\nE[Saida]',
    blocks: [
      {
        id: 'read-sale',
        mermaidNodeId: 'B',
        rubric: {
          allOf: [{ type: 'call', name: 'input', targetBind: 'sale' }],
          anyOf: [],
        },
      },
      {
        id: 'loop-sales',
        mermaidNodeId: 'C',
        rubric: {
          allOf: [
            { type: 'ast_node', node: 'While', bindNode: 'salesLoop' },
            {
              type: 'comparison',
              name: '!=',
              constant: 0,
              variableRef: 'sale',
              ownerRef: 'salesLoop',
            },
          ],
          anyOf: [],
        },
      },
      {
        id: 'initialize-total',
        mermaidNodeId: 'D',
        rubric: {
          allOf: [{ type: 'assignment', targetBind: 'total', constant: 0 }],
          anyOf: [],
        },
      },
      {
        id: 'show-total',
        mermaidNodeId: 'E',
        rubric: {
          allOf: [{ type: 'output_text', value: 'Total:' }],
          anyOf: [],
        },
      },
    ],
    examples: [],
  };

  const legacySalesExercise = {
    id: 'sales-acceptance',
    title: 'Arrecadacao de vendas',
    prompt: 'Leia valores ate receber zero e mostre o total arrecadado.',
    referenceCode: 'x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x\n    x = int(input())\nprint("Total arrecadado:", total)',
    mermaid: 'flowchart TD\nB[Entrada]\nC[Loop]\nD[Acumular]\nE[Saida]',
    blocks: ['read', 'loop', 'accumulate', 'output'].map((id, index) => ({
      id,
      mermaidNodeId: ['B', 'C', 'D', 'E'][index],
      label: ['Ler valor', 'Repetir enquanto houver valor', 'Somar valor', 'Mostrar total'][index],
      kind: ['input', 'decision', 'process', 'output'][index],
      rubric: { acceptedEvidence: [{ type: 'call', name: 'input' }] },
      hint: 'Siga o fluxo de vendas.',
    })),
    examples: [],
  };

  const upgradedSalesExercise = {
    ...legacySalesExercise,
    blocks: [
      {
        ...legacySalesExercise.blocks[0],
        rubric: {
          allOf: [{
            type: 'call',
            name: 'input',
            targetBind: 'sale',
            bindOccurrence: 'firstRead',
          }],
          anyOf: [],
        },
      },
      {
        ...legacySalesExercise.blocks[1],
        rubric: {
          allOf: [
            {
              type: 'ast_node',
              node: 'While',
              bindNode: 'salesLoop',
              afterRef: 'firstRead',
            },
            {
              type: 'comparison',
              name: '!=',
              constant: 0,
              variableRef: 'sale',
              ownerRef: 'salesLoop',
            },
          ],
          anyOf: [],
        },
      },
      {
        ...legacySalesExercise.blocks[2],
        rubric: {
          allOf: [
            {
              type: 'assignment',
              targetBind: 'total',
              constant: 0,
              beforeRef: 'salesLoop',
              outsideRef: 'salesLoop',
            },
            {
              type: 'call',
              name: 'input',
              targetRef: 'sale',
              parentRef: 'salesLoop',
              afterRef: 'sumStep',
            },
          ],
          anyOf: [
            {
              allOf: [{
                type: 'accumulation',
                targetRef: 'total',
                sourceRef: 'sale',
                operator: '+=',
                form: 'augmented',
                bindOccurrence: 'sumStep',
                parentRef: 'salesLoop',
              }],
            },
            {
              allOf: [{
                type: 'accumulation',
                targetRef: 'total',
                sourceRef: 'sale',
                operator: '+',
                form: 'self_add',
                bindOccurrence: 'sumStep',
                parentRef: 'salesLoop',
              }],
            },
          ],
        },
      },
      {
        ...legacySalesExercise.blocks[3],
        rubric: {
          allOf: [{
            type: 'output_text',
            value: 'Total arrecadado:',
            afterRef: 'salesLoop',
            outsideRef: 'salesLoop',
          }],
          anyOf: [],
        },
      },
    ],
  };

  // These fixtures mirror the JSON shape emitted by pyodideWorker.parseFlowTree.
  const salesTrees = new Map([
    [
      'valor = int(input())\nif nota != 0:\n    print("ok")',
      astModule([
        astInputAssignment('valor', 1),
        astControl('If', astComparison('nota', 'NotEq', 0, 2), [astPrint('ok', 3)], 2),
      ]),
    ],
    [
      'valor = int(input())\nwhile valor == 0:\n    pass',
      astModule([
        astInputAssignment('valor', 1),
        astControl('While', astComparison('valor', 'Eq', 0, 2), [astNode('Pass', {}, 3)], 2),
      ]),
    ],
    [
      'valor = int(input())\nwhile valor != 1:\n    pass',
      astModule([
        astInputAssignment('valor', 1),
        astControl('While', astComparison('valor', 'NotEq', 1, 2), [astNode('Pass', {}, 3)], 2),
      ]),
    ],
    [
      'valor = int(input())\nwhile outro != 0:\n    pass',
      astModule([
        astInputAssignment('valor', 1),
        astControl('While', astComparison('outro', 'NotEq', 0, 2), [astNode('Pass', {}, 3)], 2),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x\n    x = int(input())\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astNode('Assign', {
          targets: [astName('total', 2)],
          value: astConstant(0, 2),
        }, 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astNode('AugAssign', {
            target: astName('total', 4),
            op: astNode('Add', {}, 4),
            value: astName('x', 4),
          }, 4),
          astInputAssignment('x', 5),
        ], 3),
        astNode('Expr', {
          value: astCall('print', [astConstant('Total arrecadado:', 6), astName('total', 6)], 6),
        }, 6),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total = total + x\n    x = int(input())\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astAssignment('total', astBinary(astName('total', 4), 'Add', astName('x', 4), 4), 4),
          astInputAssignment('x', 5),
        ], 3),
        astPrint('Total arrecadado:', 6),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total -= x\n    x = int(input())\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astAugAssignment('total', 'Sub', astName('x', 4), 4),
          astInputAssignment('x', 5),
        ], 3),
        astPrint('Total arrecadado:', 6),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total *= x\n    x = int(input())\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astAugAssignment('total', 'Mult', astName('x', 4), 4),
          astInputAssignment('x', 5),
        ], 3),
        astPrint('Total arrecadado:', 6),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total = total - x\n    x = int(input())\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astAssignment('total', astBinary(astName('total', 4), 'Sub', astName('x', 4), 4), 4),
          astInputAssignment('x', 5),
        ], 3),
        astPrint('Total arrecadado:', 6),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x + bonus\n    x = int(input())\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astAugAssignment(
            'total',
            'Add',
            astBinary(astName('x', 4), 'Add', astName('bonus', 4), 4),
            4,
          ),
          astInputAssignment('x', 5),
        ], 3),
        astPrint('Total arrecadado:', 6),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    x = int(input())\n    total += x\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astInputAssignment('x', 4),
          astAugAssignment('total', 'Add', astName('x', 5), 5),
        ], 3),
        astPrint('Total arrecadado:', 6),
      ]),
    ],
    [
      'x = int(input())\nwhile x != 0:\n    total = 0\n    total += x\n    x = int(input())\nprint("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astControl('While', astComparison('x', 'NotEq', 0, 2), [
          astAssignment('total', astConstant(0, 3), 3),
          astAugAssignment('total', 'Add', astName('x', 4), 4),
          astInputAssignment('x', 5),
        ], 2),
        astPrint('Total arrecadado:', 6),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x\n    x = int(input())\n    print("Total arrecadado:", total)',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astControl('While', astComparison('x', 'NotEq', 0, 3), [
          astAugAssignment('total', 'Add', astName('x', 4), 4),
          astInputAssignment('x', 5),
          astPrint('Total arrecadado:', 6),
        ], 3),
      ]),
    ],
    [
      'x = int(input())\ntotal = 0\nprint("Total arrecadado:", total)\nwhile x != 0:\n    total += x\n    x = int(input())',
      astModule([
        astInputAssignment('x', 1),
        astAssignment('total', astConstant(0, 2), 2),
        astPrint('Total arrecadado:', 3),
        astControl('While', astComparison('x', 'NotEq', 0, 4), [
          astAugAssignment('total', 'Add', astName('x', 5), 5),
          astInputAssignment('x', 6),
        ], 4),
      ]),
    ],
  ]);

  it('upgrades legacy rubrics once and reevaluates the current code', async () => {
    const upgradedExercise = {
      ...exercise,
      blocks: [
        {
          ...exercise.blocks[0],
          rubric: {
            allOf: [{ type: 'call', name: 'input', targetBind: 'number' }],
            anyOf: [],
          },
        },
      ],
    };
    const api = {
      getExercise: vi.fn(async () => exercise),
      createRubricCandidate: vi.fn(async () => ({ token: 'candidate-1', blocks: upgradedExercise.blocks })),
      reviseRubricCandidate: vi.fn(),
      commitRubricCandidate: vi.fn(async () => upgradedExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({
        syntaxOk: true,
        tree: astModule([astInputAssignment('number', 1)]),
      })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    const editor = wrapper.get('textarea[aria-label="Código Python do aluno"]');
    await editor.setValue('number = int(input())');
    await flushLiveAnalysis();

    expect(api.createRubricCandidate).not.toHaveBeenCalled();
    expect(wrapper.get('[data-testid="upgrade-rubrics-button"]').text()).toBe('Atualizar critérios');

    await wrapper.get('[data-testid="upgrade-rubrics-button"]').trigger('click');

    expect(api.createRubricCandidate).toHaveBeenCalledWith('e1');
    expect(wrapper.get('[data-testid="upgrade-rubrics-button"]').text()).toBe('Atualizando...');
    expect(wrapper.get('[data-testid="upgrade-rubrics-button"]').attributes('disabled')).toBeDefined();

    await flushPromises();

    expect(wrapper.find('[data-testid="upgrade-rubrics-button"]').exists()).toBe(false);
    expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(3);
    expect(workerClient.generateFlowTree).toHaveBeenLastCalledWith('number = int(input())');
    expect(wrapper.text()).toContain('1 de 1 blocos');
  });

  it('preserves legacy data and shows an actionable rubric-upgrade failure', async () => {
    const api = {
      getExercise: vi.fn(async () => legacySalesExercise),
      createRubricCandidate: vi.fn(async () => {
        throw new Error('Servico de criterios indisponivel.');
      }),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'sales-acceptance', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('[data-testid="upgrade-rubrics-button"]').trigger('click');
    await flushPromises();

    expect(wrapper.get('[data-testid="upgrade-rubrics-error"]').text()).toContain(
      'Servico de criterios indisponivel.',
    );
    expect(wrapper.get('[data-testid="upgrade-rubrics-error"]').text()).toContain('Tente novamente');
    expect(wrapper.get('[data-testid="upgrade-rubrics-button"]').text()).toBe('Atualizar critérios');
    expect(wrapper.findComponent(MermaidChart).props('code')).toBe(legacySalesExercise.mermaid);
    expect(workerClient.generateFlowTree).toHaveBeenCalledWith(legacySalesExercise.referenceCode);
  });

  it('does not request an automatic rubric revision when the first candidate is invalid', async () => {
    const invalidCandidate = {
      token: 'candidate-invalid',
      blocks: [{
        ...exercise.blocks[0],
        rubric: { allOf: [{ type: 'call', name: 'print' }], anyOf: [] },
      }],
    };
    const api = {
      getExercise: vi.fn(async () => exercise),
      createRubricCandidate: vi.fn(async () => invalidCandidate),
      reviseRubricCandidate: vi.fn(),
      commitRubricCandidate: vi.fn(),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({
        syntaxOk: true,
        tree: astModule([astInputAssignment('number', 1)]),
      })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('[data-testid="upgrade-rubrics-button"]').trigger('click');
    await flushPromises();

    expect(api.createRubricCandidate).toHaveBeenCalledTimes(1);
    expect(api.reviseRubricCandidate).not.toHaveBeenCalled();
    expect(api.commitRubricCandidate).not.toHaveBeenCalled();
    expect(wrapper.get('[data-testid="upgrade-rubrics-error"]').text()).toContain(
      'Os critérios não passaram no gabarito',
    );
  });

  it('validates the complete sales flow exactly', async () => {
    const api = {
      getExercise: vi.fn(async () => legacySalesExercise),
      createRubricCandidate: vi.fn(async () => ({ token: 'candidate-1', blocks: upgradedSalesExercise.blocks })),
      reviseRubricCandidate: vi.fn(),
      commitRubricCandidate: vi.fn(async () => upgradedSalesExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async (code) => {
        if (code === 'while x != 0:') {
          return { syntaxOk: false, error: 'expected an indented block na linha 1' };
        }
        return { syntaxOk: true, tree: salesTrees.get(code) || astModule() };
      }),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'sales-acceptance', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    expect(wrapper.find('[data-testid="reference-flow"]').exists()).toBe(true);
    expect(wrapper.findComponent(MermaidChart).props('code')).toBe(legacySalesExercise.mermaid);
    await wrapper.get('[data-testid="upgrade-rubrics-button"]').trigger('click');
    await flushPromises();
    expect(api.createRubricCandidate).toHaveBeenCalledWith('sales-acceptance');

    const editor = wrapper.get('textarea[aria-label="Código Python do aluno"]');
    const cases = [
      ['valor = int(input())\nif nota != 0:\n    print("ok")', ['read']],
      ['valor = int(input())\nwhile valor == 0:\n    pass', ['read']],
      ['valor = int(input())\nwhile valor != 1:\n    pass', ['read']],
      ['valor = int(input())\nwhile outro != 0:\n    pass', ['read']],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x\n    x = int(input())\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'accumulate', 'output'],
      ],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    total = total + x\n    x = int(input())\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'accumulate', 'output'],
      ],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    total -= x\n    x = int(input())\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'output'],
      ],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    total *= x\n    x = int(input())\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'output'],
      ],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    total = total - x\n    x = int(input())\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'output'],
      ],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x + bonus\n    x = int(input())\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'output'],
      ],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    x = int(input())\n    total += x\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'output'],
      ],
      [
        'x = int(input())\nwhile x != 0:\n    total = 0\n    total += x\n    x = int(input())\nprint("Total arrecadado:", total)',
        ['read', 'loop', 'output'],
      ],
      [
        'x = int(input())\ntotal = 0\nwhile x != 0:\n    total += x\n    x = int(input())\n    print("Total arrecadado:", total)',
        ['read', 'loop', 'accumulate'],
      ],
      [
        'x = int(input())\ntotal = 0\nprint("Total arrecadado:", total)\nwhile x != 0:\n    total += x\n    x = int(input())',
        ['read', 'loop', 'accumulate'],
      ],
    ];

    for (const [code, completedBlockIds] of cases) {
      await editor.setValue(code);
      await flushLiveAnalysis();
      expect(wrapper.text()).toContain(`${completedBlockIds.length} de 4 blocos`);
      expect(completedNodeIds(wrapper)).toEqual(
        completedBlockIds.map((blockId) => ({ read: 'B', loop: 'C', accumulate: 'D', output: 'E' })[blockId]),
      );
    }

    await editor.setValue(
      'x = int(input())\ntotal = 0\nwhile x != 0:\n    total = total + x\n    x = int(input())\nprint("Total arrecadado:", total)',
    );
    await flushLiveAnalysis();
    expect(completedNodeIds(wrapper)).toEqual(['B', 'C', 'D', 'E']);

    await editor.setValue('while x != 0:');
    await flushLiveAnalysis();
    expect(wrapper.text()).toContain('expected an indented block na linha 1');
    expect(completedNodeIds(wrapper)).toEqual(['B', 'C', 'D', 'E']);
  });

  it('shows progress and asks for hints with pending blocks', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(async () => ({ hint: 'Comece lendo a entrada.' })),
      requestFinalReview: vi.fn(async () => ({ feedback: 'Boa solução.' })),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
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

  it('preserves answer drafts while the parent switches workspaces', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    expect(wrapper.find('[data-testid="answer-mode-select"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="answer-mode-code"]').exists()).toBe(false);
    expect(wrapper.find('[data-testid="answer-mode-natural"]').exists()).toBe(false);

    const codeEditor = wrapper.get('textarea[aria-label="Código Python do aluno"]');
    await codeEditor.setValue('print(1)');
    await wrapper.setProps({ answerMode: 'natural' });
    await wrapper.get('[data-testid="natural-language-answer"]').setValue('Primeiro leio o valor.');
    await wrapper.setProps({ answerMode: 'code' });

    expect(wrapper.get('textarea[aria-label="Código Python do aluno"]').element.value).toBe('print(1)');

    await wrapper.setProps({ answerMode: 'natural' });

    expect(wrapper.get('[data-testid="natural-language-answer"]').element.value).toBe('Primeiro leio o valor.');
  });

  it('hides the selector when an exercise permits only one answer mode', async () => {
    const api = {
      getExercise: vi.fn(async () => ({ ...exercise, answerModes: ['natural'] })),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', answerMode: 'natural', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    expect(wrapper.find('[data-testid="natural-language-answer"]').exists()).toBe(true);
  });

  it('falls back to the Python workspace for an unknown answer mode', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', answerMode: 'python', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    expect(wrapper.find('textarea[aria-label="Código Python do aluno"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="natural-language-answer"]').exists()).toBe(false);
    expect(wrapper.find('.work-column > template').exists()).toBe(false);
  });

  it('shows the learner flow below the response in the full-width natural-language layout', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      evaluateNaturalLanguage: vi.fn(async () => ({
        score: 70,
        isCorrect: false,
        feedback: 'Você descreveu a leitura.',
        studentMermaid: 'flowchart TD\nA(["Início"])\nB["Ler valor"]\nA --> B',
      })),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', answerMode: 'natural', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('[data-testid="natural-language-answer"]').setValue('Leio o valor e depois decido.');
    await wrapper.get('[data-testid="evaluate-natural-language"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('.practice-natural-layout').exists()).toBe(true);
    expect(wrapper.find('[data-testid="natural-language-result"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="natural-language-feedback"]').exists()).toBe(true);
    expect(wrapper.find('[data-testid="natural-language-flow"]').exists()).toBe(true);
    expect(wrapper.get('[data-testid="natural-language-feedback"]').text()).toContain('70%');
    expect(wrapper.find('[data-testid="reference-flow"]').exists()).toBe(false);
  });

  it('integrates the student flow panel while preserving the reference flow', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
      generateStudentFlow: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule([astPrint('10', 1)]) })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue('print(10)');
    await flushLiveAnalysis();

    expect(wrapper.find('[data-testid="reference-flow"]').exists()).toBe(true);
    expect(wrapper.findComponent(MermaidChart).props('code')).toBe(exercise.mermaid);
    expect(wrapper.findComponent(StudentFlowPanel).props('studentCode')).toBe('print(10)');
  });

  it('guides the student through generated block explanations and highlights each node', async () => {
    const guidedExercise = {
      ...exercise,
      mermaid: 'flowchart TD\nB[/"Ler número"/]\nC["Calcular dobro"]\nD(["Fim"])\nB --> C\nC --> D',
      blocks: [
        {
          ...exercise.blocks[0],
          explanation: {
            summary: 'Obtém o dado necessário para começar a resolução.',
            pythonSnippet: 'numero = int(input())',
            sourceLines: [1],
            steps: ['Recebe o valor que será transformado pelo algoritmo.'],
          },
        },
        {
          id: 'double',
          mermaidNodeId: 'C',
          label: 'Calcular dobro',
          kind: 'process',
          rubric: { allOf: [{ type: 'operator', name: '*' }], anyOf: [] },
          hint: 'Transforme o valor.',
          explanation: {
            summary: 'Transforma a entrada para atender ao objetivo do enunciado.',
            pythonSnippet: 'resultado = numero * 2',
            sourceLines: [2],
            steps: ['Aplica a operação pedida ao valor que foi lido.'],
          },
        },
      ],
      terminalExplanation: {
        summary: 'Conclui a solução depois de produzir o resultado.',
        finalAnswer: 'print(resultado)',
        sourceLines: [3],
        steps: ['Encerra o algoritmo após comunicar a resposta.'],
      },
    };
    const api = {
      getExercise: vi.fn(async () => guidedExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    expect(wrapper.get('[data-testid="canonical-explanation"]').text()).toContain(
      'Obtém o dado necessário',
    );
    expect(wrapper.get('[data-testid="canonical-python-snippet"]').text()).toContain(
      'numero = int(input())',
    );
    expect(wrapper.findComponent(MermaidChart).props('activeNodeId')).toBe('B');

    await wrapper.get('[data-testid="canonical-next"]').trigger('click');

    expect(wrapper.get('[data-testid="canonical-explanation"]').text()).toContain(
      'Transforma a entrada',
    );
    expect(wrapper.findComponent(MermaidChart).props('activeNodeId')).toBe('C');
    expect(wrapper.get('[data-testid="canonical-previous"]').attributes('disabled')).toBeUndefined();

    await wrapper.get('[data-testid="canonical-next"]').trigger('click');

    expect(wrapper.get('[data-testid="canonical-explanation"]').text()).toContain('Fim');
    expect(wrapper.findComponent(MermaidChart).props('activeNodeId')).toBe('D');
  });

  it('discards a contextual explanation if the student navigates to another block', async () => {
    const deferred = createDeferred();
    const guidedExercise = {
      ...exercise,
      blocks: [
        {
          ...exercise.blocks[0],
          explanation: {
            summary: 'Lê o valor.',
            pythonSnippet: 'numero = input()',
            sourceLines: [1],
            steps: ['Obtém o dado.'],
          },
        },
        {
          id: 'show',
          mermaidNodeId: 'C',
          label: 'Mostrar resultado',
          kind: 'output',
          rubric: { allOf: [{ type: 'call', name: 'print' }], anyOf: [] },
          hint: 'Mostre o valor.',
          explanation: {
            summary: 'Mostra o resultado.',
            pythonSnippet: 'print(numero)',
            sourceLines: [2],
            steps: ['Comunica a resposta.'],
          },
        },
      ],
    };
    const api = {
      getExercise: vi.fn(async () => guidedExercise),
      requestBlockExplanation: vi.fn(() => deferred.promise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    const request = wrapper.get('[data-testid="explain-block-button"]').trigger('click');
    await wrapper.get('[data-testid="canonical-next"]').trigger('click');
    deferred.resolve({ explanation: 'Explicação atrasada do primeiro bloco.' });
    await request;
    await flushPromises();

    expect(wrapper.get('[data-testid="canonical-explanation"]').text()).toContain('Mostrar resultado');
    expect(wrapper.find('[data-testid="block-explanation"]').exists()).toBe(false);
  });

  it('shows analyzer errors without clearing the pending blocks', async () => {
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => {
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
    await flushLiveAnalysis();

    expect(wrapper.text()).toContain('Falha no analisador Python.');
    expect(wrapper.text()).toContain('0 de 1 blocos');
  });

  it('keeps the while block pending for an if with an unrelated variable', async () => {
    const api = {
      getExercise: vi.fn(async () => preciseSalesExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({
        syntaxOk: true,
        tree: astModule([
          astInputAssignment('valor', 1),
          astControl('If', astComparison('nota', 'NotEq', 0, 2), [astPrint('ok', 3)], 2),
        ]),
      })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'sales-1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(
      'valor = int(input())\nif nota != 0:\n    print("ok")',
    );
    await flushLiveAnalysis();

    expect(wrapper.text()).toContain('1 de 4 blocos');
    expect(completedNodeIds(wrapper)).toEqual(['B']);
    expect(partialNodeIds(wrapper)).toEqual(['C']);
  });

  it('requests and renders a short explanation for the selected reference block', async () => {
    const api = {
      getExercise: vi.fn(async () => preciseSalesExercise),
      requestBlockExplanation: vi.fn(async () => ({
        explanation: 'Você já criou uma condição; revise como ela controla o fluxo.',
      })),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({
        syntaxOk: true,
        tree: astModule([
          astInputAssignment('valor', 1),
          astControl('If', astComparison('valor', 'NotEq', 0, 2), [astPrint('valor', 3)], 2),
        ]),
      })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'sales-1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    const code = 'valor = int(input())\nif valor != 0:\n    print(valor)';
    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(code);
    await flushLiveAnalysis();
    await wrapper.findComponent(MermaidChart).vm.$emit('node-click', { nodeId: 'C', label: 'Loop' });

    expect(api.requestBlockExplanation).not.toHaveBeenCalled();
    await wrapper.get('[data-testid="explain-block-button"]').trigger('click');
    await flushPromises();

    expect(api.requestBlockExplanation).toHaveBeenCalledWith('sales-1', 'loop-sales', {
      studentCode: code,
      blockState: 'partial',
    });
    expect(wrapper.get('[data-testid="block-explanation"]').text()).toContain(
      'Você já criou uma condição',
    );
  });

  it('keeps block explanation retryable after an error and hides the action for terminal nodes', async () => {
    const deferred = createDeferred();
    const api = {
      getExercise: vi.fn(async () => exercise),
      requestBlockExplanation: vi.fn(() => deferred.promise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({ syntaxOk: true, tree: astModule() })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'e1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.findComponent(MermaidChart).vm.$emit('node-click', { nodeId: 'A', label: 'Início' });
    expect(wrapper.find('[data-testid="explain-block-button"]').exists()).toBe(false);

    await wrapper.findComponent(MermaidChart).vm.$emit('node-click', { nodeId: 'B', label: 'Ler número' });
    const request = wrapper.get('[data-testid="explain-block-button"]').trigger('click');
    await flushPromises();
    expect(wrapper.get('[data-testid="explain-block-button"]').text()).toContain('Explicando...');

    deferred.reject(new Error('Serviço indisponível'));
    await request;
    await flushPromises();

    expect(wrapper.get('[data-testid="block-explanation-error"]').text()).toContain(
      'Não foi possível explicar este bloco',
    );
    expect(wrapper.get('[data-testid="explain-block-button"]').exists()).toBe(true);
  });

  it('advances the exact while block for a bound while x != 0 condition', async () => {
    const api = {
      getExercise: vi.fn(async () => preciseSalesExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn(async () => ({
        syntaxOk: true,
        tree: astModule([
          astInputAssignment('x', 1),
          astControl('While', astComparison('x', 'NotEq', 0, 2), [astPrint('ok', 3)], 2),
        ]),
      })),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'sales-1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(
      'x = int(input())\nwhile x != 0:\n    print("ok")',
    );
    await flushLiveAnalysis();

    expect(wrapper.text()).toContain('2 de 4 blocos');
    expect(completedNodeIds(wrapper)).toEqual(['B', 'C']);
  });

  it('preserves exact completed nodes after a syntax error', async () => {
    const api = {
      getExercise: vi.fn(async () => preciseSalesExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn()
        .mockResolvedValueOnce({
          syntaxOk: true,
          tree: astModule([
            astInputAssignment('x', 1),
            astControl('While', astComparison('x', 'NotEq', 0, 2), [astPrint('ok', 3)], 2),
          ]),
        })
        .mockResolvedValueOnce({
          syntaxOk: false,
          error: 'expected an indented block na linha 2',
        }),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'sales-1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(
      'x = int(input())\nwhile x != 0:\n    print("ok")',
    );
    await flushLiveAnalysis();
    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue('while x != 0:');
    await flushLiveAnalysis();

    expect(wrapper.text()).toContain('expected an indented block na linha 2');
    expect(completedNodeIds(wrapper)).toEqual(['B', 'C']);
  });

  it('returns every block to pending when the editor is cleared', async () => {
    const api = {
      getExercise: vi.fn(async () => preciseSalesExercise),
      requestHint: vi.fn(),
      requestFinalReview: vi.fn(),
    };
    const workerClient = {
      generateFlowTree: vi.fn()
        .mockResolvedValueOnce({
          syntaxOk: true,
          tree: astModule([
            astInputAssignment('x', 1),
            astControl('While', astComparison('x', 'NotEq', 0, 2), [astPrint('ok', 3)], 2),
          ]),
        })
        .mockResolvedValueOnce({ syntaxOk: true, tree: astModule() }),
      runCode: vi.fn(),
      terminate: vi.fn(),
    };
    const wrapper = mount(PracticeView, {
      props: { api, exerciseId: 'sales-1', workerClient },
      global: { stubs: { MermaidChart: true } },
    });
    await flushPromises();

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(
      'x = int(input())\nwhile x != 0:\n    print("ok")',
    );
    await flushLiveAnalysis();
    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue('');
    await flushLiveAnalysis();

    expect(wrapper.text()).toContain('0 de 4 blocos');
    expect(completedNodeIds(wrapper)).toEqual([]);
    expect(workerClient.generateFlowTree).toHaveBeenLastCalledWith('');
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
      generateFlowTree: vi.fn()
        .mockResolvedValueOnce({
          syntaxOk: true,
          tree: astModule([astInputAssignment('nota', 1), astInputAssignment('comentario', 2)]),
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
    await flushLiveAnalysis();
    expect(wrapper.text()).toContain('2 de 2 blocos');

    await wrapper.get('textarea[aria-label="Código Python do aluno"]').setValue(
      "nota = input()\ncomentario = input()\nif nota == 5:",
    );
    await flushLiveAnalysis();

    expect(wrapper.text()).toContain('expected an indented block na linha 3');
    expect(wrapper.text()).toContain('2 de 2 blocos');
  });

  it('debounces and coalesces local parsing while invalidating stale results immediately', async () => {
    vi.useFakeTimers();
    const staleParse = createDeferred();
    const debouncedExercise = {
      ...exercise,
      blocks: [{
        ...exercise.blocks[0],
        rubric: {
          allOf: [{ type: 'call', name: 'input', targetBind: 'value' }],
          anyOf: [],
        },
      }],
    };
    let wrapper;

    try {
      const api = {
        getExercise: vi.fn(async () => debouncedExercise),
        regenerateRubrics: vi.fn(),
        requestHint: vi.fn(),
        requestFinalReview: vi.fn(),
      };
      const workerClient = {
        generateFlowTree: vi.fn((code) => {
          if (code === 'first = input()') {
            return staleParse.promise;
          }
          return Promise.resolve({
            syntaxOk: true,
            tree: astModule([astInputAssignment('latest', 1)]),
          });
        }),
        runCode: vi.fn(),
        terminate: vi.fn(),
      };
      wrapper = mount(PracticeView, {
        props: { api, exerciseId: 'e1', workerClient },
        global: { stubs: { MermaidChart: true } },
      });
      await flushPromises();
      const editor = wrapper.get('textarea[aria-label="Código Python do aluno"]');

      await editor.setValue('first = input()');
      expect(workerClient.generateFlowTree).not.toHaveBeenCalled();
      await vi.advanceTimersByTimeAsync(250);
      expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(1);

      await editor.setValue('second = input()');
      await editor.setValue('latest = input()');
      staleParse.resolve({
        syntaxOk: true,
        tree: astModule([astInputAssignment('first', 1)]),
      });
      await flushPromises();

      expect(wrapper.text()).toContain('0 de 1 blocos');
      expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(1);

      await vi.advanceTimersByTimeAsync(250);
      await flushPromises();

      expect(workerClient.generateFlowTree).toHaveBeenCalledTimes(2);
      expect(workerClient.generateFlowTree).toHaveBeenLastCalledWith('latest = input()');
      expect(wrapper.text()).toContain('1 de 1 blocos');
      expect(api.regenerateRubrics).not.toHaveBeenCalled();
      expect(api.requestHint).not.toHaveBeenCalled();
      expect(api.requestFinalReview).not.toHaveBeenCalled();
    } finally {
      wrapper?.unmount();
      vi.useRealTimers();
    }
  });
});
