import { beforeEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import mermaid from 'mermaid';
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
  beforeEach(() => {
    vi.clearAllMocks();
    mermaid.render.mockResolvedValue({
      svg: `
        <svg>
          <g class="node" id="flowchart-A-0">
            <span class="nodeLabel">Preparar aula</span>
          </g>
          <g class="node" id="flowchart-B-1">
            <span class="nodeLabel">Validar entrada</span>
          </g>
        </svg>
      `,
    });
  });

  it('configures bounded wrapping for flowchart labels', () => {
    mount(MermaidChart, { props: { code: 'flowchart TD\nA["A long label"]' } });
    expect(mermaid.initialize).toHaveBeenCalledWith(expect.objectContaining({
      htmlLabels: true,
      securityLevel: 'strict',
      flowchart: expect.objectContaining({ htmlLabels: true, wrappingWidth: 180 }),
      themeCSS: expect.stringContaining('overflow-wrap'),
    }));
  });

  it('marks only intended completed mermaid nodes after rendering', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
        completedNodeIds: ['B'],
      },
    });

    await flushPromises();

    const nodes = wrapper.findAll('.node');
    expect(nodes).toHaveLength(2);
    expect(nodes[0].classes()).not.toContain('is-completed-node');
    expect(nodes[1].classes()).toContain('is-completed-node');
  });

  it('marks supplied partial mermaid nodes', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
        partialNodeIds: ['B'],
      },
    });

    await flushPromises();

    expect(wrapper.find('#flowchart-A-0').classes()).not.toContain('is-partial-node');
    expect(wrapper.find('#flowchart-B-1').classes()).toContain('is-partial-node');
  });

  it('keeps a completed node green when it is also partial', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
        completedNodeIds: ['B'],
        partialNodeIds: ['B'],
      },
    });

    await flushPromises();

    expect(wrapper.find('#flowchart-B-1').classes()).toContain('is-completed-node');
    expect(wrapper.find('#flowchart-B-1').classes()).not.toContain('is-partial-node');
  });

  it('emits node-click with the clicked node id and label', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
      },
    });

    await flushPromises();
    await wrapper.find('#flowchart-B-1').trigger('click');

    expect(wrapper.emitted('node-click')).toEqual([
      [
        {
          nodeId: 'B',
          label: 'Validar entrada',
        },
      ],
    ]);
  });

  it('marks the active mermaid node after rendering', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
        activeNodeId: 'A',
      },
    });

    await flushPromises();

    expect(wrapper.find('#flowchart-A-0').classes()).toContain('is-active-node');
    expect(wrapper.find('#flowchart-B-1').classes()).not.toContain('is-active-node');
  });

  it('reapplies completed classes after prop updates', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
        completedNodeIds: ['A'],
      },
    });

    await flushPromises();
    expect(wrapper.find('#flowchart-A-0').classes()).toContain('is-completed-node');
    expect(wrapper.find('#flowchart-B-1').classes()).not.toContain('is-completed-node');

    await wrapper.setProps({ completedNodeIds: ['B'] });

    expect(wrapper.find('#flowchart-A-0').classes()).not.toContain('is-completed-node');
    expect(wrapper.find('#flowchart-B-1').classes()).toContain('is-completed-node');
  });

  it('marks completed nodes when mermaid prefixes rendered node ids', async () => {
    mermaid.render.mockResolvedValueOnce({
      svg: `
        <svg>
          <g class="node" id="mermaid-chart-123-flowchart-A-0">
            <span class="nodeLabel">Preparar</span>
          </g>
          <g class="node" id="mermaid-chart-123-flowchart-B-1">
            <span class="nodeLabel">Ler entrada</span>
          </g>
        </svg>
      `,
    });

    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
        completedNodeIds: ['B'],
      },
    });

    await flushPromises();

    expect(wrapper.find('#mermaid-chart-123-flowchart-A-0').classes()).not.toContain('is-completed-node');
    expect(wrapper.find('#mermaid-chart-123-flowchart-B-1').classes()).toContain('is-completed-node');
  });

  it('clears stale SVG and shows error UI when rendering fails', async () => {
    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
      },
    });

    await flushPromises();
    expect(wrapper.find('svg').exists()).toBe(true);

    mermaid.render.mockRejectedValueOnce(new Error('Fluxograma invalido'));
    await wrapper.setProps({ code: 'flowchart TD\nA -->' });
    await flushPromises();

    expect(wrapper.find('svg').exists()).toBe(false);
    expect(wrapper.find('[role="alert"]').text()).toBe('Fluxograma invalido');
  });

  it('sanitizes executable vectors from rendered SVG before insertion', async () => {
    mermaid.render.mockResolvedValueOnce({
      svg: `
        <svg>
          <script>alert('xss')</script>
          <foreignObject>
            <div class="nodeLabel" onclick="alert('xss')">Texto seguro</div>
            <script>alert('xss')</script>
          </foreignObject>
          <g class="node" id="flowchart-A-0" onclick="alert('xss')">
            <a href="javascript:alert('xss')" xlink:href="javascript:alert('xss')">
              <image src="javascript:alert('xss')" />
              <span class="nodeLabel">Preparar aula</span>
            </a>
          </g>
        </svg>
      `,
    });

    const wrapper = mount(MermaidChart, {
      props: {
        code: 'flowchart TD\nA --> B',
      },
    });

    await flushPromises();

    expect(wrapper.find('script').exists()).toBe(false);
    expect(wrapper.find('foreignObject').exists()).toBe(true);
    expect(wrapper.find('foreignObject .nodeLabel').text()).toBe('Texto seguro');
    expect(wrapper.find('foreignObject .nodeLabel').attributes('onclick')).toBeUndefined();
    expect(wrapper.find('.node').attributes('onclick')).toBeUndefined();
    expect(wrapper.find('a').attributes('href')).toBeUndefined();
    expect(wrapper.find('a').attributes('xlink:href')).toBeUndefined();
    expect(wrapper.find('image').attributes('src')).toBeUndefined();
  });
});
