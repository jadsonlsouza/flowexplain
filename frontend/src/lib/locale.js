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
  'Fluxograma vivo': 'Live flowchart', 'Carregando...': 'Loading...', 'blocos': 'blocks',
  'Atualizar critérios': 'Update criteria', 'Passo': 'Step', 'Explicando...': 'Explaining...',
  'Relacionar ao meu código': 'Relate to my code', 'O que este passo resolve': 'What this step solves',
  'Trecho do gabarito': 'Reference code excerpt', 'Passo a passo': 'Step by step', 'Próximo': 'Next',
  'Enunciado': 'Problem statement', 'Código Python': 'Python code', 'Código Python do aluno': 'Student Python code',
  'Entrada de teste': 'Test input', 'Carregar exemplo': 'Load example', 'Rodando...': 'Running...', 'Rodar': 'Run',
  'Pedindo...': 'Requesting...', 'Pedir ajuda': 'Ask for help', 'Verificando...': 'Checking...',
  'Verificar solução': 'Check solution', 'Explique sua lógica': 'Explain your logic',
  'Descreva os passos, decisões e repetições...': 'Describe the steps, decisions, and loops...',
  'Avaliando...': 'Evaluating...', 'Avaliar lógica': 'Evaluate logic', 'Feedback da avaliação': 'Evaluation feedback',
  'Correta': 'Correct', 'Seu fluxograma': 'Your flowchart', 'Fluxograma do gabarito': 'Reference flowchart',
  'Linguagem natural': 'Natural language', 'Fim': 'End',
  'Análise do código': 'Code analysis', 'Gerando fluxo AST...': 'Generating AST flowchart...',
  'Gerar novamente': 'Generate again', 'Gerar fluxo AST': 'Generate AST flowchart',
  'Gerando fluxo abstrato...': 'Generating abstract flowchart...', 'Gerar fluxo abstrato': 'Generate abstract flowchart',
  'Recolher análise do código': 'Collapse code analysis', 'Expandir análise do código': 'Expand code analysis',
  'Tipos de análise': 'Analysis types', 'Meu AST': 'My AST', 'Abstrato': 'Abstract', 'Comparação': 'Comparison',
  'Desatualizado': 'Out of date', 'Gere o fluxo AST para visualizar a análise.': 'Generate the AST flowchart to view the analysis.',
  'Gere o fluxo abstrato para visualizar a análise.': 'Generate the abstract flowchart to view the analysis.',
  'Origem da comparação': 'Comparison source', 'Legenda da comparação': 'Comparison legend',
  'Correspondente': 'Matching', 'Diferença de caminho': 'Path difference', 'Ausente': 'Missing',
  'Extra informativo': 'Informational extra', 'Correspondentes': 'Matches', 'Corresponde a': 'Matches',
  'Nenhuma correspondência.': 'No matches.', 'Ausentes': 'Missing', 'Nenhuma etapa ausente.': 'No missing steps.',
  'Extras': 'Extras', 'Informativo': 'Informational', 'Nenhuma etapa extra.': 'No extra steps.',
  'Diferenças de caminho': 'Path differences', 'Nenhuma diferença de caminho.': 'No path differences.',
  'Gere o fluxo AST para comparar com o exercício.': 'Generate the AST flowchart to compare it with the exercise.',
  'Gere o fluxo abstrato para comparar com o exercício.': 'Generate the abstract flowchart to compare it with the exercise.',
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
