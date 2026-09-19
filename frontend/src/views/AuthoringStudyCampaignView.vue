<script setup>
import { computed, onMounted, ref, watch } from 'vue';
import { Trash2 } from 'lucide-vue-next';

const ADMIN_KEY_STORAGE = 'authoring-study-admin-key';
const props = defineProps({
  api: { type: Object, required: true },
  adminKey: { type: String, default: '' },
});
const emit = defineEmits(['update:admin-key', 'open-results']);

const activeTab = ref('create');
const activeAdminKey = ref(props.adminKey || sessionStorage.getItem(ADMIN_KEY_STORAGE) || '');
const keyInput = ref(activeAdminKey.value);
const exercises = ref([]);
const studies = ref([]);
const selectedIds = ref([]);
const manualName = ref('');
const random = ref({ name: '', professorCount: 1, questionsPerProfessor: 1 });
const generatedBatches = ref([]);
const error = ref('');
const loading = ref(false);

const selectedCount = computed(() => selectedIds.value.length);
const hasAdminKey = computed(() => Boolean(activeAdminKey.value.trim()));

function applyAdminKey() {
  const key = keyInput.value.trim();
  if (!key) {
    error.value = 'Informe a chave administrativa para continuar.';
    return;
  }
  sessionStorage.setItem(ADMIN_KEY_STORAGE, key);
  activeAdminKey.value = key;
  props.api.setAuthoringAdminKey(key);
  emit('update:admin-key', key);
  error.value = '';
  load();
}

function clearAdminKey() {
  keyInput.value = '';
  activeAdminKey.value = '';
  sessionStorage.removeItem(ADMIN_KEY_STORAGE);
  props.api.setAuthoringAdminKey('');
  emit('update:admin-key', '');
  exercises.value = [];
  studies.value = [];
}

async function load() {
  if (!hasAdminKey.value) return;
  loading.value = true;
  error.value = '';
  try {
    [exercises.value, studies.value] = await Promise.all([
      props.api.listAuthoringStudyExercises(),
      props.api.listAuthoringStudies(),
    ]);
  } catch (err) {
    error.value = err.message || 'Não foi possível carregar os estudos de autoria.';
  } finally {
    loading.value = false;
  }
}

async function createManualStudy() {
  if (!manualName.value.trim() || !selectedIds.value.length) return;
  loading.value = true;
  error.value = '';
  try {
    const created = await props.api.createAuthoringStudy({
      name: manualName.value.trim(), exerciseIds: [...selectedIds.value],
    });
    generatedBatches.value = created.batches || [];
    manualName.value = '';
    selectedIds.value = [];
    studies.value = await props.api.listAuthoringStudies();
  } catch (err) {
    error.value = err.message || 'Não foi possível criar o estudo.';
  } finally {
    loading.value = false;
  }
}

async function createRandomStudy() {
  const payload = {
    name: random.value.name.trim(),
    professorCount: Number(random.value.professorCount),
    questionsPerProfessor: Number(random.value.questionsPerProfessor),
  };
  if (!payload.name || payload.professorCount < 1 || payload.questionsPerProfessor < 1) return;
  loading.value = true;
  error.value = '';
  try {
    const created = await props.api.createRandomAuthoringStudy(payload);
    generatedBatches.value = created.batches || [];
    random.value = { name: '', professorCount: 1, questionsPerProfessor: 1 };
    studies.value = await props.api.listAuthoringStudies();
  } catch (err) {
    error.value = err.message || 'Não foi possível criar a distribuição aleatória.';
  } finally {
    loading.value = false;
  }
}

async function deleteStudy(study) {
  const confirmed = window.confirm(
    `Excluir o estudo "${study.name}"? Todos os lotes, respostas e revisões dele serão apagados.`,
  );
  if (!confirmed) return;
  loading.value = true;
  error.value = '';
  try {
    await props.api.deleteAuthoringStudy(study.id);
    studies.value = studies.value.filter((item) => item.id !== study.id);
  } catch (err) {
    error.value = err.message || 'Não foi possível excluir o estudo.';
  } finally {
    loading.value = false;
  }
}

async function downloadExport(studyId = '') {
  try {
    const { blob, filename } = await props.api.fetchAuthoringStudyExport(studyId);
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    URL.revokeObjectURL(url);
  } catch (err) {
    error.value = err.message || 'Não foi possível baixar o CSV.';
  }
}

watch(() => props.adminKey, (key) => {
  activeAdminKey.value = key || '';
  keyInput.value = key;
  props.api.setAuthoringAdminKey(key);
  if (key) load();
}, { immediate: true });

onMounted(() => {
  if (props.adminKey) load();
});
</script>

