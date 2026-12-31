"""Project a validated capsule into the Kubernetes representation."""

from __future__ import annotations

import json
from typing import Any

from .model import TARGET_FIELDS, operation_digest, spec_digest, timestamp
from .targets import valid_name
from .validation import require_valid

# Preserve YAML line breaks and non-printable code points without turning
# supplementary characters into JSON surrogate pairs that YAML rejects.
YAML_ESCAPES = {
    code: f"\\u{code:04x}" for code in (*range(0x7F, 0xA0), 0x2028, 0x2029, 0xFEFF, 0xFFFE, 0xFFFF)
}


def yaml_scalar(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(str(value), ensure_ascii=False).translate(YAML_ESCAPES)


def yaml_dump(value: Any, indent: int = 0) -> list[str]:
    prefix = " " * indent
    lines: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            if isinstance(item, (dict, list)):
                lines.append(f"{prefix}{key}:")
                lines.extend(yaml_dump(item, indent + 2))
            else:
                lines.append(f"{prefix}{key}: {yaml_scalar(item)}")
    elif isinstance(value, list):
        if not value:
            lines.append(f"{prefix}[]")
        for item in value:
            if isinstance(item, dict) or isinstance(item, list):
                lines.append(f"{prefix}-")
                lines.extend(yaml_dump(item, indent + 2))
            else:
                lines.append(f"{prefix}- {yaml_scalar(item)}")
    else:
        lines.append(f"{prefix}{yaml_scalar(value)}")
    return lines


API = "ops.kubeactuary.dev/v1alpha1"
KIND = "OperationCapsule"
ACTOR_TYPES = ("human", "ai-agent", "ci", "controller")
EVIDENCE_FIELDS = (
    "ok",
    "actor",
    "summary",
    "attachedAt",
    "collector",
    "reason",
    "exitCode",
    "sourceSha256",
    "subjectDigest",
    "inapplicable",
    "diffFound",
    "rollbackType",
    "severity",
)


def to_resource(
    capsule: dict,
    *,
    name: str | None = None,
    namespace: str | None = None,
    actor_type: str = "ai-agent",
    ttl: int | None = None,
) -> dict:
    require_valid(capsule)
    if capsule["status"]["state"] == "executed":
        raise ValueError("cannot reissue an executed capsule")
    if actor_type not in ACTOR_TYPES:
        raise ValueError("invalid actor type")
    src = capsule["spec"]
    metadata = capsule["metadata"]
    timestamp(metadata["createdAt"])
    if "expiresAt" in src:
        timestamp(src["expiresAt"])
    if name is None:
        name = metadata["id"].lower().replace("_", "-")
    if namespace is None:
        namespace = src["target"].get("namespace") or "default"
    if not valid_name(name) or not valid_name(namespace, namespace=True):
        raise ValueError("invalid resource name or namespace")
    action = {k: src["target"][k] for k in TARGET_FIELDS if src["target"].get(k) is not None}
    for key, field in (
        ("command", "proposedCommand"),
        ("manifestRef", "manifestPath"),
        ("manifestSha256", "manifestSha256"),
        ("kubeContext", "kubeContext"),
    ):
        if src.get(field):
            action[key] = src[field]
    rollback = {
        k: src["rollback"][k]
        for k in ("required", "provided", "command", "manifestSha256")
        if src["rollback"].get(k) is not None
    }
    if src["rollback"].get("manifestPath"):
        rollback["manifestRef"] = src["rollback"]["manifestPath"]
    spec = {
        "intent": src["intent"],
        "actor": {"type": actor_type, "name": src["actor"]},
        "proposedAction": action,
        "risk": src["risk"],
        "rollback": rollback,
        "requiredEvidence": [item["id"] for item in src["requiredEvidence"]],
        "postChecks": src["postChecks"],
        "evidence": [],
    }
    if ttl is not None:
        if ttl < 0:
            raise ValueError("retention must be non-negative")
        spec["ttlSecondsAfterFinished"] = ttl
    if "expiresAt" in src:
        spec["expiresAt"] = src["expiresAt"]
    for key, record in sorted(capsule["status"]["evidence"].items()):
        entry = {field: record[field] for field in EVIDENCE_FIELDS if field in record}
        if record.get("source"):
            entry["sourceRef"] = record["source"]
        spec["evidence"].append({"id": key, **entry})
    return {
        "apiVersion": API,
        "kind": KIND,
        "spec": spec,
        "metadata": {
            "name": name,
            "namespace": namespace,
            "labels": {"kubeactuary.dev/source": "local-capsule"},
            "annotations": {
                "kubeactuary.dev/capsule-id": metadata["id"],
                "kubeactuary.dev/capsule-created-at": metadata["createdAt"],
                "kubeactuary.dev/capsule-digest": spec_digest(capsule),
                "kubeactuary.dev/operation-digest": operation_digest(capsule),
            },
        },
    }


def from_resource(document: dict) -> dict:
    if document.get("apiVersion") != API or document.get("kind") != KIND:
        raise ValueError("expected an OperationCapsule resource")
    meta, src = document["metadata"], document["spec"]
    annotations = meta.get("annotations", {})
    if src["actor"]["type"] not in ACTOR_TYPES:
        raise ValueError("invalid actor type")
    if not isinstance(annotations, dict) or not all(isinstance(value, str) for value in annotations.values()):
        raise ValueError("invalid annotations")
    action = src["proposedAction"]
    target = {k: action[k] for k in TARGET_FIELDS if k in action}
    # Backward-compatible defaults allow an old resource to show its missing evidence.
    target.setdefault("scope", "unknown")
    target.setdefault("modifiesCluster", True)
    if not isinstance(src.get("rollback", {}), dict):
        raise ValueError("invalid rollback plan")
    rollback = dict(src.get("rollback", {}))
    rollback.setdefault("required", target["modifiesCluster"])
    rollback.setdefault("provided", False)
    if "manifestRef" in rollback:
        rollback["manifestPath"] = rollback.pop("manifestRef")
    if not isinstance(src.get("requiredEvidence"), list) or not isinstance(src.get("evidence", []), list):
        raise ValueError("invalid evidence lists")
    records = {}
    for item in src.get("evidence", []):
        key = item["id"]
        if not isinstance(key, str) or not key or key in records:
            raise ValueError("invalid or duplicate evidence id")
        records[key] = {k: item[k] for k in EVIDENCE_FIELDS if k in item}
    spec = {
        "intent": src["intent"],
        "actor": src["actor"]["name"],
        "kubeContext": action.get("kubeContext"),
        "target": target,
        "proposedCommand": action.get("command"),
        "manifestPath": action.get("manifestRef"),
        "risk": src["risk"],
        "rollback": rollback,
        "postChecks": src.get("postChecks", []),
        "requiredEvidence": [{"id": key, "description": key} for key in src["requiredEvidence"]],
    }
    if "manifestSha256" in action:
        spec["manifestSha256"] = action["manifestSha256"]
    if "expiresAt" in src:
        spec["expiresAt"] = src["expiresAt"]
    return {
        "apiVersion": "kubeactuary.dev/v0alpha1",
        "kind": KIND,
        "metadata": {
            "id": annotations.get("kubeactuary.dev/capsule-id", "opcap-" + meta["name"]),
            "createdAt": annotations.get("kubeactuary.dev/capsule-created-at", "1970-01-01T00:00:00Z"),
        },
        "spec": spec,
        "status": {"state": "drafted", "evidence": records},
    }
