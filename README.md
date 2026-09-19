# Flow Explain

MVP local para criar exercicios Python, gerar fluxogramas Mermaid com IA e permitir que alunos resolvam exercicios com blocos ficando verdes ao vivo.

## Requisitos

- Python 3.11+
- Node.js 20+
- Chave `OPENAI_API_KEY` para criacao, dicas e verificacao final

## Backend

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
PYTHONPATH=backend python backend/flow_live/app.py
```

Backend: `http://localhost:4000`

### Validacao Local Do Container Cloud Run

Construa a imagem a partir da raiz do repositório e inicie a API na porta que
o Cloud Run fornece. Para a validação local abaixo, `FLASK_ENV=development`
mantém o banco SQLite local disponível:

```bash
docker build -f backend/Dockerfile -t fluxograma-live-api .
docker run --rm -e PORT=8080 -e FLASK_ENV=development -p 8080:8080 fluxograma-live-api
```

Em outro terminal, confirme a disponibilidade da API:

```bash
curl -fsS http://127.0.0.1:8080/health
```

O resultado esperado é `{"status":"ok"}`. Em produção, forneça
`DATABASE_URL`, `OPENAI_API_KEY` e `ALLOWED_ORIGINS` como secrets ou variáveis
de ambiente do Cloud Run. Nunca inclua esses valores na imagem Docker.

### Variáveis de ambiente da API

| Variável | Uso |
| --- | --- |
| `DATABASE_URL` | **Somente servidor.** URL de conexão PostgreSQL/Supabase usada em produção. Sem ela, o desenvolvimento local usa `DATABASE_PATH` com SQLite. |
| `OPENAI_API_KEY` | **Somente servidor.** Chave usada pelo backend para gerar exercícios, explicações e avaliações com IA. Nunca a exponha no frontend. |
| `AUTHORING_ADMIN_KEY` | **Somente servidor.** Código exigido para administrar os estudos de autoria visual. Armazene-o como secret no Cloud Run e informe-o apenas às pessoas que administrarão esses estudos. |
| `ALLOWED_ORIGINS` | Lista de origens web permitidas, separadas por vírgula. Em desenvolvimento, o padrão é `http://localhost:5173`; em produção é obrigatória. |
| `PUBLIC_BASE_URL` | URL pública do frontend usada ao compor links compartilháveis. |
| `FLASK_ENV` | Use `production` no Cloud Run. Nesse modo, a API não inicia sem `DATABASE_URL` e `ALLOWED_ORIGINS`. |
| `PORT` | Porta HTTP em que a API escuta. O Cloud Run a fornece automaticamente; o servidor de produção deve respeitá-la. |

## Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:5173`

### Deploy Do Frontend Na Vercel

Importe o repositório `jads0n/flowexplain` na Vercel, defina `frontend` como
**Root Directory** e selecione o preset **Vite**. Configure somente a variável
de ambiente abaixo no projeto Vercel:

| Variável | Produção | Preview |
| --- | --- | --- |
| `VITE_API_BASE_URL` | URL pública da API no Cloud Run | URL apropriada da API de preview |

Por exemplo: `https://your-cloud-run-service.a.run.app`. O frontend não recebe
`OPENAI_API_KEY`, `DATABASE_URL`, chaves do Supabase ou qualquer segredo do
servidor. Quando `VITE_API_BASE_URL` é omitida no desenvolvimento local, o
cliente usa `http://localhost:4000`.

Um push na branch de produção configurada na Vercel cria o deploy de produção;
as demais branches recebem deploys de preview.

## Configuração Única Da Nuvem

Antes do primeiro deploy, realize estes passos manualmente e nesta ordem:

1. Crie o projeto Supabase e obtenha a `DATABASE_URL` Postgres pooled.
2. Crie o repositório Artifact Registry indicado por `ARTIFACT_REGISTRY_REPOSITORY`.
3. Crie a service account de execução do Cloud Run. Ela precisa de `Secret Manager Secret Accessor` para ler os secrets `openai-api-key`, `database-url` e `authoring-admin-key`.
4. Armazene `openai-api-key`, `database-url` e `authoring-admin-key` no Secret Manager.
5. Configure o provedor OIDC de Workload Identity Federation do GitHub com a condição `assertion.repository == 'jads0n/flowexplain'`.
6. Conceda à service account de deploy os papéis Cloud Run Developer, Artifact Registry Writer e Service Account User para atuar como a conta de execução.
7. Adicione as variáveis do repositório GitHub Actions: `GCP_PROJECT_ID`, `GCP_REGION`, `WIF_PROVIDER`, `CLOUD_RUN_SERVICE`, `CLOUD_RUN_SERVICE_ACCOUNT`, `CLOUD_RUN_RUNTIME_SERVICE_ACCOUNT`, `ARTIFACT_REGISTRY_REPOSITORY` e `PRODUCTION_FRONTEND_ORIGIN`.
8. Importe os dados SQLite usando o comando de migração abaixo.
9. Faça push ou merge para `main`, verifique `/health` na URL retornada pelo Cloud Run e então configure a Vercel com essa URL.

