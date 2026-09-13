# Production Architecture Migration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Execute Fluxograma Live with Vue on Vercel, Flask on Cloud Run and persistent PostgreSQL on Supabase, while importing the current SQLite data without duplication.

**Architecture:** Keep the Flask API as the only application client of the database and OpenAI. Introduce a storage factory that selects SQLite for local/tests and a compatible PostgreSQL store for Cloud Run using `DATABASE_URL`; move deployment-specific behavior to environment configuration, Docker and GitHub Actions.

**Tech Stack:** Vue 3, Vite, Flask, Gunicorn, psycopg 3, PostgreSQL/Supabase, Docker, Google Cloud Run, Artifact Registry, GitHub Actions, Vercel.

**Spec:** `docs/superpowers/specs/2026-09-13-production-architecture-migration-design.md`

## Global Constraints

- The browser communicates only with the Flask API; it does not receive a Supabase secret or direct database access.
- `OPENAI_API_KEY` and `DATABASE_URL` remain server-only secrets.
- Preserve every existing public Flask endpoint and evaluator campaign-code behavior.
- PostgreSQL stores canonical JSON fields as `jsonb` and preserves existing text IDs.
- SQLite remains available for local development and existing unit tests when `DATABASE_URL` is unset.
- `ALLOWED_ORIGINS` is the only production CORS allowlist; do not return `Access-Control-Allow-Origin: *`.
- SQLite-to-Postgres import is explicit, idempotent and read-only against the source database.
- Cloud Run listens on `0.0.0.0:$PORT` and exposes `GET /health`.
- Deployment workflow runs tests before deploying and authenticates with GitHub OIDC/Workload Identity Federation, not a stored Google service-account key.

---

## File Structure

| File | Responsibility |
| --- | --- |
| `backend/flow_live/storage.py` | Preserve the SQLite `ExerciseStore` implementation for local/test use and share serialization helpers. |
| `backend/flow_live/postgres_storage.py` | Implement the `ExerciseStore` public API against PostgreSQL with JSONB persistence and transactions. |
| `backend/flow_live/store_factory.py` | Select a SQLite or PostgreSQL store from `DATABASE_URL` and `DATABASE_PATH`. |
| `backend/flow_live/cors.py` | Parse origins and configure strict CORS policy. |
| `backend/scripts/migrate_sqlite_to_postgres.py` | Create schema, copy all records idempotently, validate table counts and report results. |
| `backend/wsgi.py` | Gunicorn entrypoint which constructs the Flask app. |
| `backend/Dockerfile` | Production Python image and Cloud Run process definition. |
| `.dockerignore` | Prevent local virtualenvs, databases and test caches entering the image. |
| `.github/workflows/verify-and-deploy.yml` | Test both apps and deploy the backend from `main` using OIDC. |
| `backend/tests/test_deployment_files.py` | Statically verify the container and CI/CD security contract. |
| `frontend/.env.example` | Documents the only frontend runtime build variable. |
| `README.md` | Local, migration and provider configuration runbook. |

## Task 1: Add a PostgreSQL Store and Store Factory

**Files:**
- Modify: `requirements.txt`
- Modify: `backend/flow_live/storage.py`
- Create: `backend/flow_live/postgres_storage.py`
- Create: `backend/flow_live/store_factory.py`
- Modify: `backend/flow_live/app.py`
- Create: `backend/tests/test_postgres_storage.py`
- Modify: `backend/tests/test_api.py`

**Interfaces:**
- Consumes: existing SQLite `ExerciseStore` methods from `backend/flow_live/storage.py`.
- Produces: `create_store(database_url: str | None, database_path: str) -> ExerciseStoreProtocol`.
- Produces: `PostgresExerciseStore(database_url: str)` with the same public methods as `ExerciseStore`, including `create_draft`, `update_draft`, `approve_exercise`, `get_exercise`, evaluator session methods and CSV export methods.

