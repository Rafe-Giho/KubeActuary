"""Local capsule creation, evidence binding and the shared gate decision."""

from __future__ import annotations

import re
import secrets
from datetime import datetime, timezone

from .io import digest, sha256
from .targets import (
    LEVELS,
    RESOURCES,
    check_rollback_command,
    check_scope,
    classify_risk,
    cluster_resource,
    manifest_target,
    parse_command,
    permissions,
    requirements,
    valid_name,
)
from .validation import require_valid, validate_capsule_document

EVIDENCE = {
    "intent": "human-readable intent reviewed",
    "parsed-target": "command or manifest target reviewed",
    "read-auth": "authorization for the proposed read",
    "write-auth": "authorization for the proposed change",
    "server-dry-run": "server-side dry-run succeeded",
    "diff": "proposed change inspected with diff",
    "rollback": "explicit rollback command or manifest",
    "post-checks": "post-change health checks declared",
    "blast-radius": "affected namespaces and resources enumerated",
    "owner-approval": "service or platform owner approval",
    "second-approval": "independent second approval",
    "maintenance-window": "approved execution window",
}
APPROVALS = {"owner-approval", "second-approval", "maintenance-window"}
TECHNICAL = {
    "read-auth": "kubectl-auth-can-i",
    "write-auth": "kubectl-auth-can-i",
    "server-dry-run": "kubectl-server-dry-run",
    "diff": "kubectl-diff",
    "rollback": "rollback-plan",
    "post-checks": "health-plan",
}
TARGET_FIELDS = (
    "verb",
    "resource",
    "name",
    "namespace",
    "scope",
    "modifiesCluster",
    "allNamespaces",
    "allSelected",
    "watch",
    "apiVersion",
    "kind",
)


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def timestamp(value: str) -> datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z", value):
        raise ValueError("expected UTC timestamp, e.g. 2026-12-29T12:00:00Z")
    return datetime.fromisoformat(value[:-1] + "+00:00")


def make_capsule(
    intent: str,
    actor: str,
    *,
    command: str | None = None,
    manifest: str | None = None,
    data: bytes | None = None,
    namespace: str | None = None,
    context: str | None = None,
    policies: tuple[str, ...] = (),
    expires_at: str | None = None,
) -> dict:
    if bool(command) == bool(manifest):
        raise ValueError("specify exactly one command or manifest")
    if command:
        target = parse_command(command, namespace, context)
    else:
        if not data:
            raise ValueError("empty manifest")
        target = manifest_target(data, namespace, context)
    context = target.pop("context")
    risk = classify_risk(target)
    ids = requirements(risk["level"], target)
    checks = ["capture command output"]
    if target["modifiesCluster"]:
        checks = [
            "affected resources become Ready or Healthy",
            "no new warning events for affected resources",
        ]
        if target["verb"] in {"scale", "rollout", "set", "patch"}:
            checks.append("rollout status succeeds")
    spec = {
        "intent": intent,
        "actor": actor,
        "kubeContext": context,
        "proposedCommand": command,
        "manifestPath": manifest,
        "target": target,
        "risk": risk,
        "requiredEvidence": [{"id": name, "description": EVIDENCE[name]} for name in ids],
        "rollback": {"required": target["modifiesCluster"], "provided": False},
        "postChecks": checks,
    }
    if data is not None:
        spec["manifestSha256"] = sha256(data)
    for policy in dict.fromkeys(policies):
        spec["requiredEvidence"].append({"id": policy, "description": f"passing {policy} report"})
    if expires_at is not None:
        timestamp(expires_at)
        spec["expiresAt"] = expires_at
    return require_valid(
        {
            "apiVersion": "kubeactuary.dev/v0alpha1",
            "kind": "OperationCapsule",
            "metadata": {"id": "opcap-" + secrets.token_hex(12), "createdAt": utc_now()},
            "spec": spec,
            "status": {"state": "drafted", "evidence": {}, "observations": []},
        }
    )


def spec_digest(capsule: dict) -> str:
    """The original v0alpha1 digest, including every local spec field."""
    return digest(
        {
            "apiVersion": capsule["apiVersion"],
            "kind": capsule["kind"],
            "metadata": {"id": capsule["metadata"]["id"]},
            "spec": capsule["spec"],
        }
    )


def operation_digest(capsule: dict, *, include_rollback: bool = True) -> str:
    """Bind the fields shared by the local and CRD representations."""
    spec = capsule["spec"]
    subject = {
        key: spec.get(key)
        for key in (
            "intent",
            "actor",
            "kubeContext",
            "proposedCommand",
            "manifestPath",
            "manifestSha256",
            "risk",
            "postChecks",
            "expiresAt",
        )
    }
    subject["id"] = capsule["metadata"]["id"]
    subject["target"] = {key: spec["target"].get(key) for key in TARGET_FIELDS}
    subject["requiredEvidence"] = [item["id"] for item in spec["requiredEvidence"]]
    keys = (
        ("required", "provided", "command", "manifestPath", "manifestSha256")
        if include_rollback
        else ("required",)
    )
    subject["rollback"] = {key: spec["rollback"].get(key) for key in keys}
    return digest(subject)


