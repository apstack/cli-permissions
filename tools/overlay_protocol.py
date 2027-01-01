"""Format 2.0 requirements, shared by the publisher and reference reader."""
from __future__ import annotations

import json
from pathlib import Path

SCHEMA = json.loads((Path(__file__).resolve().parents[1] / "schemas/tool-overlay.schema.json")
                    .read_text(encoding="utf-8"))
CAPABILITIES = frozenset({
    "routes", "global-flags", "conditional-operands", "attached-values", "independent-writes",
})


def check_fields(value, schema: dict) -> None:
    """Follow the local schema's closed records without interpreting inert metadata."""
    if "$ref" in schema:
        ref = schema["$ref"]
        schema = SCHEMA
        for key in ref.removeprefix("#/").split("/"):
            schema = schema[key]
    if schema.get("additionalProperties") is False:
        if not isinstance(value, dict):
            raise ValueError("expected an object")
        fields = schema["properties"]
        unknown = value.keys() - fields.keys()
        if unknown:
            raise ValueError(f"unrecognized fields: {sorted(unknown)}")
        for key, child in value.items():
            check_fields(child, fields[key])
    elif "items" in schema:
        if not isinstance(value, list):
            raise ValueError("expected an array")
        for child in value:
            check_fields(child, schema["items"])


def required_capabilities(doc: dict) -> set[str]:
    result = set()
    if doc.get("commands"):
        result.add("routes")
    if doc.get("global_flags"):
        result.add("global-flags")
    flags = list(doc.get("global_flags", []))
    for scope in doc.get("commands", [doc]):
        flags.extend(scope.get("flags", []))
        if any(arg.get("omitted_with") for arg in scope.get("positional_args", [])):
            result.add("conditional-operands")
        ann = scope.get("annotations", {})
        if not isinstance(ann, dict):
            raise ValueError("annotations must be an object")
        if "write_policy" in ann:
            if (ann["write_policy"] != "always" or ann.get("readonly") is not False
                    or ann.get("writes_with", []) != []):
                raise ValueError("write_policy requires always, readonly false and no write list")
            result.add("independent-writes")
    if any(flag.get("value_attached") for flag in flags):
        result.add("attached-values")
    return result


def check_route(doc: dict, route: dict) -> None:
    """Check aliases, conflicts and trigger names in one effective route."""
    flags = doc.get("global_flags", []) + route.get("flags", [])
    aliases = set()
    properties = set()
    for flag in flags:
        spellings = [flag[key] for key in ("short", "long") if key in flag]
        if not spellings or any(not isinstance(s, str) or s in aliases for s in spellings):
            raise ValueError("missing or duplicate flag spelling")
        aliases.update(spellings)
        name = (flag["long"].lstrip("-").replace("-", "_") if "long" in flag
                else flag["short"].lstrip("-"))
        if doc["schema_version"] == "2.0" and name in properties:
            raise ValueError(f"duplicate flag property {name}")
        properties.add(name)
    for flag in flags:
        for peer in flag.get("conflicts_with", []):
            if peer not in aliases:
                raise ValueError(f"unknown conflicting flag {peer}")
    operands = set()
    for arg in route.get("positional_args", []):
        name = arg.get("name", "").lower().replace("-", "_")
        if name in properties and name not in operands:
            # CallPact rekeys displaced flags before resolving annotation names.
            keys = [name + "_option"] + [f"{name}_option_{n}" for n in range(2, 10)]
            key = next((key for key in keys if key not in properties), None)
            if key is None:
                raise ValueError(f"no free property for displaced flag {name}")
            properties.add(key)
        operands.add(name)
        properties.add(name)
    for field in ("approval_flags", "writes_with"):
        names = route.get("annotations", {}).get(field, [])
        if (not isinstance(names, list) or not all(isinstance(n, str) and n in properties for n in names)
                or len(set(names)) != len(names)):
            raise ValueError(f"{field} must name unique effective route properties")


def check_contract(doc: dict, *, publishing: bool = False) -> None:
    check_fields(doc, SCHEMA)
    if any(flag.get("exec_list") for flag in doc.get("global_flags", [])):
        raise ValueError("exec_list requires a root-local flag")
    for route in doc.get("commands", [doc]):
        check_route(doc, route)
    if doc.get("schema_version") != "2.0":
        if ("requires" in doc or "metadata" in doc or required_capabilities(doc)
                or any("value_attached" in f for f in doc.get("flags", []))
                or any("omitted_with" in a for a in doc.get("positional_args", []))):
            raise ValueError("format 2.0 feature in frozen 1.x document")
        return
    metadata = doc.get("metadata", {})
    if not isinstance(metadata, dict) or any(not k.startswith("x-") or len(k) < 3 for k in metadata):
        raise ValueError("metadata keys must be namespaced with x-")
    names = doc.get("requires", [])
    if (not isinstance(names, list) or not all(isinstance(n, str) and n in CAPABILITIES for n in names)
            or len(names) != len(set(names))):
        raise ValueError("unsupported or duplicate required capability")
    used = required_capabilities(doc)
    if publishing and ("requires" not in doc or set(names) != used):
        raise ValueError(f"published requires must equal {sorted(used)}")
    if "requires" in doc and set(names) != used:
        raise ValueError("requires must match the features used by this document")
