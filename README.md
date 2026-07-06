# Fluxograma Live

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

## Frontend

```bash
cd frontend
npm install
npm run dev
```

Frontend: `http://localhost:5173`

## Testes

```bash
PYTHONPATH=backend python -m pytest backend/tests -q
cd frontend && npm test -- --run && npm run build
```

## Fluxo De Uso

1. Abra o frontend.
2. Clique em Criar exercicio.
3. Informe assunto, enunciado e gabarito.
4. Gere o rascunho com IA.
5. Revise e aprove.
6. Volte ao catalogo.
7. Abra o exercicio.
8. Digite uma solucao Python.
9. Rode exemplos, peca dicas e faca verificacao final.