def binding(capsule: dict, key: str) -> str:
    # Preflight can precede rollback planning. Approvers review the final plan.
    return operation_digest(capsule, include_rollback=key in APPROVALS or key == "rollback")


def attach(capsule: dict, key: str, evidence: dict, *, allow_extra: bool = False) -> None:
    if not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", key):
        raise ValueError("invalid evidence identifier")
    if not allow_extra and key not in {item["id"] for item in capsule["spec"]["requiredEvidence"]}:
        raise ValueError(f"unknown evidence id: {key}")
    status = capsule["status"]
    evidence["attachedAt"] = utc_now()
    evidence["subjectDigest"] = binding(capsule, key)
    previous = status["evidence"].get(key)
    status["evidence"][key] = evidence
    note = {"at": evidence["attachedAt"], "actor": evidence["actor"], "message": f"attached evidence {key}"}
    if previous:
        note["previousDigest"] = digest(previous)
    status.setdefault("observations", []).append(note)
    require_valid(capsule)
    result = decide(capsule)
    status["state"] = (
        "verified"
        if result["ok"]
        else "blocked"
        if result["failedEvidence"] or result["errors"]
        else "evidence-attached"
    )


def validate_target(spec: dict) -> None:
    target = spec["target"]
    namespace, context = target.get("namespace"), spec.get("kubeContext")
    check_scope(namespace, context)
    command, manifest = spec.get("proposedCommand"), spec.get("manifestPath")
    if bool(command) == bool(manifest):
        raise ValueError("expected exactly one proposed command or manifest")
    if manifest and (not manifest.strip() or not manifest.isprintable()):
        raise ValueError("invalid manifest path")
    if command:
        parsed = parse_command(command, namespace, context)
        if parsed.pop("context") != context or any(
            target.get(key, False if key in ("allNamespaces", "allSelected", "watch") else None) != value
            for key, value in parsed.items()
        ):
            raise ValueError("target or context does not match proposed command")
        if (
            spec.get("manifestSha256")
            or target.get("raw", command) != command
            or target.get("apiVersion")
            or target.get("kind")
        ):
            raise ValueError("conflicting proposal fields")
    else:
        resource = RESOURCES.get(target.get("apiVersion"), {}).get(target.get("kind"))
        scoped = "cluster" if cluster_resource(resource) else "namespace"
        if (
            not resource
            or target.get("resource") != resource
            or not valid_name(target.get("name"))
            or target["verb"] != "manifest"
            or not target["modifiesCluster"]
            or target["scope"] != scoped
            or (scoped == "cluster" and namespace)
            or any(target.get(k) for k in ("allNamespaces", "allSelected", "watch"))
            or not spec.get("manifestSha256")
        ):
            raise ValueError("manifest target or content digest is incomplete")
    if LEVELS.index(spec["risk"]["level"]) < LEVELS.index(classify_risk(target)["level"]):
        raise ValueError("declared risk is lower than the derived risk")


def rollback_ready(spec: dict) -> bool:
    plan = spec["rollback"]
    if not plan["required"]:
        return not spec["target"]["modifiesCluster"]
    if not plan["provided"]:
        return False
    if "command" in plan:
        if "manifestPath" in plan or "manifestSha256" in plan:
            return False
        try:
            check_rollback_command(spec, plan["command"])
        except ValueError:
            return False
        return True
    return bool(plan.get("manifestPath") and plan.get("manifestSha256"))


def check_record(spec: dict, key: str, record: dict, expected: str) -> bool:
    if (
        record["ok"] is not True
        or record.get("inapplicable")
        or record.get("subjectDigest") != expected
        or record.get("severity") in ("error", "critical")
    ):
        return False
    if key in APPROVALS:
        actor = record["actor"].strip().casefold()
        if actor == spec["actor"].strip().casefold():
            return False
    if key in TECHNICAL:
        # External reviews of imperative operations need a concrete artifact.
        if (
            key in {"server-dry-run", "diff"}
            and not spec.get("manifestPath")
            and record.get("collector") == "external-review"
        ):
            # Manual review binds a file. It cannot supply kubectl process results.
            process_fields = {"reason", "exitCode", "diffFound"}
            return bool(record.get("sourceSha256")) and process_fields.isdisjoint(record)
        if record.get("collector") != TECHNICAL[key]:
            return False
        if key in {"read-auth", "write-auth"}:
            return (
                bool(permissions(spec["target"]))
                and record.get("exitCode") == 0
                and record.get("reason") == "command-ok"
            )
        if key in {"server-dry-run", "diff"}:
            code = record.get("exitCode")
            return (
                bool(spec.get("manifestSha256"))
                and record.get("sourceSha256") == spec["manifestSha256"]
                and (code == 0 or (key == "diff" and code == 1))
                and record.get("reason") == ("diff-found" if code == 1 else "command-ok")
                and (key != "diff" or record.get("diffFound") is (code == 1))
            )
        if key == "rollback":
            plan = spec["rollback"]
            if record.get("rollbackType") == "manifest":
                return (
                    record.get("reason") == "rollback-manifest"
                    and bool(plan.get("manifestSha256"))
                    and record.get("sourceSha256") == plan["manifestSha256"]
                )
            return (
                record.get("reason") == "rollback-command"
                and record.get("rollbackType") == "command"
                and bool(plan.get("command"))
            )
        if key == "post-checks":
            return record.get("reason") == "health-plan" and bool(spec["postChecks"])
    if key.endswith("-policy") or key == "pluto-deprecated-api":
        return (
            record.get("collector") == key
            and record.get("exitCode", 0) == 0
            and bool(record.get("sourceSha256"))
            and record.get("reason") == "policy-pass"
            and record.get("severity") == "none"
        )
    return True