- [ ] **Step 1: Write storage-selection tests before code**

```python
from flow_live.store_factory import create_store
from flow_live.storage import ExerciseStore


def test_create_store_uses_sqlite_without_database_url(tmp_path):
    store = create_store(None, str(tmp_path / "local.sqlite"))
    assert isinstance(store, ExerciseStore)


def test_create_store_uses_postgres_when_database_url_is_set(monkeypatch):
    created = object()
    monkeypatch.setattr("flow_live.store_factory.PostgresExerciseStore", lambda url: created)
    assert create_store("postgresql://example", "unused.sqlite") is created
```

- [ ] **Step 2: Run the focused factory test and confirm it fails**

Run: `PYTHONPATH=backend pytest backend/tests/test_postgres_storage.py -q`

Expected: FAIL because `flow_live.store_factory` does not exist.

- [ ] **Step 3: Add production dependencies with pinned compatible floors**

Add these lines to `requirements.txt`:

```text
psycopg[binary]>=3.2.0
gunicorn>=23.0.0
```

Keep existing Flask, OpenAI and test dependencies unchanged.

- [ ] **Step 4: Define the store-selection boundary**

Create `backend/flow_live/store_factory.py`:

```python
from .postgres_storage import PostgresExerciseStore
from .storage import ExerciseStore


def create_store(database_url: str | None, database_path: str):
    if database_url:
        return PostgresExerciseStore(database_url)
    return ExerciseStore(database_path)
```

Use `create_store(app.config.get("DATABASE_URL"), app.config["DATABASE_PATH"])` in `create_app` instead of constructing `ExerciseStore` directly.

- [ ] **Step 5: Implement the PostgreSQL schema and transaction adapter**

Create `PostgresExerciseStore` in `backend/flow_live/postgres_storage.py`. Use `psycopg.connect(database_url, row_factory=dict_row)` and create tables with `jsonb` for `generation_payload_json`, `terminal_explanation_json`, `rubric_json`, `explanation_json`, `blocks_json` and `snapshot_json`.

Keep IDs as `text`, preserve foreign keys with `on delete cascade`, and add the existing uniqueness constraints:

```sql
create table if not exists evaluator_sessions (
    id text primary key,
    batch_id text not null references evaluator_batches(id) on delete cascade,
    reviewer_name text not null,
    reviewer_name_key text not null,
    status text not null check(status in ('active', 'completed')),
    created_at text not null,
    updated_at text not null,
    unique (batch_id, reviewer_name_key)
);
```

Use `psycopg.types.json.Jsonb(value)` when writing Python dictionaries/lists. Decode JSONB values only when serializers need Python values. Do not use string interpolation for SQL values; use `%s` placeholders and parameter tuples.

- [ ] **Step 6: Preserve the existing store contract**

Port every public `ExerciseStore` method, preserving returned field names and exceptions. Reuse pure helpers from `storage.py` (`serialize_exercise`, `serialize_exercise_snapshot`, `evaluator_review_blocks`, `clean_evaluator_name`, `validate_exercise_ids`, `utc_now`) rather than duplicating business rules.

For replace operations, wrap delete-and-insert child rows in one `with connection.transaction():` block. The equivalent rollback property is required:

```python
with self.connect() as connection:
    with connection.transaction():
        self._replace_block_rows(connection, exercise_id, blocks)
        connection.execute(
            "update exercises set generation_payload_json = %s where id = %s",
            (Jsonb(generation_payload), exercise_id),
        )
```

- [ ] **Step 7: Add behavior-parity tests against PostgreSQL**

Use `POSTGRES_TEST_DATABASE_URL` and skip only when it is absent locally:

