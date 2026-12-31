"""Validate the subset of JSON Schema used by the frozen capsule contract."""

from __future__ import annotations

import json
import re
from typing import Any

from . import ROOT

SCHEMA = json.loads((ROOT / "schemas/operation-capsule.v0alpha1.schema.json").read_text(encoding="utf-8"))
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool, "integer": int, "null": type(None)}
MAX_ERRORS = 40


def validate(value: Any, schema: dict = SCHEMA) -> list[dict[str, str]]:
    errors = []

    def error(path: str, message: str) -> None:
        if len(errors) < MAX_ERRORS:
            errors.append({"path": path or "$", "message": message})

    def visit(item: Any, rule: dict, path: str) -> None:
        if len(errors) >= MAX_ERRORS:
            return
        kinds = rule.get("type", [])
        kinds = [kinds] if isinstance(kinds, str) else kinds
        if kinds and type(item) not in {TYPES[k] for k in kinds}:
            error(path, "expected " + " or ".join(kinds))
            return
        if "const" in rule and item != rule["const"]:
            error(path, f"must be {rule['const']}")
        if "enum" in rule and item not in rule["enum"]:
            error(path, "must be one of " + ", ".join(rule["enum"]))
        if isinstance(item, dict):
            properties = rule.get("properties", {})
            extra = rule.get("additionalProperties", True)
            prefix = path + "." if path else ""
            for key in rule.get("required", []):
                if key not in item:
                    error(prefix + key, "is required")
            for key, child in item.items():
                field = properties.get(key, extra)
                if field is False:
                    error(prefix + key, "unexpected field")
                elif isinstance(field, dict):
                    visit(child, field, prefix + key)
        elif isinstance(item, list):
            if len(item) < rule.get("minItems", 0):
                error(path, "must not be empty")
            if "items" in rule:
                for index, child in enumerate(item):
                    visit(child, rule["items"], f"{path}[{index}]")
        elif isinstance(item, str):
            if len(item.strip()) < rule.get("minLength", 0):
                error(path, "must not be empty")
            if "pattern" in rule and not re.fullmatch(rule["pattern"], item):
                error(path, "invalid format")

    visit(value, schema, "")
    return errors


def validate_capsule_document(capsule: Any) -> list[dict[str, str]]:
    errors = validate(capsule)
    if errors:
        return errors
    # Keep the published alpha shape additive. These are local review rules.
    if not capsule["spec"]["actor"].isprintable():
        errors.append({"path": "spec.actor", "message": "actor must be printable"})
    if not capsule["spec"]["requiredEvidence"]:
        errors.append({"path": "spec.requiredEvidence", "message": "must not be empty"})
    for key, item in capsule["status"]["evidence"].items():
        if not item["actor"].isprintable() or not all(
            item[field].strip() for field in ("summary", "actor", "attachedAt")
        ):
            errors.append({"path": f"status.evidence.{key}", "message": "empty record field"})
            break
        if "sourceSha256" in item and not re.fullmatch(r"[a-f0-9]{64}", item["sourceSha256"]):
            errors.append({"path": f"status.evidence.{key}.sourceSha256", "message": "invalid digest"})
            break
    if any(not check.strip() for check in capsule["spec"]["postChecks"]):
        errors.append({"path": "spec.postChecks", "message": "empty post-check"})
    seen = set()
    for index, item in enumerate(capsule["spec"]["requiredEvidence"]):
        if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", item["id"]) or not item["description"].strip():
            errors.append({"path": f"spec.requiredEvidence[{index}]", "message": "invalid id or description"})
            break
        if item["id"] in seen:
            errors.append({"path": f"spec.requiredEvidence[{index}].id", "message": "must be unique"})
            break
        seen.add(item["id"])
    return errors


def require_valid(capsule: Any) -> dict:
    errors = validate_capsule_document(capsule)
    if errors:
        first = errors[0]
        raise ValueError(f"invalid capsule at {first['path']}: {first['message']}")
    return capsule
