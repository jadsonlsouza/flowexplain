import { describe, expect, it } from 'vitest';
import { mount } from '@vue/test-utils';
import App from '../App.vue';

describe('App teacher workflow', () => {
  it('starts on the catalog and navigates to exercise creation', async () => {
    const wrapper = mount(App);

    expect(wrapper.text()).toContain('Assuntos');

    await wrapper.get('[data-testid="nav-create"]').trigger('click');

    expect(wrapper.text()).toContain('Criar exercício');
  });
});