```python
POSTGRES_URL = os.getenv("POSTGRES_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not POSTGRES_URL, reason="PostgreSQL test database is not configured")


@pytest.fixture()
def store():
    instance = PostgresExerciseStore(POSTGRES_URL)
    with instance.connect() as connection:
        connection.execute(
            "truncate evaluator_block_reviews, evaluator_reviews, evaluator_sessions, "
            "evaluator_batch_exercises, evaluator_batches, rubric_candidates, "
            "test_examples, flow_blocks, exercises, subjects cascade"
        )
        connection.commit()
    yield instance
    with instance.connect() as connection:
        connection.execute(
            "truncate evaluator_block_reviews, evaluator_reviews, evaluator_sessions, "
            "evaluator_batch_exercises, evaluator_batches, rubric_candidates, "
            "test_examples, flow_blocks, exercises, subjects cascade"
        )
        connection.commit()
```

Cover at minimum: draft -> approval -> subject listing, block replacement rollback, evaluator batch deletion isolation, same-reviewer session resumption and all-batch CSV export. Reuse payload fixtures from `test_storage.py`.

- [ ] **Step 8: Run local SQLite tests and PostgreSQL tests**

Run: `PYTHONPATH=backend pytest backend/tests/test_storage.py backend/tests/test_api.py -q`

Expected: PASS using SQLite.

Run: `POSTGRES_TEST_DATABASE_URL="$POSTGRES_TEST_DATABASE_URL" PYTHONPATH=backend pytest backend/tests/test_postgres_storage.py -q`

Expected: PASS against a PostgreSQL database.

- [ ] **Step 9: Commit the storage boundary**

```bash
git add requirements.txt backend/flow_live/storage.py backend/flow_live/postgres_storage.py backend/flow_live/store_factory.py backend/flow_live/app.py backend/tests/test_postgres_storage.py backend/tests/test_api.py
git commit -m "feat: add PostgreSQL storage backend"
```

## Task 2: Implement Idempotent SQLite-to-Postgres Import

**Files:**
- Create: `backend/scripts/migrate_sqlite_to_postgres.py`
- Create: `backend/tests/test_sqlite_postgres_migration.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: a SQLite source path and PostgreSQL `DATABASE_URL`.
- Produces: `migrate(sqlite_path: Path, database_url: str) -> dict[str, tuple[int, int]]` where each tuple is `(sqlite_count, postgres_count)`.
- Produces: CLI `PYTHONPATH=backend python backend/scripts/migrate_sqlite_to_postgres.py --sqlite-path backend/data/fluxograma_live.sqlite` which reads `DATABASE_URL`.

- [ ] **Step 1: Write a migration fixture and failing test**

```python
def test_migrate_copies_every_table_and_is_idempotent(tmp_path, postgres_url):
    source = tmp_path / "source.sqlite"
    sqlite_store = ExerciseStore(source)
    exercise_id = sqlite_store.create_draft(sample_payload())
    sqlite_store.approve_exercise(exercise_id)
    batch = sqlite_store.create_evaluator_batch("Turma A", [exercise_id])
    sqlite_store.open_evaluator_session(batch["accessCode"], "Ada")

    first = migrate(source, postgres_url)
    second = migrate(source, postgres_url)

    assert first == second
    assert first["exercises"] == (1, 1)
    assert first["evaluator_batches"] == (1, 1)
```

- [ ] **Step 2: Run the focused test and confirm it fails**

Run: `POSTGRES_TEST_DATABASE_URL="$POSTGRES_TEST_DATABASE_URL" PYTHONPATH=backend pytest backend/tests/test_sqlite_postgres_migration.py -q`

Expected: FAIL because the migration module does not exist.

- [ ] **Step 3: Copy source tables in dependency order**

Create `migrate_sqlite_to_postgres.py`. Open SQLite with `sqlite3.Row`, create the PostgreSQL schema through `PostgresExerciseStore`, then copy in this order:

```python
TABLES = (
    "subjects",
    "exercises",
    "flow_blocks",
    "test_examples",
    "rubric_candidates",
    "evaluator_batches",
    "evaluator_batch_exercises",
    "evaluator_sessions",
    "evaluator_reviews",
    "evaluator_block_reviews",
)
```

For each row, parse JSON text from SQLite for every JSONB destination column and bind it as `Jsonb`. Use `insert ... on conflict (...) do update set ...` with the table primary key (or composite key) so reruns retain the same logical record rather than create a duplicate.

- [ ] **Step 4: Validate source and destination counts**

After all transactions commit, calculate `select count(*)` for every table in both databases. Return a dictionary in table order. Raise `MigrationError` if any counts differ:

```python
if source_count != target_count:
    raise MigrationError(f"{table}: SQLite={source_count}, PostgreSQL={target_count}")
