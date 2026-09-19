from urllib.parse import urlsplit

from flask_cors import CORS


def parse_allowed_origins(value: str | None) -> tuple[str, ...]:
    return tuple(
        origin.strip().rstrip("/")
        for origin in (value or "").split(",")
        if origin.strip()
    )


def is_valid_http_origin(origin: str) -> bool:
    try:
        parsed = urlsplit(origin)
        _ = parsed.port
    except ValueError:
        return False

    return (
        parsed.scheme in {"http", "https"}
        and parsed.hostname is not None
        and not parsed.path
        and not parsed.query
        and not parsed.fragment
        and not parsed.username
        and not parsed.password
    )


def configure_cors(app, origins: tuple[str, ...]) -> None:
    CORS(
        app,
        resources={r"/api/*": {"origins": list(origins)}},
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-Authoring-Admin-Key",
            "X-Authoring-Access-Code",
        ],
    )