<template>
  <section class="stack">
    <section class="panel stack">
      <div class="section-heading">
        <p class="eyebrow">Área administrativa</p>
        <h2>Estudo de autoria visual</h2>
        <p class="muted">A chave fica apenas nesta sessão do navegador e é enviada diretamente à API.</p>
      </div>
      <div class="form-grid two-columns">
        <label class="field">
          <span>Chave administrativa</span>
          <input v-model="keyInput" data-testid="authoring-admin-key" type="password" autocomplete="off" />
        </label>
        <div class="button-row">
          <button data-testid="authoring-admin-key-save" class="button primary" type="button" @click="applyAdminKey">Acessar estudos</button>
          <button v-if="hasAdminKey" class="button secondary" type="button" @click="clearAdminKey">Remover chave</button>
        </div>
      </div>
      <p v-if="error" class="status status-error">{{ error }}</p>
    </section>

    <template v-if="hasAdminKey">
      <div class="button-row" role="tablist" aria-label="Estudos de autoria">
        <button class="button" :class="activeTab === 'create' ? 'primary' : 'secondary'" type="button" @click="activeTab = 'create'">Criar estudo</button>
        <button class="button" :class="activeTab === 'monitor' ? 'primary' : 'secondary'" type="button" @click="activeTab = 'monitor'">Acompanhar</button>
      </div>

      <template v-if="activeTab === 'create'">
        <section class="panel stack">
          <div class="section-heading"><h2>Criar estudo manual</h2><p class="muted">Cria um código para um professor com as questões selecionadas.</p></div>
          <label class="field"><span>Nome do estudo</span><input v-model="manualName" data-testid="authoring-study-name" placeholder="Ex.: Autoria visual - piloto" /></label>
          <div class="selection-list">
            <label v-for="exercise in exercises" :key="exercise.id" class="selection-row">
              <input v-model="selectedIds" :data-testid="`authoring-exercise-${exercise.id}`" type="checkbox" :value="exercise.id" />
              <span><strong>{{ exercise.title }}</strong><small>{{ exercise.subjectName || 'Sem assunto' }}</small></span>
            </label>
            <p v-if="!loading && !exercises.length" class="muted">Nenhuma questão elegível foi encontrada.</p>
          </div>
          <div class="button-row"><button data-testid="create-authoring-study" class="button primary" type="button" :disabled="loading || !manualName.trim() || !selectedCount" @click="createManualStudy">Gerar código</button><span class="muted">{{ selectedCount }} selecionada(s)</span></div>
        </section>
        <section class="panel stack">
          <div class="section-heading"><h2>Distribuição aleatória exclusiva</h2><p class="muted">Uma questão não se repete entre os professores deste estudo.</p></div>
          <div class="form-grid two-columns">
            <label class="field"><span>Nome-base</span><input v-model="random.name" data-testid="authoring-random-name" /></label>
            <label class="field"><span>Professores</span><input v-model.number="random.professorCount" data-testid="authoring-professor-count" type="number" min="1" /></label>
            <label class="field"><span>Questões por professor</span><input v-model.number="random.questionsPerProfessor" data-testid="authoring-questions-per-professor" type="number" min="1" /></label>
          </div>
          <div class="button-row"><button data-testid="create-random-authoring-study" class="button primary" type="button" :disabled="loading || !random.name.trim()" @click="createRandomStudy">Gerar códigos</button></div>
        </section>
        <section v-if="generatedBatches.length" class="panel access-code-list">
          <div v-for="batch in generatedBatches" :key="batch.id" class="access-code-box"><span>{{ batch.name }} · {{ batch.exerciseCount }} questão(ões)</span><strong>{{ batch.accessCode }}</strong></div>
        </section>
      </template>

      <section v-else class="panel stack">
        <div class="section-heading split-heading"><div><h2>Estudos criados</h2><p class="muted">Acompanhe sessões e abra respostas concluídas para revisão.</p></div><button class="button secondary" type="button" @click="downloadExport()">Baixar CSV geral</button></div>
        <article v-for="study in studies" :key="study.id" class="mini-card">
          <strong>{{ study.name }}</strong>
          <span>{{ study.batches?.length || 0 }} lote(s)</span>
          <div v-for="batch in study.batches" :key="batch.id" class="access-code-box"><span>{{ batch.name }} · {{ batch.exerciseCount }} questão(ões)</span><code class="code-pill">{{ batch.accessCode }}</code></div>
          <div class="button-row"><button :data-testid="`authoring-study-progress-${study.id}`" class="button secondary" type="button" @click="emit('open-results', study.id)">Ver progresso</button><button class="button secondary" type="button" @click="downloadExport(study.id)">Baixar CSV</button><button :data-testid="`delete-authoring-study-${study.id}`" class="icon-button danger" type="button" :aria-label="`Excluir estudo ${study.name}`" @click="deleteStudy(study)"><Trash2 :size="17" /></button></div>
        </article>
        <p v-if="!loading && !studies.length" class="muted">Ainda não há estudos criados.</p>
      </section>
    </template>
  </section>
</template>
