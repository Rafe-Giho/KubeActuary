"""Offline adapters for captured policy reports. Unknown shapes never pass."""

from __future__ import annotations

import re

from .io import parse_json, sha256
from .model import attach

POLICIES = {
    "kyverno": "kyverno-policy",
    "opa": "opa-rego-policy",
    "kube-linter": "kube-linter-policy",
    "kube-score": "kube-score-policy",
    "pluto": "pluto-deprecated-api",
}


def entries(obj: dict, field: str, *, allow_empty: bool = False) -> list[dict]:
    rows = obj.get(field)
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError(f"invalid {field} list")
    if not rows and not allow_empty:
        raise ValueError(f"empty {field} list")
    return rows


def kyverno_findings(report: dict) -> int:
    outcomes = []
    for item in entries(report, "results"):
        if "result" in item and item.get("rule") and item.get("policy"):
            # Native OpenReports and PolicyReport rows.
            outcomes.append(item["result"])
        else:
            for resource in entries(item, "resources"):
                outcomes.extend(rule.get("result") for rule in entries(resource, "rules"))
    valid = ("pass", "warn", "skip", "fail", "error")
    if any(result not in valid for result in outcomes) or all(result == "skip" for result in outcomes):
        raise ValueError("missing or invalid Kyverno rule results")
    summary = report.get("summary", {})
    if not isinstance(summary, dict) or any(
        key in summary and (type(summary[key]) is not int or summary[key] != outcomes.count(key))
        for key in valid
    ):
        raise ValueError("inconsistent Kyverno summary")
    return sum(result in ("warn", "fail", "error") for result in outcomes)


def findings(tool: str, report: object, *, exit_code: int | None = None) -> int:
    if tool == "kube-score" and isinstance(report, list):
        report = {"objects": report}
    if not isinstance(report, dict) or any(report.get(k) for k in ("error", "errors", "Error", "Errors")):
        raise ValueError("invalid or failed report")
    count = 0
    if tool == "opa":
        for result in entries(report, "result"):
            for item in entries(result, "expressions"):
                value = item.get("value")
                query = item.get("text")
                if (
                    not isinstance(value, list)
                    or not isinstance(query, str)
                    or query.split(".")[-1] not in {"deny", "violations"}
                ):
                    raise ValueError("expected a deny or violations collection")
                count += len(value)
    elif tool == "kyverno":
        count = kyverno_findings(report)
    elif tool == "kube-linter":
        if "Summary" in report:
            summary = report["Summary"]
            if not isinstance(summary, dict) or summary.get("ChecksStatus") not in ("Passed", "Failed"):
                raise ValueError("invalid kube-linter summary")
            if summary["ChecksStatus"] == "Failed":
                return 1
            if "Reports" in report and report["Reports"] is None:
                return 0
        count = len(entries(report, "Reports", allow_empty=True))
    elif tool == "pluto":
        # Pluto omits empty items. A target alone cannot distinguish an
        # uneventful scan from an incomplete one without the process result.
        if set(report) == {"target-versions"} and type(exit_code) is int and exit_code == 0:
            targets = report["target-versions"]
            if (
                isinstance(targets, dict)
                and all(isinstance(value, str) and value for value in targets.values())
                and re.fullmatch(r"v[0-9]+\.[0-9]+\.[0-9]+", targets.get("k8s", ""))
            ):
                return 0
        count = len(entries(report, "items", allow_empty=True))
    elif tool == "kube-score":
        if "objects" in report and "results" in report:
            raise ValueError("ambiguous kube-score report")
        checked = False
        for obj in entries(report, "objects" if "objects" in report else "results"):
            for check in entries(obj, "checks"):
                if ("skipped" in check and "Skipped" in check) or ("grade" in check and "Grade" in check):
                    raise ValueError("ambiguous check")
                skipped = check.get("skipped", check.get("Skipped", False))
                if not isinstance(skipped, bool):
                    raise ValueError("invalid skip indicator")
                if skipped:
                    continue
                checked = True
                grade = check.get("grade", check.get("Grade"))
                if type(grade) not in (str, int) or grade not in (
                    1,
                    5,
                    7,
                    10,
                    "CRITICAL",
                    "WARNING",
                    "ALMOST_OK",
                    "OK",
                ):
                    raise ValueError("invalid grade")
                count += grade in (1, 5, "CRITICAL", "WARNING")
        if not checked:
            raise ValueError("no checks evaluated")
    else:
        raise ValueError("unsupported policy tool")
    return count


def collect_policy(
    capsule: dict, actor: str, tool: str, path: str, data: bytes, *, exit_code: int | None = None
) -> None:
    key = POLICIES[tool]
    if exit_code is not None and (type(exit_code) is not int or not 0 <= exit_code <= 255):
        raise ValueError("policy tool exit status must be between 0 and 255")
    try:
        count = findings(tool, parse_json(data), exit_code=exit_code)
        ok = count == 0
        reason = "policy-pass" if ok else "policy-fail"
        summary = f"{tool} reported {count} finding(s)"
    except ValueError:
        ok, reason, summary = False, "invalid-report", f"unsupported or incomplete {tool} report"
    if exit_code:
        ok, reason, summary = False, "policy-tool-failed", f"{tool} returned {exit_code}"
    attach(
        capsule,
        key,
        {
            "ok": ok,
            "actor": actor,
            "summary": summary,
            "collector": key,
            "reason": reason,
            "severity": "none" if ok else "error",
            "source": path,
            "sourceSha256": sha256(data),
            **({"exitCode": exit_code} if exit_code is not None else {}),
        },
    )
