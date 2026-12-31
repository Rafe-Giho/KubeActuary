"""Local client diagnostics. No API server access."""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from typing import Any

from . import UPSTREAM_MINORS
from .io import display, kubectl_environment, write_json


def doctor_check(checks: list[dict[str, Any]], check_id: str, status: str, summary: str) -> None:
    checks.append({"id": check_id, "status": status, "summary": summary})


def doctor_summary(checks: list[dict[str, Any]]) -> str:
    statuses = {check["status"] for check in checks}
    if "fail" in statuses:
        return "failed"
    if "warn" in statuses:
        return "ok-with-warnings"
    return "ok"


def parse_kubernetes_version(value: str | None) -> tuple[int, int] | None:
    if not isinstance(value, str) or len(value) > 128:
        return None
    match = re.fullmatch(r"v?([0-9]{1,4})\.([0-9]{1,4})(?:\.[0-9]+)?(?:[-+][0-9A-Za-z.+-]+)?", value)
    if not match:
        return None
    return int(match.group(1)), int(match.group(2))


def kubectl_client_version(output: str) -> str | None:
    try:
        payload = json.loads(output)
    except json.JSONDecodeError:
        match = re.search(r"Client Version:\s*(v?\d+\.\d+\.\S+)", output)
        return match.group(1) if match else None

    client = payload.get("clientVersion") if isinstance(payload, dict) else None
    if isinstance(client, dict):
        version = client.get("gitVersion")
        return version if isinstance(version, str) else None
    if isinstance(client, str):
        return client
    return None


def collect_doctor_checks(args: argparse.Namespace) -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []
    python_version = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 11):
        doctor_check(checks, "python", "ok", f"Python {python_version} supports the current CLI")
    else:
        doctor_check(
            checks, "python", "fail", f"Python {python_version} is too old; Python 3.11+ is required"
        )

    doctor_check(checks, "runtime-dependencies", "ok", "no external Python packages are required")

    kubectl_path = shutil.which(args.kubectl)
    if not kubectl_path:
        doctor_check(
            checks,
            "kubectl",
            "warn",
            f"kubectl not found at {args.kubectl}; collectors requiring kubectl will not run",
        )
        if args.server_version:
            doctor_check(
                checks,
                "kubectl-skew",
                "warn",
                "server version was provided but kubectl client is unavailable",
            )
        return checks

    doctor_check(checks, "kubectl", "ok", f"kubectl found at {kubectl_path}")
    command = [kubectl_path, "version", "--client=true", "-o", "json"]
    try:
        result = subprocess.run(
            command, text=True, capture_output=True, env=kubectl_environment(), timeout=5, check=False
        )
    except subprocess.TimeoutExpired:
        doctor_check(checks, "kubectl-client-version", "warn", "kubectl client version command timed out")
        return checks
    except OSError as exc:
        doctor_check(
            checks, "kubectl-client-version", "warn", f"kubectl client version command failed: {exc}"
        )
        return checks

    if result.returncode != 0:
        doctor_check(
            checks,
            "kubectl-client-version",
            "warn",
            f"kubectl client version command returned {result.returncode}",
        )
        return checks

    client_version = kubectl_client_version(result.stdout)
    if not client_version:
        doctor_check(
            checks, "kubectl-client-version", "warn", "kubectl client version output was not recognized"
        )
        return checks

    doctor_check(checks, "kubectl-client-version", "ok", f"kubectl client version: {client_version}")
    if not args.server_version:
        doctor_check(checks, "kubectl-skew", "ok", "server version not provided; skew comparison skipped")
        return checks

    client_minor = parse_kubernetes_version(client_version)
    server_minor = parse_kubernetes_version(args.server_version)
    if server_minor and ".".join(map(str, server_minor)) not in UPSTREAM_MINORS:
        doctor_check(
            checks,
            "server-target",
            "warn",
            f"server outside tested schema targets {', '.join(UPSTREAM_MINORS)}",
        )
    if not client_minor:
        doctor_check(
            checks, "kubectl-skew", "warn", f"could not parse kubectl client version {client_version}"
        )
    elif not server_minor:
        doctor_check(checks, "kubectl-skew", "warn", f"could not parse server version {args.server_version}")
    elif client_minor[0] != server_minor[0] or abs(client_minor[1] - server_minor[1]) > 1:
        doctor_check(
            checks,
            "kubectl-skew",
            "warn",
            f"client {client_version} may be outside one minor of server {args.server_version}",
        )
    else:
        doctor_check(
            checks,
            "kubectl-skew",
            "ok",
            f"client {client_version} is within one minor of server {args.server_version}",
        )
    return checks


def doctor(args: argparse.Namespace) -> int:
    checks = collect_doctor_checks(args)
    summary = doctor_summary(checks)

    if args.format == "json":
        write_json({"ok": summary != "failed", "summary": summary, "checks": checks}, "-")
        return 0 if summary != "failed" else 1

    print(f"doctor: {summary}")
    for check in checks:
        prefix = {"ok": "check", "warn": "warning", "fail": "failure"}[check["status"]]
        print(f"{prefix}: {check['id']}: {display(check['summary'])}")
    return 0 if summary != "failed" else 1
