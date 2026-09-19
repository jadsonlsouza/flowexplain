import importlib
from pathlib import Path


def test_dockerfile_starts_gunicorn_on_cloud_run_port():
    dockerfile = Path("backend/Dockerfile").read_text()

    assert "gunicorn" in dockerfile
    assert "0.0.0.0:${PORT:-8080}" in dockerfile
    assert "flow_live.wsgi:app" in dockerfile


def test_gunicorn_wsgi_target_is_importable():
    module = importlib.import_module("flow_live.wsgi")

    assert module.app is not None


def test_workflow_uses_oidc_and_verifies_both_apps():
    workflow = Path(".github/workflows/verify-and-deploy.yml").read_text()

    assert "id-token: write" in workflow
    assert "google-github-actions/auth@v3" in workflow
    assert "PYTHONPATH=backend python -m pytest backend/tests -q" in workflow
    assert "npm ci" in workflow
    assert "--service-account ${{ vars.CLOUD_RUN_RUNTIME_SERVICE_ACCOUNT }}" in workflow
    assert "AUTHORING_ADMIN_KEY=authoring-admin-key:latest" in workflow
    assert "GOOGLE_CREDENTIALS" not in workflow
    assert "service_account_key" not in workflow
