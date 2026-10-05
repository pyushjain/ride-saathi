from pathlib import Path

import yaml
from fastapi.openapi.utils import get_openapi
from jsonschema import Draft202012Validator, FormatChecker
from openapi_spec_validator import validate

from app.main import create_app
from tests.conftest import LOCATION, auth, bootstrap

CONTRACT = yaml.safe_load(
    (Path(__file__).parents[2] / "docs/api/ride-saathi-onboarding-openapi.yaml").read_text()
)


def validate_payload(name, payload):
    schema = {"$ref": "#/components/schemas/" + name, "components": CONTRACT["components"]}
    Draft202012Validator(schema, format_checker=FormatChecker()).validate(payload)


def test_openapi_and_route_parity():
    validate(CONTRACT)
    assert create_app().openapi() == CONTRACT
    expected = {
        (path, method.upper(), op["operationId"])
        for path, item in CONTRACT["paths"].items()
        for method, op in item.items()
        if method in ("get", "post", "put", "patch", "delete")
    }
    generated = get_openapi(title="Route check", version="1", routes=create_app().routes)
    actual = {
        (path, method.upper(), op["operationId"])
        for path, item in generated["paths"].items()
        for method, op in item.items()
        if method in ("get", "post", "put", "patch", "delete")
    }
    assert actual == expected
    for name, schema in CONTRACT["components"]["schemas"].items():
        for example in schema.get("examples", []):
            validate_payload(name, example)


def test_live_response_schemas(client):
    validate_payload("User", bootstrap(client).json())
    validate_payload(
        "SavedPlace", client.put("/v1/user/home", json=LOCATION, headers=auth()).json()
    )
    validate_payload(
        "SavedPlace",
        client.post(
            "/v1/user/saved-places", json={**LOCATION, "label": "Work"}, headers=auth()
        ).json(),
    )
    validate_payload("SavedPlaceList", client.get("/v1/user/saved-places", headers=auth()).json())
    validate_payload(
        "Onboarding",
        client.put(
            "/v1/user/onboarding", json={"onboarding_step": "completed"}, headers=auth()
        ).json(),
    )
    validate_payload(
        "AutocompleteResponse",
        client.get("/v1/places/autocomplete?q=Hyderabad&latitude=17.4&longitude=78.5", headers=auth()).json(),
    )
    validate_payload("ErrorResponse", client.get("/v1/user/home").json())