O workflow `.github/workflows/verify-and-deploy.yml` executa testes Python,
testes de paridade PostgreSQL, testes/build do frontend e só publica a API em
pushes para `main`. A autenticação com Google Cloud usa OIDC; nenhuma chave de
service account é armazenada no GitHub. `CLOUD_RUN_SERVICE_ACCOUNT` identifica
a conta de deploy autenticada por OIDC; `CLOUD_RUN_RUNTIME_SERVICE_ACCOUNT`
identifica a conta com a qual o container Flask é executado. Elas são contas
distintas e a conta de runtime é a única que precisa ler os secrets da API.

## Testes

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
cd frontend && npm test -- --run && npm run build
```

## Migração Manual Para PostgreSQL

Antes do corte para produção, importe explicitamente os dados do SQLite local
para o PostgreSQL/Supabase. O comando abre a origem somente para leitura,
preserva IDs e pode ser executado novamente sem duplicar registros:

```bash
export DATABASE_URL='postgresql://...'
PYTHONPATH=backend python backend/scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path backend/data/fluxograma_live.sqlite
```

A migração valida as contagens de todas as tabelas antes de informar sucesso.
Ela é uma operação manual de operador antes do corte de produção e nunca deve
ser executada por CI/CD.

## Fluxo De Uso

1. Abra o frontend.
2. Clique em Criar exercicio.
3. Informe assunto, enunciado e gabarito.
4. Gere o rascunho com IA.
5. Revise e aprove.
6. Volte ao catalogo.
7. Abra o exercicio.
8. Digite uma solucao Python.
9. Consulte o fluxograma de referencia fixo na coluna esquerda; os blocos ficam verdes conforme a validacao ao vivo identifica etapas da solucao.
10. Na analise do codigo, use `Gerar fluxo AST` para montar o fluxo estrutural do Python ou `Gerar fluxo abstrato` para solicitar uma representacao resumida.
11. Os resultados ficam em cache durante a sessao, mesmo ao trocar de aba ou recolher o painel. Ao editar o codigo depois de gerar um resultado, ele recebe o aviso `Desatualizado`; gere novamente para atualiza-lo.
12. Na aba Comparacao, `Correspondente` indica uma etapa alinhada ao gabarito, `Diferenca de caminho` indica ramificacoes ou ordem diferentes, `Ausente` indica uma etapa esperada que nao foi encontrada e `Extra informativo` indica uma etapa adicional do codigo do aluno.
13. Rode exemplos, peca dicas e faca verificacao final.

## Geração em Estágios

A geração de exercícios com IA segue um pipeline desacoplado em 3 etapas com validação e reparo isolados:

1. **Fluxograma Mermaid (`generate_mermaid`)**: gera apenas o diagrama em sintaxe `flowchart TD`, garantindo nós semânticos, formas apropriadas (ex: paralelogramos para entrada/saída) e fechamento visual de laços.
2. **Blocos e Critérios (`generate_blocks`)**: recebe o fluxograma Mermaid imutável e valida o mapeamento exato dos nós não-terminais com rubricas estruturais e evidências de referência.
3. **Explicações Canônicas (`generate_explanations`)**: gera explicações pedagógicas passo a passo vinculadas aos nós e trechos literais do código Python de referência. A resposta final do nó terminal (`terminalExplanation.finalAnswer`) é extraída deterministicamente no backend a partir do código Python.

Falhas de validação durante o processo acionam reparo focado apenas na etapa que falhou, preservando os artefatos anteriores já aprovados e reportando o estágio com falha (`fluxograma`, `blocos e critérios` ou `explicações`) tanto na criação de rascunhos quanto na importação em lote via CSV.
