import json
import re
from pathlib import Path

SCHEMA_PATH = (
    Path(__file__).resolve().parents[1]
    / "DOCS"
    / "schemas"
    / "dispatch-adapter-contract.schema.json"
)


def test_dispatch_adapter_contract_schema_is_valid_json_and_versioned():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert schema["oneOf"] == [
        {"$ref": "#/$defs/dispatchRequest"},
        {"$ref": "#/$defs/dispatchResult"},
    ]
    assert schema["$defs"]["dispatchRequest"]["properties"]["contract_version"] == {"const": 1}
    assert schema["$defs"]["dispatchResult"]["properties"]["contract_version"] == {"const": 1}


def test_dispatch_request_is_revision_pinned_and_rejects_unknown_fields():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    request = schema["$defs"]["dispatchRequest"]
    assert request["additionalProperties"] is False
    assert {
        "operation_id",
        "provider",
        "instance",
        "repository",
        "workflow_id",
        "event",
        "ref",
        "resolved_sha",
        "inputs",
    }.issubset(set(request["required"]))
    assert request["properties"]["resolved_sha"] == {"$ref": "#/$defs/gitObjectId"}


def test_result_separates_provider_acceptance_run_and_postcondition():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    result = schema["$defs"]["dispatchResult"]["properties"]
    assert set(result["dispatch_state"]["enum"]) == {
        "provider_accepted", "provider_rejected", "unknown"
    }
    assert "completed" in result["run_state"]["enum"]
    assert set(result["postcondition_state"]["enum"]) == {
        "not_checked", "verified", "failed", "unknown"
    }


def test_input_property_names_reject_credential_material_labels():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    names = schema["$defs"]["dispatchRequest"]["properties"]["inputs"]["propertyNames"]
    assert "not" in names and "pattern" in names["not"]
    pattern = re.compile(names["not"]["pattern"])
    for unsafe_name in (
        "access_token",
        "SECRET_VALUE",
        "password",
        "private_key",
        "credential",
    ):
        assert pattern.search(unsafe_name), unsafe_name
    assert not pattern.search("build_mode")
