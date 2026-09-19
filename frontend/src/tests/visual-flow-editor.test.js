import { describe, expect, it, vi } from 'vitest';
import { mount } from '@vue/test-utils';

vi.mock('@vue-flow/core', async () => {
  const { defineComponent, h } = await vi.importActual('vue');

  return {
    VueFlow: defineComponent({
      name: 'VueFlow',
      props: {
        nodes: { type: Array, default: () => [] },
        nodeTypes: { type: Object, default: () => ({}) },
      },
      emits: ['connect', 'nodes-change', 'edges-change', 'edge-click', 'pane-ready'],
      setup(props, { slots }) {
        return () => h('div', { class: 'vue-flow-stub' }, [
          ...props.nodes.map((node) => h(props.nodeTypes[node.type], {
            id: node.id,
            data: node.data,
            selected: false,
          })),
          slots.default?.(),
        ]);
      },
    }),
    Handle: defineComponent({ template: '<span class="flow-handle" />' }),
    Position: { Top: 'top', Bottom: 'bottom' },
  };
});

import VisualFlowEditor from '../components/VisualFlowEditor.vue';

const initialGraph = {
  nodes: [
    { id: 'n1', kind: 'terminal', label: 'Início', x: 40, y: 50 },
    { id: 'n2', kind: 'process', label: 'Somar valores', x: 240, y: 50 },
  ],
  edges: [{ id: 'e1', source: 'n1', target: 'n2', label: '' }],
};

function mountEditor(props = {}) {
  return mount(VisualFlowEditor, {
    props: {
      graph: initialGraph,
      ...props,
    },
  });
}

function flowCanvas(wrapper) {
  return wrapper.findComponent({ name: 'VueFlow' });
}

describe('VisualFlowEditor', () => {
  it('offers the four flowchart shapes in its palette', () => {
    const wrapper = mountEditor();

    expect(wrapper.findAll('[data-flow-kind]')).toHaveLength(4);
    expect(wrapper.text()).toContain('Início/Fim');
    expect(wrapper.text()).toContain('Entrada/Saída');
    expect(wrapper.text()).toContain('Processamento');
    expect(wrapper.text()).toContain('Decisão');
  });

  it('adds a typed node from the palette and emits the graph update', async () => {
    const wrapper = mountEditor({ graph: { nodes: [], edges: [] } });

    await wrapper.find('[data-flow-kind="decision"]').trigger('click');

    const emittedGraph = wrapper.emitted('update:graph').at(-1)[0];
    expect(emittedGraph.nodes).toHaveLength(1);
    expect(emittedGraph.nodes[0]).toMatchObject({ kind: 'decision', label: 'Nova decisão' });
  });

  it('updates a node label when text is edited inside the node', async () => {
    const wrapper = mountEditor();
    const input = wrapper.find('[data-node-id="n2"] input');

    await input.setValue('Calcular total');

    const emittedGraph = wrapper.emitted('update:graph').at(-1)[0];
    expect(emittedGraph.nodes.find((node) => node.id === 'n2').label).toBe('Calcular total');
  });

  it('marks inline node text as nodrag so editing never starts a canvas drag', () => {
    const wrapper = mountEditor();

    expect(wrapper.find('[data-node-id="n2"] input').classes()).toContain('nodrag');
  });

  it('creates and labels a connection between selected nodes', async () => {
    const wrapper = mountEditor({ graph: { nodes: initialGraph.nodes, edges: [] } });

    await wrapper.find('[data-node-id="n1"]').trigger('click');
    await wrapper.find('[data-node-id="n2"]').trigger('click');

    let emittedGraph = wrapper.emitted('update:graph').at(-1)[0];
    expect(emittedGraph.edges).toHaveLength(1);
    expect(emittedGraph.edges[0]).toMatchObject({ source: 'n1', target: 'n2', label: '' });

    await wrapper.find('[data-edge-label]').setValue('Sim');

    emittedGraph = wrapper.emitted('update:graph').at(-1)[0];
    expect(emittedGraph.edges[0].label).toBe('Sim');
  });

  it('deletes the selected edge or node', async () => {
    const wrapper = mountEditor();

    await wrapper.find('[data-edge-id="e1"]').trigger('click');
    await wrapper.find('[data-delete-selection]').trigger('click');

    const emittedGraph = wrapper.emitted('update:graph').at(-1)[0];
    expect(emittedGraph.edges).toEqual([]);
  });

  it('persists Vue Flow node remove changes and deletes the incident edges', async () => {
    const wrapper = mountEditor();

    flowCanvas(wrapper).vm.$emit('nodes-change', [{ type: 'remove', id: 'n1' }]);

    const emittedGraph = wrapper.emitted('update:graph').at(-1)[0];
    expect(emittedGraph.nodes.map((node) => node.id)).toEqual(['n2']);
    expect(emittedGraph.edges).toEqual([]);
  });

  it('selects a canvas edge from Vue Flow’s edge-click payload for label editing', async () => {
    const wrapper = mountEditor();

    flowCanvas(wrapper).vm.$emit('edge-click', {
      event: new MouseEvent('click'),
      edge: { id: 'e1', source: 'n1', target: 'n2' },
    });

    await wrapper.vm.$nextTick();
    expect(wrapper.find('[data-edge-label]').exists()).toBe(true);
    await wrapper.find('[data-edge-label]').setValue('Não');

    const emittedGraph = wrapper.emitted('update:graph').at(-1)[0];
    expect(emittedGraph.edges[0].label).toBe('Não');
  });

  it('renders a read-only Mermaid preview and prevents graph edits in readonly mode', async () => {
    const wrapper = mountEditor({ readonly: true });

    expect(wrapper.find('[data-mermaid-preview]').exists()).toBe(true);
    expect(wrapper.find('[data-flow-kind="process"]').exists()).toBe(false);
    expect(wrapper.find('[data-node-id="n2"] input').attributes('readonly')).toBeDefined();

    await wrapper.find('[data-node-id="n2"] input').setValue('Não deve mudar');
    expect(wrapper.emitted('update:graph')).toBeUndefined();
  });
});
