"""Plan or explicitly probe one Kubernetes context without applying resources."""

from __future__ import annotations

import argparse
import subprocess

from controller.reconcile import WATCH_RESOURCE

from . import ROOT, UPSTREAM_MINORS, VERSION, collectors
from .doctor import parse_kubernetes_version
from .io import kubectl_environment, parse_json, read_bytes, sha256, write_json
from .model import utc_now
from .targets import check_scope

PROVIDERS = ("upstream", "eks", "gke", "aks", "kind", "minikube", "microk8s", "k3s")
CRD = ROOT / f"deploy/crds/{WATCH_RESOURCE}.yaml"


def versions(command: list[str]) -> dict:
    """Keep only parsed Git versions. Credential plugin output never enters the report."""
    try:
        proc = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=collectors.TIMEOUT,
            check=False,
            env=kubectl_environment(),
        )
        if proc.returncode != 0:
            return {"ok": False, "reason": "version-unavailable"}
        result = parse_json(proc.stdout)
        client = result["clientVersion"]["gitVersion"]
        server = result["serverVersion"]["gitVersion"]
        c, s = parse_kubernetes_version(client), parse_kubernetes_version(server)
        if c is None or s is None:
            raise ValueError("bad version")
    except (KeyError, TypeError, ValueError):
        return {"ok": False, "reason": "invalid-version"}
    except (OSError, subprocess.TimeoutExpired):
        return {"ok": False, "reason": "version-unavailable"}
    warnings = []
    if c[0] != s[0] or abs(c[1] - s[1]) > 1:
        warnings.append("kubectl-skew")
    if f"{s[0]}.{s[1]}" not in UPSTREAM_MINORS:
        warnings.append("outside-schema-targets")
    return {"ok": True, "client": client, "server": server, "warnings": warnings}


def report(args: argparse.Namespace) -> dict:
    check_scope(args.namespace, args.context)
    if args.stage == "runtime" and not args.namespace:
        raise ValueError("runtime checks require --namespace")
    if args.stage == "install" and (args.namespace or args.status_writes):
        raise ValueError("the install check only covers the cluster-scoped CRD")
    context = ["--context", args.context]
    checks = [{"id": "versions", "command": [args.kubectl, "version", "-o", "json", *context]}]
    data = None
    if args.stage == "install":
        data = read_bytes(str(CRD))
        checks.append(
            {
                "id": "crd-server-dry-run",
                "sourceSha256": sha256(data),
                "command": [args.kubectl, "apply", "--dry-run=server", "-f", "-", *context],
            }
        )
    else:
        checks.append(
            {
                "id": "schema",
                "command": [
                    args.kubectl,
                    "explain",
                    "operationcapsule.spec.proposedAction",
                    "--api-version=ops.kubeactuary.dev/v1alpha1",
                    *context,
                ],
            }
        )
        verbs = ["get", "list", "watch"]
        if args.status_writes:
            verbs.append("patch")
        for verb in verbs:
            command = [args.kubectl, "auth", "can-i", verb, WATCH_RESOURCE, "-n", args.namespace, *context]
            if verb == "patch":
                command.append("--subresource=status")
            checks.append({"id": f"can-{verb}", "command": command})
    result = {
        "schemaVersion": "kube-actuary.compatibility.v1",
        "version": VERSION,
        "provider": args.provider,
        "context": args.context,
        "namespace": args.namespace,
        "stage": args.stage,
        "mode": "probe" if args.run else "plan",
        "clusterAccess": "explicit-context" if args.run else "none",
        "persistentWrites": False,
        "checks": checks,
        "ok": None,
    }
    if not args.run:
        return result

    result["checkedAt"] = utc_now()
    checks[0].update(versions(checks[0]["command"]))
    for check in checks[1:]:
        if not checks[0]["ok"]:
            check.update(ok=False, reason="version-check-failed")
            continue
        code, ok, reason = collectors.run(check["command"], data, auth=check["id"].startswith("can-"))
        check.update(exitCode=code, ok=ok, reason=reason)
    result["ok"] = all(check["ok"] for check in checks)
    return result


def compatibility(args: argparse.Namespace) -> int:
    result = report(args)
    write_json(result, args.out)
    return 1 if result["ok"] is False else 0
