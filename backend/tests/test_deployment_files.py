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
