import { flushPromises, mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';
import CsvImportView from '../views/CsvImportView.vue';

describe('CsvImportView', () => {
  it('displays stage-specific generation errors in compact result cards', async () => {
    const api = {
      importEvaluatorRow: vi.fn(async (row) => {
        if (row.enunciado === 'Questao 1') {
          throw new Error('Falha na etapa de blocos e critérios: missing nodes');
        }
        if (row.enunciado === 'Questao 2') {
          return { skipped: true };
        }
        return { exercise: { id: 'ex-3', status: 'approved' } };
      }),
    };

    const wrapper = mount(CsvImportView, { props: { api } });

    const csvContent = 'nome,enunciado,codigo\nPrimeira,Questao 1,print(1)\nSegunda,Questao 2,print(2)\nTerceira,Questao 3,print(3)';
    const file = new File([csvContent], 'test.csv', { type: 'text/csv' });
    // In jsdom File.prototype.text may need a polyfill if not present
    if (!file.text) {
      file.text = async () => csvContent;
    }

    const input = wrapper.get('[data-testid="evaluator-csv-input"]');
    Object.defineProperty(input.element, 'files', {
      value: [file],
      writable: false,
    });
    await input.trigger('change');

    await wrapper.get('[data-testid="import-evaluator-csv"]').trigger('click');
    await flushPromises();

    expect(api.importEvaluatorRow).toHaveBeenCalledTimes(3);
    expect(api.importEvaluatorRow).toHaveBeenCalledWith(expect.objectContaining({ nome: 'Primeira' }));

    const cards = wrapper.findAll('.mini-card');
    expect(cards).toHaveLength(3);

    expect(cards[0].text()).toContain('Questão 1');
    expect(cards[0].find('.status-error').text()).toBe('Falha na etapa de blocos e critérios: missing nodes');

    expect(cards[1].text()).toContain('Questão 2');
    expect(cards[1].text()).toContain('Já existia, ignorada.');

    expect(cards[2].text()).toContain('Questão 3');
    expect(cards[2].find('.status-success').text()).toBe('Criada e disponível para avaliação.');

    expect(wrapper.text()).toContain('1 questão(ões) aprovada(s) e 1 com falha.');
  });
});
