"""Evidence-only subprocess boundary. Never interpolate a proposed command."""

from __future__ import annotations

import subprocess
from pathlib import Path

from .io import kubectl_environment, read_bytes, sha256
from .model import TECHNICAL, attach, validate_target
from .targets import check_rollback_command, manifest_target, permissions, same_object

TIMEOUT = 30


def run(argv: list[str], data: bytes | None = None, *, auth: bool = False) -> tuple[int, bool, str]:
    try:
        result = subprocess.run(
            argv,
            input=data or b"",
            timeout=TIMEOUT,
            env=kubectl_environment(),
            check=False,
            stdout=subprocess.PIPE if auth else subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except subprocess.TimeoutExpired:
        return 124, False, "command-timeout"
    except OSError:
        return 127, False, "command-unavailable"
    if auth:
        allowed = result.returncode == 0 and result.stdout.strip().lower() == b"yes"
        return result.returncode, allowed, "command-ok" if allowed else "authorization-denied"
    if argv[1] == "diff" and result.returncode == 1:
        return 1, True, "diff-found"
    return (
        result.returncode,
        result.returncode == 0,
        "command-ok" if result.returncode == 0 else "command-failed",
    )


def scope(spec: dict) -> list[str]:
    validate_target(spec)
    target = spec["target"]
    flags = []
    if spec.get("kubeContext"):
        flags += ["--context", spec["kubeContext"]]
    elif target["modifiesCluster"]:
        raise ValueError("draft with --context before collecting change evidence")
    if target.get("allNamespaces"):
        flags.append("--all-namespaces")
    elif target["scope"] == "namespace":
        if not target.get("namespace"):
            raise ValueError("draft with --namespace before collecting evidence")
        flags += ["-n", target["namespace"]]
    return flags


def record(key: str, actor: str, ok: bool, reason: str, message: str, **fields) -> dict:
    prefix = {"manifest-required": "inapplicable", "manifest-not-found": "missing-source"}.get(reason, reason)
    return {
        "ok": ok,
        "actor": actor,
        "collector": TECHNICAL[key],
        "reason": reason,
        "summary": f"{prefix}: {message}",
        **fields,
    }


def collect_auth(capsule: dict, actor: str, kubectl: str) -> None:
    spec = capsule["spec"]
    flags = scope(spec)
    target = spec["target"]
    key = "write-auth" if target["modifiesCluster"] else "read-auth"
    checks = permissions(target)
    if not checks:
        evidence = record(
            key, actor, False, "unsupported-target", "no exact authorization mapping", inapplicable=True
        )
    else:
        commands = []
        for check in checks:
            command = [kubectl, "auth", "can-i", *check, *flags]
            commands.append(command)
            code, ok, reason = run(command, auth=True)
            if not ok:
                break
        evidence = record(
            key,
            actor,
            ok,
            reason,
            f"{len(commands)} authorization check(s) attempted",
            command=commands[-1],
            commands=commands,
            exitCode=code,
        )
    attach(capsule, key, evidence)


def collect_manifest(capsule: dict, actor: str, kubectl: str, key: str, path: str | None) -> None:
    spec = capsule["spec"]
    path = spec.get("manifestPath") if path is None else path
    if not spec.get("manifestPath"):
        evidence = record(
            key, actor, False, "manifest-required", "imperative command is never run", inapplicable=True
        )
    elif not Path(path).is_file():
        evidence = record(
            key, actor, False, "manifest-not-found", f"manifest file not found: {path}", source=path
        )
    else:
        data = read_bytes(path)
        hashed = sha256(data)
        if hashed != spec.get("manifestSha256"):
            evidence = record(
                key,
                actor,
                False,
                "manifest-changed",
                "draft again for changed content",
                source=path,
                sourceSha256=hashed,
            )
        else:
            flags = scope(spec)
            target = manifest_target(data, spec["target"].get("namespace"), spec.get("kubeContext"))
            target.pop("context")
            if any(spec["target"].get(k) != v for k, v in target.items()):
                raise ValueError("manifest identity differs from proposal")
            action = ["apply", "--dry-run=server"] if key == "server-dry-run" else ["diff"]
            command = [kubectl, *action, "-f", "-", *flags]
            code, ok, reason = run(command, data)
            evidence = record(
                key,
                actor,
                ok,
                reason,
                f"kubectl {action[0]} returned {code}",
                source=path,
                sourceSha256=hashed,
                command=command,
                exitCode=code,
            )
            if key == "diff":
                evidence["diffFound"] = code == 1
    attach(capsule, key, evidence, allow_extra=True)


def collect_rollback(capsule: dict, actor: str, command: str | None, manifest: str | None) -> None:
    spec = capsule["spec"]
    plan = {
        key: value
        for key, value in spec["rollback"].items()
        if key not in {"command", "manifestPath", "manifestSha256"}
    }
    plan["provided"] = False
    if command is not None:
        check_rollback_command(spec, command)
        plan.update(provided=True, command=command)
        evidence = record(
            "rollback",
            actor,
            True,
            "rollback-command",
            "rollback command recorded",
            rollbackType="command",
            command=command,
        )
    elif manifest and Path(manifest).is_file():
        data = read_bytes(manifest)
        original = spec["target"]
        target = manifest_target(data, original.get("namespace"), spec.get("kubeContext"))
        if not same_object(original, target):
            raise ValueError("rollback manifest targets a different object")
        hashed = sha256(data)
        plan.update(provided=True, manifestPath=manifest, manifestSha256=hashed)
        evidence = record(
            "rollback",
            actor,
            True,
            "rollback-manifest",
            "rollback manifest recorded",
            rollbackType="manifest",
            source=manifest,
            sourceSha256=hashed,
        )
    else:
        evidence = record(
            "rollback",
            actor,
            False,
            "manifest-not-found",
            f"rollback manifest file not found: {manifest}",
            rollbackType="manifest",
            source=manifest,
        )
    spec["rollback"] = plan
    attach(capsule, "rollback", evidence, allow_extra=True)


def collect_health(capsule: dict, actor: str) -> None:
    checks = capsule["spec"]["postChecks"]
    evidence = record(
        "post-checks",
        actor,
        bool(checks),
        "health-plan" if checks else "inapplicable",
        f"{len(checks)} post-change health check(s) declared",
        checks=checks,
        inapplicable=not checks,
    )
    attach(capsule, "post-checks", evidence, allow_extra=True)


def manual_evidence(
    capsule: dict,
    key: str,
    actor: str,
    summary: str,
    *,
    ok: bool,
    source: str | None = None,
    allow_extra: bool = False,
) -> None:
    evidence = {"actor": actor, "summary": summary, "ok": ok}
    if source:
        data = read_bytes(source)
        if not data.strip():
            raise ValueError("empty evidence file")
        evidence.update(source=source, sourceSha256=sha256(data))
    if ok and key in TECHNICAL:
        if key in {"server-dry-run", "diff"} and source and not capsule["spec"].get("manifestPath"):
            evidence["collector"] = "external-review"
        else:
            raise ValueError(f"use the collector for {key}")
    attach(capsule, key, evidence, allow_extra=allow_extra)
