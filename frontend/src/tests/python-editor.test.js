import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import PythonEditor from '../components/PythonEditor.vue';

describe('PythonEditor', () => {
  it('inserts four spaces when Tab is pressed inside the code editor', async () => {
    const wrapper = mount(PythonEditor, {
      props: {
        modelValue: 'if True:\nprint("ok")',
      },
    });
    const textarea = wrapper.get('textarea');
    textarea.element.selectionStart = 9;
    textarea.element.selectionEnd = 9;

    await textarea.trigger('keydown', { key: 'Tab' });

    expect(wrapper.emitted('update:modelValue')?.[0]).toEqual(['if True:\n    print("ok")']);
  });
});
