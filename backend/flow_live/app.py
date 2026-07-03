import os
from pathlib import Path

from flask import Flask, jsonify

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover
    load_dotenv = None

try:
    from flask_cors import CORS
except ImportError:  # pragma: no cover
    CORS = None


def create_app(test_config=None):
    if load_dotenv is not None:
        load_dotenv()

    app = Flask(__name__)
    if CORS is not None:
        CORS(app)

    default_db = Path(__file__).resolve().parent.parent / "data" / "fluxograma_live.sqlite"
    app.config.from_mapping(
        DATABASE_PATH=os.getenv("DATABASE_PATH", str(default_db)),
        PUBLIC_BASE_URL=os.getenv("PUBLIC_BASE_URL", "http://localhost:5173"),
        GENERATOR=None,
        ASSISTANT=None,
    )
    if test_config:
        app.config.update(test_config)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    return app


app = create_app()


if __name__ == "__main__":
    app.run(port=4000, host="0.0.0.0", debug=True)