```

The CLI prints one line per table only after validation passes, for example `exercises: 12 -> 12`.

- [ ] **Step 5: Add invalid-source protection tests**

Add a test with malformed JSON in `flow_blocks.rubric_json`; assert `MigrationError` identifies the table and source row. Add a test that verifies the source SQLite file contents and count are unchanged after migration failure.

- [ ] **Step 6: Run the migration test suite**

Run: `POSTGRES_TEST_DATABASE_URL="$POSTGRES_TEST_DATABASE_URL" PYTHONPATH=backend pytest backend/tests/test_sqlite_postgres_migration.py -q`

Expected: PASS for copy, idempotence, count validation and source preservation.

- [ ] **Step 7: Document the explicit operator command**

Add to `README.md`:

```bash
export DATABASE_URL='postgresql://...'
PYTHONPATH=backend python backend/scripts/migrate_sqlite_to_postgres.py \
  --sqlite-path backend/data/fluxograma_live.sqlite
```

State that it is run manually before production cutover and never by CI/CD.

- [ ] **Step 8: Commit the migration utility**

```bash
git add backend/scripts/migrate_sqlite_to_postgres.py backend/tests/test_sqlite_postgres_migration.py README.md
git commit -m "feat: add idempotent SQLite data migration"
```

## Task 3: Make Flask Configuration and CORS Production-Safe

**Files:**
- Create: `backend/flow_live/cors.py`
- Modify: `backend/flow_live/app.py`
- Modify: `backend/tests/test_health.py`
- Modify: `backend/tests/test_api.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: `ALLOWED_ORIGINS`, `DATABASE_URL`, `DATABASE_PATH`, `PUBLIC_BASE_URL` and `FLASK_ENV` environment values.
- Produces: `parse_allowed_origins(value: str | None) -> tuple[str, ...]`.
- Produces: `configure_cors(app: Flask, origins: tuple[str, ...]) -> None`.

- [ ] **Step 1: Write strict CORS tests**

```python
def test_preflight_allows_configured_vercel_origin(tmp_path):
    app = create_app({"TESTING": True, "ALLOWED_ORIGINS": "https://flowexplain.vercel.app"})
    response = app.test_client().open(
        "/api/subjects", method="OPTIONS",
        headers={"Origin": "https://flowexplain.vercel.app", "Access-Control-Request-Method": "GET"},
    )
    assert response.headers["Access-Control-Allow-Origin"] == "https://flowexplain.vercel.app"


def test_preflight_does_not_allow_unknown_origin(tmp_path):
    app = create_app({"TESTING": True, "ALLOWED_ORIGINS": "https://flowexplain.vercel.app"})
    response = app.test_client().open("/api/subjects", method="OPTIONS", headers={"Origin": "https://attacker.example"})
    assert "Access-Control-Allow-Origin" not in response.headers
```

- [ ] **Step 2: Run the focused tests and confirm they fail**

Run: `PYTHONPATH=backend pytest backend/tests/test_health.py backend/tests/test_api.py -k cors -q`

Expected: FAIL because the current app returns `*`.

- [ ] **Step 3: Implement origin parsing and Flask CORS configuration**

Create `backend/flow_live/cors.py`:

