from flask_cors import CORS


def parse_allowed_origins(value: str | None) -> tuple[str, ...]:
    return tuple(
        origin.strip().rstrip("/")
        for origin in (value or "").split(",")
        if origin.strip()
    )


def configure_cors(app, origins: tuple[str, ...]) -> None:
    CORS(
        app,
        resources={r"/api/*": {"origins": list(origins)}},
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type"],
    )
