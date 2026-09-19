<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import MermaidChart from '../components/MermaidChart.vue';

const props = defineProps({ api: { type: Object, required: true }, submissionId: { type: String, required: true } });
const emit = defineEmits(['back']);
const submission = ref(null);
const decision = ref('');
const comment = ref('');
const saving = ref(false);
const error = ref('');
const score = computed(() => submission.value?.metrics?.score);

async function load() {
  error.value = '';
  try {
    submission.value = await props.api.getAuthoringStudySubmission(props.submissionId);
    decision.value = submission.value.review?.decision || '';
    comment.value = submission.value.review?.comment || '';
  } catch (err) {
    error.value = err.message || 'Não foi possível carregar a submissão.';
  }
}

async function saveReview() {
  if (!decision.value) return;
  saving.value = true;
  error.value = '';
  try {
    const data = await props.api.saveAuthoringStudyReview(props.submissionId, {
      decision: decision.value,
      comment: comment.value,
    });
    submission.value.review = data.review;
  } catch (err) {
    error.value = err.message || 'Não foi possível salvar a revisão.';
  } finally {
    saving.value = false;
  }
}

function selectDecision(nextDecision) {
  decision.value = nextDecision;
  saveReview();
}

watch(() => props.submissionId, load);
onMounted(load);
</script>

<template>
  <section class="stack">
    <div class="button-row"><button class="button secondary" type="button" @click="emit('back')">Voltar ao progresso</button></div>
    <p v-if="error" class="status status-error">{{ error }}</p>
    <template v-if="submission">
      <section class="panel stack">
        <div class="section-heading"><p class="eyebrow">Revisão privada</p><h2>{{ submission.exercise.title }}</h2><p class="muted">Duração: {{ submission.durationSeconds }} s</p></div>
        <div class="prompt-box"><h3>Enunciado</h3><p>{{ submission.exercise.prompt }}</p></div>
        <div class="form-grid two-columns"><section><h3>Código de referência</h3><pre class="reference-code">{{ submission.exercise.referenceCode }}</pre></section><section><h3>Fluxograma do professor</h3><MermaidChart v-if="submission.mermaid" :code="submission.mermaid" /></section></div>
      </section>
      <section class="panel stack">
        <div class="section-heading"><h2>Comparação automática privada</h2><p v-if="score !== undefined" class="status status-info">{{ score }}%</p><p v-else class="muted">Métricas ainda indisponíveis.</p></div>
        <dl v-if="submission.metrics" class="metrics-list"><template v-for="(value, key) in submission.metrics" :key="key"><dt>{{ key }}</dt><dd>{{ typeof value === 'object' ? JSON.stringify(value) : value }}</dd></template></dl>
        <details><summary>Mermaid do professor</summary><pre class="reference-code">{{ submission.mermaid }}</pre></details>
        <details><summary>Mermaid de referência</summary><pre class="reference-code">{{ submission.exercise.referenceMermaid }}</pre></details>
      </section>
      <section class="panel stack">
        <div class="section-heading"><h2>Parecer global</h2><p class="muted">A decisão é salva assim que for selecionada. O comentário é opcional.</p></div>
        <div class="decision-options">
          <label><input :checked="decision === 'correct'" data-testid="authoring-review-correct" type="radio" name="authoring-review" value="correct" @change="selectDecision('correct')" /> Correto</label>
          <label><input :checked="decision === 'incorrect'" data-testid="authoring-review-incorrect" type="radio" name="authoring-review" value="incorrect" @change="selectDecision('incorrect')" /> Incorreto</label>
        </div>
        <label class="field"><span>Comentário opcional</span><textarea v-model="comment" data-testid="authoring-review-comment" rows="4" /></label>
        <div class="button-row"><button data-testid="save-authoring-review-comment" class="button primary" type="button" :disabled="saving || !decision" @click="saveReview">Salvar comentário</button><span class="muted">{{ saving ? 'Salvando...' : submission.review?.reviewedAt ? 'Salvo' : '' }}</span></div>
      </section>
    </template>
  </section>
</template>
