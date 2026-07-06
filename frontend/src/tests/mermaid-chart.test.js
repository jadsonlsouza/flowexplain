import { describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import MermaidChart from '../components/MermaidChart.vue';

vi.mock('mermaid', () => ({
  default: {
    initialize: vi.fn(),
    render: vi.fn(async () => ({
      svg: `
        <svg>
          <g class="node" id="flowchart-B-1">
            <span class="nodeLabel">Validar entrada</span>
          </g>
        </svg>
      `,
    })),
  },
}));

describe('MermaidChart', () => {
  it('marks completed mermaid nodes after rendering', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
        completedNodeIds: ['B'],
      },
    });

    await flushPromises();

    expect(wrapper.html()).toContain('is-completed-node');
  });
});
