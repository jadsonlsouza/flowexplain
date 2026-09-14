# Migracao para Vercel, Cloud Run e Supabase

**Data:** 2026-09-13

## Objetivo

Publicar o Fluxograma Live com frontend Vue na Vercel, API Flask no Google
Cloud Run e persistencia no PostgreSQL gerenciado pelo Supabase. A mudanca deve
preservar os dados existentes do SQLite, manter o acesso de avaliadores por
codigo de campanha e proteger todos os segredos no backend.

## Decisoes

- O navegador conversa exclusivamente com a API Flask; ele nao acessa o
  Supabase diretamente nesta fase.
- Supabase Auth nao faz parte desta migracao. Administracao e avaliacao mantem
  os fluxos atuais, incluindo codigo de campanha.
- O Cloud Run e o unico processo que recebe `DATABASE_URL` e `OPENAI_API_KEY`.
- A API mantem seus contratos HTTP atuais. A troca para Postgres fica isolada
  na camada de persistencia.
- O banco SQLite local sera importado uma vez de forma idempotente, preservando
  IDs e relacionamentos.

## Topologia

```text
Browser
  -> Vercel (Vue/Vite)
  -> Cloud Run (Flask, regras de negocio e OpenAI)
  -> Supabase (PostgreSQL)

GitHub
  -> Vercel (deploy do frontend)
  -> GitHub Actions -> Artifact Registry -> Cloud Run (deploy da API)
```

O frontend recebe somente `VITE_API_BASE_URL`. Em producao, ela aponta para a
URL publica da API no Cloud Run. `OPENAI_API_KEY`, `DATABASE_URL` e demais
segredos nao sao compilados pelo Vite nem expostos ao navegador.

## Persistencia

### Schema

O PostgreSQL reproduz o schema atual do SQLite para estas entidades:

- `subjects`, `exercises`, `flow_blocks`, `test_examples` e
  `rubric_candidates`;
- `evaluator_batches`, `evaluator_batch_exercises`, `evaluator_sessions`,
  `evaluator_reviews` e `evaluator_block_reviews`.

Campos que hoje guardam JSON em texto passam a usar `jsonb`. Identificadores
continuam sendo textos UUID hexadecimais para preservar as URLs e os snapshots
existentes. As chaves estrangeiras e exclusoes em cascata serao mantidas.

### Camada de armazenamento

As rotas Flask dependem de uma interface de armazenamento, nao de chamadas
SQLite. Havera implementacoes para SQLite (testes e desenvolvimento local) e
PostgreSQL (Supabase e producao), com os mesmos metodos publicos do
`ExerciseStore` atual.

`DATABASE_URL` seleciona a implementacao PostgreSQL. Sem ela, o modo local
continua usando `DATABASE_PATH` e SQLite. Isso permite transicao incremental e
testes sem conexao externa.

### Migracao de dados

Um comando explicito recebe o caminho do SQLite e `DATABASE_URL`, cria o schema
Postgres e importa os registros em ordem de dependencia. Ele usa insercoes com
conflito por chave primaria para que novas execucoes atualizem ou ignorem os
mesmos IDs, sem duplicar informacoes.

Ao finalizar, o comando mostra as contagens de cada tabela na origem e no
destino. Qualquer divergencia, referencia ausente ou JSON invalido encerra o
comando com erro e nao promove a API para producao.

## Seguranca

- O Supabase sera acessado por conexao Postgres a partir do Cloud Run. A Data
  API nao sera uma dependencia do frontend.
- As tabelas permanecem com RLS ativado como defesa adicional e sem grants para
  `anon` ou `authenticated`, pois o navegador nao deve consulta-las.
- CORS deixa de aceitar `*`. `ALLOWED_ORIGINS` define a URL de producao da
  Vercel, URLs de preview permitidas quando necessario e `localhost` para
  desenvolvimento.
- A API deve validar origem e preflight para `GET`, `POST`, `PUT`, `DELETE` e
  `OPTIONS` somente nos dominos permitidos.
- Secrets ficam no Secret Manager/Cloud Run: `OPENAI_API_KEY`, `DATABASE_URL`
  e qualquer configuracao privada. Nenhuma chave de servico do Supabase entra
  no frontend.

O codigo de campanha continua sendo o mecanismo de acesso do avaliador. Esta
decisao preserva o produto atual, mas nao substitui uma futura camada de login
e autorizacao para administradores.

## Cloud Run

O backend recebe um `Dockerfile` e inicia com Gunicorn. O processo deve escutar
em `0.0.0.0:$PORT`, conforme o contrato do Cloud Run. `GET /health` continua
sem autenticacao para verificacao da plataforma e deve confirmar que a API
responde, sem vazar configuracoes.

Configuracoes de ambiente:

| Variavel | Uso |
| --- | --- |
| `DATABASE_URL` | String de conexao do Postgres/Supabase para a API. |
| `OPENAI_API_KEY` | Chave usada apenas por operacoes de IA no backend. |
| `ALLOWED_ORIGINS` | Lista separada por virgula de origens web permitidas. |
| `PUBLIC_BASE_URL` | URL publica do frontend, usada em links gerados. |
| `FLASK_ENV` | Indicacao explicita de desenvolvimento ou producao. |

## Vercel

O projeto Vercel usa `frontend` como raiz, framework Vite e comando `npm run
build`. A variavel publica `VITE_API_BASE_URL` aponta para o Cloud Run. Ela e a
unica variavel necessaria para o frontend nesta fase.

O repositorio GitHub dispara previews para branches e producao para a branch
configurada como producao, normalmente `main`. Cada ambiente possui sua propria
URL de API, se necessario.

## CI/CD

Uma workflow GitHub Actions executa os testes Python e Vue, o build do frontend
e, apenas na branch de producao, cria a imagem do backend, publica-a no Artifact
Registry e atualiza o Cloud Run. A autenticacao GitHub -> Google Cloud usa
Workload Identity Federation/OIDC, sem JSON de conta de servico armazenado como
segredo no GitHub.

A migracao de dados nao roda na pipeline. Ela e um comando manual, auditavel e
executado antes de apontar o Cloud Run de producao ao novo banco.

## Tratamento de falhas

- Se `DATABASE_URL` estiver ausente em producao, a API falha na inicializacao
  com mensagem operacional clara, sem incluir a URL ou senha.
- Erros de Postgres sao registrados no Cloud Run e retornam resposta generica
  ao cliente.
- A importacao preserva o SQLite original; nenhuma operacao modifica a origem.
- O deploy de frontend ou backend pode voltar para uma revisao anterior pela
  Vercel ou pelo Cloud Run.

## Criterios de aceite

1. A suite backend executa contra SQLite e PostgreSQL.
2. A importacao do banco local preserva as contagens e IDs de todas as tabelas.
3. O container responde `GET /health` usando `PORT` configuravel.
4. O frontend de producao usa somente `VITE_API_BASE_URL` para falar com a API.
5. Origens fora de `ALLOWED_ORIGINS` nao recebem permissao CORS.
6. Nenhum segredo aparece no bundle do frontend, Git ou respostas da API.
7. O pipeline valida testes antes de publicar uma nova revisao Cloud Run.
8. Em producao, funcionam: criar exercicio, gerar IA, importar lote, criar
   campanha, retomar avaliacao por codigo e exportar CSV.