```python
from flask_cors import CORS


def parse_allowed_origins(value: str | None) -> tuple[str, ...]:
    return tuple(origin.strip().rstrip("/") for origin in (value or "").split(",") if origin.strip())


def configure_cors(app, origins: tuple[str, ...]) -> None:
    CORS(
        app,
        resources={r"/api/*": {"origins": list(origins)}},
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
```

Remove the `after_request` handler that injects wildcard CORS headers. Add `ALLOWED_ORIGINS` to `app.config`, defaulting locally to `http://localhost:5173`. In `FLASK_ENV=production`, reject startup when `DATABASE_URL` or `ALLOWED_ORIGINS` are missing.

- [ ] **Step 4: Add configuration failure tests**

```python
def test_production_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app({"FLASK_ENV": "production", "ALLOWED_ORIGINS": "https://flowexplain.vercel.app"})
```

Also assert that `GET /health` still returns exactly `{"status": "ok"}` and does not expose configured origins, URL or secrets.

- [ ] **Step 5: Run API test coverage**

Run: `PYTHONPATH=backend pytest backend/tests/test_health.py backend/tests/test_api.py -q`

Expected: PASS, including allowed, denied and DELETE preflight cases.

- [ ] **Step 6: Document runtime environment variables**

Add a README table for `DATABASE_URL`, `OPENAI_API_KEY`, `ALLOWED_ORIGINS`, `PUBLIC_BASE_URL`, `FLASK_ENV` and `PORT`, explicitly labeling the first two as server-only.

- [ ] **Step 7: Commit the runtime security configuration**

```bash
git add backend/flow_live/cors.py backend/flow_live/app.py backend/tests/test_health.py backend/tests/test_api.py README.md
git commit -m "feat: restrict API CORS by configured origins"
```

## Task 4: Containerize Flask for Cloud Run

**Files:**
- Create: `backend/wsgi.py`
- Create: `backend/Dockerfile`
- Create: `.dockerignore`
- Create: `backend/tests/test_deployment_files.py`
- Modify: `README.md`

**Interfaces:**
- Consumes: Cloud Run `PORT`, Flask application factory and production environment variables.
- Produces: Gunicorn target `flow_live.wsgi:app` and a container exposing port 8080 by default.

- [ ] **Step 1: Write container-contract tests**

```python
def test_dockerfile_starts_gunicorn_on_cloud_run_port():
    dockerfile = Path("backend/Dockerfile").read_text()
    assert "gunicorn" in dockerfile
    assert "0.0.0.0:${PORT:-8080}" in dockerfile
    assert "flow_live.wsgi:app" in dockerfile
```

- [ ] **Step 2: Run the test and confirm it fails**

Run: `PYTHONPATH=backend pytest backend/tests/test_container_contract.py -q`

Expected: FAIL because no Dockerfile exists.

- [ ] **Step 3: Add the WSGI entrypoint**

Create `backend/wsgi.py`:

```python
from flow_live.app import create_app

app = create_app()
```

- [ ] **Step 4: Add the production image**

Create `backend/Dockerfile`:

```dockerfile
FROM python:3.13-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend
COPY requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend ./backend
EXPOSE 8080
CMD ["/bin/sh", "-c", "gunicorn --bind 0.0.0.0:${PORT:-8080} --workers 2 --threads 4 flow_live.wsgi:app"]
```

Create root `.dockerignore` with `.venv`, `__pycache__`, `.pytest_cache`, `backend/data`, `backend/tests`, `.env` and `*.sqlite`.

- [ ] **Step 5: Build and run the image locally**

Run:

```bash
docker build -f backend/Dockerfile -t fluxograma-live-api .
docker run --rm -e PORT=8080 -e FLASK_ENV=development -p 8080:8080 fluxograma-live-api
```

In a second terminal run: `curl -fsS http://127.0.0.1:8080/health`

Expected: `{"status":"ok"}`.

- [ ] **Step 6: Document Cloud Run local validation**

