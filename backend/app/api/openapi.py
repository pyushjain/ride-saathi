"""Contract-first documentation; route and payload parity is verified by tests."""

from pathlib import Path

import yaml

CONTRACT_PATH = Path(__file__).resolve().parents[1] / "contracts" / "openapi.yaml"


def register_openapi(app):
    def openapi():
        if app.openapi_schema is None:
            app.openapi_schema = yaml.safe_load(CONTRACT_PATH.read_text())
        return app.openapi_schema

    app.openapi = openapi