def closed(errors: list[str]) -> dict:
    return {
        "schemaVersion": "kube-actuary.decision.v1",
        "ok": False,
        "gate": "closed",
        "missingEvidence": [],
        "failedEvidence": [],
        "errors": errors,
        "rollbackReady": False,
        "expired": False,
        "executionAllowed": False,
    }


def decide(
    capsule: dict,
    *,
    now: datetime | None = None,
    max_age: int | None = None,
    expected_digest: str | None = None,
    expected_receipt: str | None = None,
) -> dict:
    """Evaluate a snapshot without reading paths, running processes or trusting stored status."""
    invalid = validate_capsule_document(capsule)
    if invalid:
        return closed([f"{e['path']}: {e['message']}" for e in invalid])
    result = closed([])
    errors = result["errors"]
    spec, status = capsule["spec"], capsule["status"]
    target = spec["target"]
    now = now or datetime.now(timezone.utc)
    result.update(
        id=capsule["metadata"]["id"],
        risk=spec["risk"]["level"],
        digest=spec_digest(capsule),
        operationDigest=operation_digest(capsule),
        receiptDigest=digest(capsule),
        rollbackReady=rollback_ready(spec),
    )
    if expected_digest is not None and expected_digest != result["digest"]:
        errors.append("unexpected spec digest")
    if expected_receipt is not None and expected_receipt != result["receiptDigest"]:
        errors.append("unexpected capsule receipt digest")
    if max_age is not None and max_age <= 0:
        errors.append("maximum evidence age must be positive")
    try:
        validate_target(spec)
    except ValueError as exc:
        errors.append(str(exc))
    if target["scope"] == "namespace" and not target.get("namespace"):
        errors.append("set an explicit target namespace")
    if target["scope"] == "unknown":
        errors.append("unable to establish target scope")
    if target["modifiesCluster"] and not spec.get("kubeContext"):
        errors.append("set an explicit kube context for a change")
    if target["modifiesCluster"] and not spec["rollback"]["required"]:
        errors.append("changes require a rollback plan")
    if status["state"] == "executed":
        errors.append("capsule already executed")
    try:
        created = timestamp(capsule["metadata"]["createdAt"])
        if created > now:
            errors.append("capsule created in the future")
        if "expiresAt" in spec and timestamp(spec["expiresAt"]) <= now:
            result["expired"] = True
            errors.append("capsule expired")
    except ValueError:
        return closed(["invalid capsule timestamp"])

    required = [item["id"] for item in spec["requiredEvidence"]]
    required_set = set(required)
    for key in requirements(spec["risk"]["level"], target):
        if key not in required_set:
            errors.append(f"missing requirement {key}")
    records = status["evidence"]
    preflight = operation_digest(capsule, include_rollback=False)
    for key in required:
        if key not in records:
            result["missingEvidence"].append(key)
            continue
        record = records[key]
        expected = result["operationDigest"] if key in APPROVALS or key == "rollback" else preflight
        valid = check_record(spec, key, record, expected)
        try:
            attached = timestamp(record["attachedAt"])
            if attached < created or attached > now:
                valid = False
            if max_age is not None and (now - attached).total_seconds() > max_age:
                result["expired"] = True
                valid = False
        except ValueError:
            valid = False
        if key == "second-approval":
            first = records.get("owner-approval", {}).get("actor", "")
            if first.strip().casefold() == record["actor"].strip().casefold():
                valid = False
        if not valid:
            result["failedEvidence"].append(key)
    if not result["rollbackReady"] and "rollback" not in result["missingEvidence"]:
        errors.append("explicit rollback plan required")
    if not (errors or result["missingEvidence"] or result["failedEvidence"]):
        result.update(ok=True, gate="open")
    return result
