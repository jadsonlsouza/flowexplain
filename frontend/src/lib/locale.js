import { ref } from 'vue';

const STORAGE_KEY = 'flow-live-language';
const english = {
  'Catálogo': 'Catalog',
  'Exercícios Python com fluxograma vivo': 'Python exercises with a live flowchart',
  'Navegação principal': 'Main navigation',
  'Modo de resposta': 'Answer mode',
  'Criar exercício': 'Create exercise',
  'Importar questões': 'Import questions',
  'Avaliações': 'Evaluations',
  'Estudos de autoria': 'Authoring studies',
  'Acessar avaliação': 'Access evaluation',
  'Participar de estudo': 'Join study',
  'Estudo de autoria visual': 'Visual authoring study',
  'Avaliação de fluxogramas': 'Flowchart evaluation',
  'Questões cadastradas': 'Saved questions',
  'Atualizando...': 'Refreshing...',
  'Atualizar': 'Refresh',
  'Assunto': 'Subject',
  'Todos os assuntos': 'All subjects',
  'questão': 'question',
  'questões': 'questions',
  'Excluindo...': 'Deleting...',
  'Questão': 'Question',
  'Ações': 'Actions',
  'Aprovada': 'Approved',
  'Rascunho': 'Draft',
  'Exercício sem título': 'Untitled exercise',
  'Carregando questões...': 'Loading questions...',
  'Nenhuma questão encontrada.': 'No questions found.',
  'Anterior': 'Previous',
  'Próxima': 'Next',
  'Página': 'Page',
  'de': 'of',
};

export function createLocale(storage) {
  let saved;
  try { saved = storage?.getItem(STORAGE_KEY); } catch { /* Storage may be unavailable. */ }
  const language = ref(saved === 'en' ? 'en' : 'pt');
  function setLanguage(value) {
    if (!['pt', 'en'].includes(value)) return;
    language.value = value;
    try { storage?.setItem(STORAGE_KEY, value); } catch { /* Keep the in-memory preference. */ }
    if (typeof document !== 'undefined') document.documentElement.lang = value === 'en' ? 'en' : 'pt-BR';
  }
  function t(value) { return language.value === 'en' ? english[value] || value : value; }
  return { language, setLanguage, t };
}

export const locale = createLocale(typeof localStorage === 'undefined' ? undefined : localStorage);