Add the preceding build, run and health-check commands to `README.md`, including the production requirement to provide secrets at deployment instead of baking them into the image.

- [ ] **Step 7: Commit the Cloud Run container contract**

```bash
git add backend/wsgi.py backend/Dockerfile .dockerignore backend/tests/test_deployment_files.py README.md
git commit -m "feat: containerize Flask API for Cloud Run"
```

## Task 5: Configure the Vercel Frontend Boundary

**Files:**
- Create: `frontend/.env.example`
- Modify: `frontend/src/api/client.js`
- Modify: `frontend/src/tests/api-client.test.js`
- Modify: `README.md`

**Interfaces:**
- Consumes: `VITE_API_BASE_URL` at Vite build time.
- Produces: `ApiClient` requests against the configured Cloud Run URL or the existing local fallback.

- [ ] **Step 1: Add client URL tests**

```javascript
it('uses the Cloud Run URL supplied at build time', () => {
  const client = new ApiClient('https://fluxograma-api-abc-uc.a.run.app/')
  expect(client.baseUrl).toBe('https://fluxograma-api-abc-uc.a.run.app')
})

it('does not contain a Supabase URL or service key configuration', () => {
  const source = readFileSync(new URL('../api/client.js', import.meta.url), 'utf8')
  expect(source).not.toContain('SUPABASE_SERVICE_ROLE')
  expect(source).not.toContain('createClient(')
})
```

- [ ] **Step 2: Run the focused test and confirm it fails if security regression exists**

Run: `cd frontend && npm test -- --run src/tests/api-client.test.js`

Expected: PASS after the security assertion is added; the existing URL normalization behavior remains covered.

- [ ] **Step 3: Document the frontend environment contract**

Create `frontend/.env.example`:

```text
# Local development default is http://localhost:4000 when this variable is omitted.
VITE_API_BASE_URL=https://your-cloud-run-service.a.run.app
```

Do not add `OPENAI_API_KEY`, `DATABASE_URL`, Supabase publishable keys or service keys to this file.

- [ ] **Step 4: Keep the local fallback explicit and testable**

Retain this constructor contract in `frontend/src/api/client.js`:

```javascript
constructor(baseUrl = import.meta.env.VITE_API_BASE_URL || 'http://localhost:4000') {
  this.baseUrl = baseUrl.replace(/\/$/, '')
}
```

No API route path or response contract changes in the frontend are part of this task.

- [ ] **Step 5: Build the production bundle and inspect it**

Run: `cd frontend && npm test -- --run && npm run build`

Run: `rg -n "OPENAI_API_KEY|DATABASE_URL|service_role" frontend/dist`

Expected: tests/build PASS; search returns no matches.

- [ ] **Step 6: Document Vercel setup**

Add to README: import `jads0n/flowexplain` in Vercel; configure `frontend` as Root Directory; choose Vite; set `VITE_API_BASE_URL` to the production Cloud Run URL for Production and its appropriate URL for Preview. State that a push to production branch creates the production deployment.

- [ ] **Step 7: Commit the Vercel boundary**

```bash
git add frontend/.env.example frontend/src/api/client.js frontend/src/tests/api-client.test.js README.md
git commit -m "docs: configure Vercel API environment"
```

## Task 6: Add GitHub Verification and Cloud Run Deployment Workflow

**Files:**
- Create: `.github/workflows/verify-and-deploy.yml`
- Modify: `backend/tests/test_deployment_files.py`
- Modify: `README.md`

**Interfaces:**
- Consumes GitHub repository variables `GCP_PROJECT_ID`, `GCP_REGION`, `WIF_PROVIDER`, `CLOUD_RUN_SERVICE`, `CLOUD_RUN_SERVICE_ACCOUNT`, `ARTIFACT_REGISTRY_REPOSITORY`.
- Consumes Cloud Run Secret Manager secrets `openai-api-key` and `database-url`.
- Produces test validation for pull requests and production API deployment for pushes to `main`.

