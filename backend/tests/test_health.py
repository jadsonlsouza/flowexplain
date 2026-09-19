import pytest

from flow_live.app import create_app
from flow_live.cors import parse_allowed_origins


def test_parse_allowed_origins_normalizes_csv_values():
    assert parse_allowed_origins(
        " https://flowexplain.vercel.app/ , http://localhost:5173 ,, "
    ) == ("https://flowexplain.vercel.app", "http://localhost:5173")


def test_health_returns_ok_without_configuration_details():
    app = create_app(
        {
            "TESTING": True,
            "ALLOWED_ORIGINS": "https://flowexplain.vercel.app",
            "PUBLIC_BASE_URL": "https://flowexplain.vercel.app",
        }
    )
    client = app.test_client()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok"}
    assert response.get_data(as_text=True) == '{"status":"ok"}\n'


def test_preflight_allows_configured_vercel_origin():
    app = create_app(
        {"TESTING": True, "ALLOWED_ORIGINS": "https://flowexplain.vercel.app"}
    )
    client = app.test_client()

    response = client.open(
        "/api/subjects",
        method="OPTIONS",
        headers={
            "Origin": "https://flowexplain.vercel.app",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "content-type, x-authoring-access-code, x-authoring-admin-key",
        },
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == "https://flowexplain.vercel.app"
    allowed_headers = response.headers["Access-Control-Allow-Headers"].lower()
    assert "content-type" in allowed_headers
    assert "x-authoring-access-code" in allowed_headers
    assert "x-authoring-admin-key" in allowed_headers


def test_preflight_does_not_allow_unknown_origin():
    app = create_app(
        {"TESTING": True, "ALLOWED_ORIGINS": "https://flowexplain.vercel.app"}
    )
    client = app.test_client()

    response = client.open(
        "/api/subjects",
        method="OPTIONS",
        headers={"Origin": "https://attacker.example"},
    )

    assert "Access-Control-Allow-Origin" not in response.headers


def test_production_requires_database_url(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)

    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        create_app(
            {
                "FLASK_ENV": "production",
                "ALLOWED_ORIGINS": "https://flowexplain.vercel.app",
            }
        )


def test_production_requires_allowed_origins(monkeypatch):
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)

    with pytest.raises(RuntimeError, match="ALLOWED_ORIGINS"):
        create_app(
            {
                "FLASK_ENV": "production",
                "DATABASE_URL": "postgresql://example.invalid/flowexplain",
                "ALLOWED_ORIGINS": "",
            }
        )


def test_production_rejects_wildcard_allowed_origins():
    with pytest.raises(RuntimeError, match="wildcard"):
        create_app(
            {
                "FLASK_ENV": "production",
                "DATABASE_URL": "postgresql://example.invalid/flowexplain",
                "ALLOWED_ORIGINS": "*",
            }
        )


@pytest.mark.parametrize(
    "allowed_origins",
    ["flowexplain.vercel.app", "ftp://flowexplain.vercel.app", "https://flowexplain.vercel.app/path"],
)
def test_production_rejects_malformed_allowed_origins(allowed_origins):
    with pytest.raises(RuntimeError, match=r"valid HTTP\(S\) origin"):
        create_app(
            {
                "FLASK_ENV": "production",
                "DATABASE_URL": "postgresql://example.invalid/flowexplain",
                "ALLOWED_ORIGINS": allowed_origins,
            }
        )
