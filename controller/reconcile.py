"""Pure reconciliation and status-only kubectl plans for OperationCapsules."""

from __future__ import annotations

import json

from kubeactuary.crd import API, KIND, from_resource
from kubeactuary.io import digest
from kubeactuary.model import closed, decide
from kubeactuary.targets import valid_name

WATCH_RESOURCE = "operationcapsules.ops.kubeactuary.dev"


def condition(kind: str, value: bool, reason: str, message: str) -> dict:
    return {"type": kind, "status": "True" if value else "False", "reason": reason, "message": message}


def reconcile_status(document: dict) -> dict:
    if not isinstance(document, dict):
        raise ValueError("expected an OperationCapsule object")
    previous = document.get("status")
    executed = isinstance(previous, dict) and previous.get("phase") == "Executed"
    try:
        object_identity(document)
        capsule = from_resource(document)
        result = decide(capsule)
        metadata = document["metadata"]
        expected = metadata.get("annotations", {}).get("kubeactuary.dev/operation-digest")
        if expected is not None and expected != result.get("operationDigest"):
            result["errors"].append("operation digest mismatch")
        if metadata.get("deletionTimestamp"):
            result["errors"].append("resource is being deleted")
        if executed:
            result["errors"].append("capsule already executed")
    except (ValueError, TypeError, AttributeError, KeyError) as exc:
        result = closed([f"invalid OperationCapsule: {exc}"])
    missing, failed, errors = result["missingEvidence"], result["failedEvidence"], result["errors"]
    complete = not (missing or failed or errors)
    blocked = bool(failed or errors)
    rollback, expired = result["rollbackReady"], result["expired"]
    opened = result["ok"] and not blocked
    if executed:
        phase = "Executed"
    elif expired:
        phase = "Expired"
    elif opened:
        phase = "GateOpen"
    elif blocked:
        phase = "Blocked"
    elif document["spec"].get("evidence"):
        phase = "EvidenceAttached"
    else:
        phase = "Drafted"
    status = {
        "phase": phase,
        "gate": "Open" if opened else "Closed",
        "missingEvidence": missing,
        "failedEvidence": failed,
        "digest": result.get("operationDigest") or digest(document.get("spec")),
        "conditions": [
            condition(
                "EvidenceComplete",
                complete,
                "AllEvidencePresent" if complete else "EvidenceMissingOrFailed",
                "all required evidence passed"
                if complete
                else "required evidence is missing, stale or invalid",
            ),
            condition(
                "GateOpen",
                opened,
                "GateOpen" if opened else "GateClosed",
                "eligible for external review" if opened else "operation is blocked",
            ),
            condition(
                "Blocked",
                blocked,
                "InvalidContract" if errors else "FailedEvidencePresent" if failed else "NoFailures",
                errors[0][:256] if errors else "failed evidence" if failed else "no failed required evidence",
            ),
            condition(
                "RollbackReady",
                rollback,
                "RollbackProvided" if rollback else "RollbackMissing",
                "rollback available or unnecessary" if rollback else "explicit rollback plan required",
            ),
            condition(
                "Expired",
                expired,
                "Expired" if expired else "NotExpired",
                "validity window elapsed" if expired else "no expiry policy has elapsed",
            ),
        ],
    }
    metadata = document.get("metadata")
    generation = metadata.get("generation") if isinstance(metadata, dict) else None
    if type(generation) is int and generation >= 0:
        status["observedGeneration"] = generation
    return status


def resource_version(document: dict) -> str:
    if not isinstance(document, dict) or not isinstance(document.get("metadata"), dict):
        raise ValueError("missing object metadata")
    version = document["metadata"].get("resourceVersion")
    if not isinstance(version, str) or not version.strip() or not version.isprintable():
        raise ValueError("invalid resourceVersion")
    return version


def status_patch(document: dict) -> dict:
    patch = {"status": reconcile_status(document)}
    if isinstance(document.get("metadata"), dict) and "resourceVersion" in document["metadata"]:
        patch["metadata"] = {"resourceVersion": resource_version(document)}
    return patch


def status_matches(current: object, desired: dict) -> bool:
    """Merge patches preserve top-level status fields owned by other writers."""
    return isinstance(current, dict) and all(current.get(key) == value for key, value in desired.items())


def operationcapsule_items(document: dict) -> list[dict]:
    if not isinstance(document, dict):
        raise ValueError("expected an object or list resource")
    if "items" in document:
        if not isinstance(document["items"], list) or not all(isinstance(i, dict) for i in document["items"]):
            raise ValueError("invalid resource list")
        return document["items"]
    return [document]


def object_identity(document: dict) -> tuple[str, str]:
    if not isinstance(document, dict) or document.get("apiVersion") != API or document.get("kind") != KIND:
        raise ValueError("expected an OperationCapsule")
    metadata = document.get("metadata")
    if not isinstance(metadata, dict) or not valid_name(metadata.get("name")):
        raise ValueError("valid OperationCapsule metadata.name is required")
    if not valid_name(metadata.get("namespace"), namespace=True):
        raise ValueError("valid OperationCapsule metadata.namespace is required")
    return metadata["name"], metadata["namespace"]


def status_patch_plan(document: dict, kubectl: str = "kubectl", namespace: str | None = None) -> dict:
    patches = []
    unchanged = 0
    for item in operationcapsule_items(document):
        name, ns = object_identity(item)
        if namespace and ns != namespace:
            raise ValueError("capsule outside requested namespace")
        patch = status_patch(item)
        if status_matches(item.get("status"), patch["status"]):
            unchanged += 1
            continue
        command = [
            kubectl,
            "patch",
            WATCH_RESOURCE,
            name,
            "--type",
            "merge",
            "--subresource",
            "status",
            "-p",
            json.dumps(patch, sort_keys=True, separators=(",", ":")),
            "-n",
            ns,
        ]
        patches.append(
            {"name": name, "namespace": ns, "resource": WATCH_RESOURCE, "patch": patch, "command": command}
        )
    return {"writeExecution": "disabled", "patches": patches, "count": len(patches), "unchanged": unchanged}


def list_command(namespace: str | None = None, kubectl: str = "kubectl", *, watch: bool = False) -> list[str]:
    if namespace is not None and not valid_name(namespace, namespace=True):
        raise ValueError("invalid namespace")
    command = [kubectl, "get", WATCH_RESOURCE, "-o", "json"]
    if watch:
        command.append("--watch")
    return command + (["-n", namespace] if namespace else ["--all-namespaces"])


def watch_command(namespace: str | None = None) -> list[str]:
    return list_command(namespace, watch=True)