- [ ] **Step 1: Create the workflow validation job**

Create `.github/workflows/verify-and-deploy.yml` with this trigger and permissions:

```yaml
name: Verify and deploy API

on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read
  id-token: write
```

The `verify` job checks out code, installs Python 3.13 and Node 20, runs:

```yaml
- run: python -m pip install -r requirements.txt
- run: PYTHONPATH=backend python -m pytest backend/tests -q
- working-directory: frontend
  run: npm ci
- working-directory: frontend
  run: npm test -- --run
- working-directory: frontend
  run: npm run build
```

- [ ] **Step 2: Add a PostgreSQL service to the verification job**

Configure a PostgreSQL 16 service and expose its connection string:

```yaml
services:
  postgres:
    image: postgres:16
    env:
      POSTGRES_USER: fluxograma
      POSTGRES_PASSWORD: fluxograma
      POSTGRES_DB: fluxograma_test
    ports: ['5432:5432']
    options: >-
      --health-cmd "pg_isready -U fluxograma -d fluxograma_test"
      --health-interval 10s
      --health-timeout 5s
      --health-retries 5
```

Run PostgreSQL parity tests with:

```yaml
- run: POSTGRES_TEST_DATABASE_URL=postgresql://fluxograma:fluxograma@localhost:5432/fluxograma_test PYTHONPATH=backend pytest backend/tests/test_postgres_storage.py backend/tests/test_sqlite_postgres_migration.py -q
```

- [ ] **Step 3: Add the production-only deployment job**

Make `deploy` depend on `verify` and run only with:

```yaml
if: github.event_name == 'push' && github.ref == 'refs/heads/main'
```

Authenticate and deploy using exact action versions:

```yaml
- uses: google-github-actions/auth@v3
  with:
    workload_identity_provider: ${{ vars.WIF_PROVIDER }}
    service_account: ${{ vars.CLOUD_RUN_SERVICE_ACCOUNT }}
- uses: google-github-actions/setup-gcloud@v3
- run: gcloud auth configure-docker ${{ vars.GCP_REGION }}-docker.pkg.dev --quiet
- run: docker build -f backend/Dockerfile -t ${{ vars.GCP_REGION }}-docker.pkg.dev/${{ vars.GCP_PROJECT_ID }}/${{ vars.ARTIFACT_REGISTRY_REPOSITORY }}/fluxograma-live-api:${{ github.sha }} .
- run: docker push ${{ vars.GCP_REGION }}-docker.pkg.dev/${{ vars.GCP_PROJECT_ID }}/${{ vars.ARTIFACT_REGISTRY_REPOSITORY }}/fluxograma-live-api:${{ github.sha }}
- run: gcloud run deploy ${{ vars.CLOUD_RUN_SERVICE }} --image ${{ vars.GCP_REGION }}-docker.pkg.dev/${{ vars.GCP_PROJECT_ID }}/${{ vars.ARTIFACT_REGISTRY_REPOSITORY }}/fluxograma-live-api:${{ github.sha }} --region ${{ vars.GCP_REGION }} --platform managed --allow-unauthenticated --set-secrets OPENAI_API_KEY=openai-api-key:latest,DATABASE_URL=database-url:latest --set-env-vars FLASK_ENV=production,ALLOWED_ORIGINS=${{ vars.PRODUCTION_FRONTEND_ORIGIN }},PUBLIC_BASE_URL=${{ vars.PRODUCTION_FRONTEND_ORIGIN }}
```

- [ ] **Step 4: Add static workflow assertions**

Add this test to `backend/tests/test_deployment_files.py`:

