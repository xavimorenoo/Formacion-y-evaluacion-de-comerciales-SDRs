"""Reproducible public contract export, without loading credentials or infrastructure."""

import json
from pathlib import Path

from app.bootstrap.application import create_app
from app.bootstrap.settings import Settings


def main() -> None:
    output = Path(__file__).resolve().parents[3] / ".cache" / "openapi.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    app = create_app(Settings(_env_file=None, infrastructure_enabled=False))
    output.write_text(json.dumps(app.openapi(), ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