```python
def test_workflow_uses_oidc_and_verifies_both_apps():
    workflow = Path(".github/workflows/verify-and-deploy.yml").read_text()
    assert "id-token: write" in workflow
    assert "google-github-actions/auth@v3" in workflow
    assert "PYTHONPATH=backend python -m pytest backend/tests -q" in workflow
    assert "npm ci" in workflow
    assert "GOOGLE_CREDENTIALS" not in workflow
    assert "service_account_key" not in workflow
```

- [ ] **Step 5: Write the one-time cloud setup runbook**

Add a README section listing these manual prerequisites in order:

1. Create Supabase project and obtain pooled Postgres `DATABASE_URL`.
2. Create Artifact Registry repository named by `ARTIFACT_REGISTRY_REPOSITORY`.
3. Create Cloud Run runtime service account with Secret Manager Secret Accessor.
4. Store `openai-api-key` and `database-url` in Secret Manager.
5. Configure GitHub OIDC workload identity provider with repository condition `assertion.repository == 'jads0n/flowexplain'`.
6. Grant the deployment service account Cloud Run Developer, Artifact Registry Writer and Service Account User.
7. Add the listed GitHub Actions repository variables.
8. Import SQLite data using Task 2's command.
9. Push/merge to `main`, inspect `/health`, then configure Vercel with the returned Cloud Run URL.

- [ ] **Step 6: Validate workflow and full test suite**

Run: `PYTHONPATH=backend python -m pytest backend/tests -q`

Run: `cd frontend && npm test -- --run && npm run build`

Run: `git diff --check`

Expected: all tests/build pass and no whitespace errors.

- [ ] **Step 7: Commit CI/CD setup**

```bash
git add .github/workflows/verify-and-deploy.yml README.md backend/tests/test_deployment_files.py
git commit -m "ci: deploy Flask API to Cloud Run"
```

## Task 7: Perform Production Cutover Verification

**Files:**
- Modify: `README.md`

**Interfaces:**
- Consumes deployed Supabase, Cloud Run and Vercel URLs plus existing local SQLite database.
- Produces a recorded, manual production acceptance result.

- [ ] **Step 1: Back up the SQLite source before migration**

Run:

```bash
mkdir -p backups
cp backend/data/fluxograma_live.sqlite backups/fluxograma_live-$(date +%Y%m%d-%H%M%S).sqlite
```

Expected: backup file exists and source database remains in place.

- [ ] **Step 2: Run and capture the idempotent migration report**

Run the Task 2 command twice against the production Supabase `DATABASE_URL`.

Expected: every reported `SQLite -> PostgreSQL` count is equal on both runs.

- [ ] **Step 3: Deploy Cloud Run from the verified main branch**

Merge the branch into `main`, confirm GitHub Actions `verify` then `deploy` both pass, export the returned service URL as `CLOUD_RUN_URL`, and request:

```bash
curl -fsS "$CLOUD_RUN_URL/health"
```

Expected: `{"status":"ok"}`.

- [ ] **Step 4: Connect and deploy the Vercel project**

Set `VITE_API_BASE_URL` in Vercel Production to the exact Cloud Run URL. Deploy the `frontend` root directory and open the production URL.

Expected: no request uses `localhost`; browser requests target the Cloud Run domain.

- [ ] **Step 5: Run the product acceptance sequence**

In the deployed UI: create an exercise, generate its flow with IA, approve it, import one CSV row, create an evaluator campaign, resume the evaluator with the same campaign code/name, submit general and block reviews, and download all evaluations CSV.

Expected: each action succeeds and persisted data remains visible after a browser reload.

- [ ] **Step 6: Verify browser and CORS security**

From the Vercel domain, make an API call and verify the response has that exact `Access-Control-Allow-Origin`. From a different origin, verify no allow-origin header is returned. Inspect the built Vercel asset and verify it contains neither `OPENAI_API_KEY` nor `DATABASE_URL`.

- [ ] **Step 7: Commit the cutover record**

Add the deployed production URLs and acceptance date to the README without secrets, then run:

```bash
git add README.md
git commit -m "docs: record production deployment verification"
```
