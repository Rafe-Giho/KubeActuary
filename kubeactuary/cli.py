"""Command-line transport for the local capsule workflow."""

from __future__ import annotations

import argparse
import getpass
import os
import sys

from controller.reconcile import reconcile_status

from . import VERSION, admission, collectors, mcp
from .compatibility import PROVIDERS, compatibility
from .crd import ACTOR_TYPES, to_resource, yaml_dump
from .doctor import doctor
from .help import HELP_TOPICS, help_command
from .io import display, load_json, read_bytes, sha256, write_json, write_text
from .model import closed, decide, make_capsule, spec_digest
from .policy import POLICIES, collect_policy
from .targets import manifest_target, same_object
from .validation import require_valid, validate_capsule_document


def validate_capsule(args: argparse.Namespace) -> int:
    try:
        errors = validate_capsule_document(load_json(args.file))
    except (OSError, ValueError) as exc:
        errors = [{"path": "$", "message": str(exc)}]

    if args.format == "json":
        write_json({"ok": not errors, "file": args.file, "errors": errors}, "-")
        return 0 if not errors else 1

    if errors:
        print("validation: failed")
        for error in errors:
            print(f"validation-error: {display(error['path'])}: {display(error['message'])}")
        return 1

    print("validation: passed")
    return 0


def inspect_capsule(args: argparse.Namespace) -> int:
    capsule = require_valid(load_json(args.file))
    decision = decide(capsule)
    if args.format == "json":
        write_json({"spec": capsule["spec"], "decision": decision})
        return 0
    spec = capsule["spec"]
    target, risk = spec["target"], spec["risk"]
    attached = capsule["status"]["evidence"]
    print(f"id: {capsule['metadata']['id']}")
    print(f"recorded state: {capsule['status']['state']}")
    print(f"gate: {decision['gate']}")
    print(f"intent: {display(spec['intent'])}")
    print(f"actor: {display(spec['actor'])}")
    print(f"context: {display(spec.get('kubeContext') or '-')}")
    print(f"proposal: {display(spec.get('proposedCommand') or spec.get('manifestPath') or '-')}")
    print(
        display(
            "target: "
            f"verb={target.get('verb')} resource={target.get('resource')} "
            f"name={target.get('name')} namespace={target.get('namespace')} scope={target.get('scope')}"
        )
    )
    print(f"risk: {risk['level']}")
    for reason in risk["reasons"]:
        print(f"risk-reason: {display(reason)}")
    for error in decision["errors"]:
        print(f"reason: {display(error)}")
    print("required-evidence:")
    for item in spec.get("requiredEvidence", []):
        evidence_id = item.get("id")
        state = "attached" if evidence_id in attached else "missing"
        if evidence_id in decision["failedEvidence"] or attached.get(evidence_id, {}).get("ok") is False:
            state = "failed"
        print(f"- {evidence_id} [{state}]: {display(item['description'])}")
    return 0


def draft(args: argparse.Namespace) -> int:
    data = read_bytes(args.manifest) if args.manifest else None
    capsule = make_capsule(
        args.intent,
        args.actor,
        command=args.command,
        manifest=args.manifest,
        data=data,
        context=args.context,
        namespace=args.namespace,
        expires_at=args.expires_at,
        policies=tuple(POLICIES[p] for p in args.require_policy),
    )
    write_json(capsule, args.out)
    return 0


def demo(args: argparse.Namespace) -> int:
    write_json(
        make_capsule(
            "increase API capacity for checkout traffic",
            args.actor,
            context="demo",
            command="kubectl scale deployment checkout-api --replicas=6 -n prod",
        )
    )
    return 0


def digest_capsule(args: argparse.Namespace) -> int:
    print(spec_digest(require_valid(load_json(args.file))))
    return 0


def evidence(args: argparse.Namespace) -> int:
    if args.in_place and args.file == "-":
        raise ValueError("cannot update stdin in place")
    capsule = require_valid(load_json(args.file))
    if capsule["status"]["state"] == "executed":
        raise ValueError("cannot revise an executed capsule")
    if args.command_name == "attach-evidence":
        collectors.manual_evidence(
            capsule,
            args.id,
            args.actor,
            args.summary,
            ok=not args.fail,
            source=args.source,
            allow_extra=args.allow_extra,
        )
    elif args.collector_name == "auth":
        collectors.collect_auth(capsule, args.actor, args.kubectl)
    elif args.collector_name in ("dry-run", "diff"):
        key = "server-dry-run" if args.collector_name == "dry-run" else "diff"
        collectors.collect_manifest(capsule, args.actor, args.kubectl, key, args.manifest)
    elif args.collector_name == "rollback":
        collectors.collect_rollback(capsule, args.actor, args.command, args.manifest)
    elif args.collector_name == "health-plan":
        collectors.collect_health(capsule, args.actor)
    elif args.collector_name == "policy":
        collect_policy(
            capsule,
            args.actor,
            args.tool,
            args.report,
            read_bytes(args.report),
            exit_code=args.report_exit_code,
        )
    write_json(capsule, args.file if args.in_place else args.out)
    return 0


def check_manifest(path: str, spec: dict, *, rollback: bool) -> None:
    expected = spec["rollback"] if rollback else spec
    data = read_bytes(path)
    if sha256(data) != expected.get("manifestSha256"):
        raise ValueError(f"file does not match capsule: {path!r}")
    target = spec["target"]
    supplied = manifest_target(data, target.get("namespace"), spec.get("kubeContext"))
    if not same_object(target, supplied):
        raise ValueError("file does not match the reviewed object")
    if not rollback and any(target.get(k) != supplied[k] for k in ("apiVersion", "kind")):
        raise ValueError("file type differs from the reviewed manifest")


def decision(args: argparse.Namespace) -> int:
    try:
        capsule = load_json(args.file)
        result = decide(
            capsule,
            max_age=args.max_evidence_age,
            expected_digest=args.expect_digest,
            expected_receipt=args.expect_receipt,
        )
        # A valid snapshot can fail a receipt or evidence check. Still report
        # mismatched files so rollbackReady reflects the explicitly supplied plan.
        if "receiptDigest" in result:
            spec = capsule["spec"]
            for path, rollback in ((args.manifest, False), (args.rollback_manifest, True)):
                if path is not None:
                    try:
                        check_manifest(path, spec, rollback=rollback)
                    except (OSError, ValueError) as exc:
                        result.update(ok=False, gate="closed")
                        if rollback:
                            result["rollbackReady"] = False
                        result["errors"].append(str(exc))
    except (OSError, ValueError) as exc:
        result = closed([str(exc)])
    if args.format == "json":
        write_json(result)
    elif args.command_name == "verify":
        print("verification: passed" if result["ok"] else "verification: failed")
        for key in result["missingEvidence"]:
            print(f"missing-evidence: {key}")
        for key in result["failedEvidence"]:
            print(f"failed-evidence: {key}")
    else:
        print(f"gate: {result['gate']}")
        if "id" in result:
            print(f"id: {result['id']}")
            print(f"risk: {result['risk']}")
        if result["ok"]:
            print(f"command: {spec.get('proposedCommand') or spec.get('manifestPath')}")
        for key in result["missingEvidence"]:
            print(f"reason: missing evidence {key}")
        for key in result["failedEvidence"]:
            print(f"reason: failed evidence {key}")
    if args.format != "json":
        for error in result["errors"]:
            print(f"reason: {display(error)}")
    return 0 if result["ok"] else 1


def render_crd(args: argparse.Namespace) -> int:
    capsule = require_valid(load_json(args.file))
    if args.rollback_command and args.rollback_command != capsule["spec"]["rollback"].get("command"):
        raise ValueError("use collect rollback to bind the rollback plan before rendering")
    resource = to_resource(
        capsule,
        name=args.name,
        namespace=args.namespace,
        actor_type=args.actor_type,
        ttl=args.ttl_seconds_after_finished,
    )
    resource["status"] = reconcile_status(resource)
    if resource["status"]["gate"] == "Open" and not decide(capsule)["ok"]:
        raise ValueError("inconsistent capsule projection")
    if args.format == "json":
        write_json(resource, args.out)
    else:
        write_text("\n".join(yaml_dump(resource)), args.out)
    return 0


def admission_review(args: argparse.Namespace) -> int:
    capsule = require_valid(load_json(args.capsule))
    manifest = read_bytes(args.manifest)
    if args.serve is not None:
        admission.serve(args.serve, capsule, manifest, args.context)
        return 0
    response = admission.evaluate(load_json(args.review), capsule, manifest, args.context)
    write_json(response)
    return 0 if response["response"]["allowed"] else 1


def evidence_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("file", help="capsule file, or - for stdin")
    parser.add_argument("--actor", default=os.environ.get("USER") or getpass.getuser())
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--in-place", action="store_true")
    output.add_argument("--out", default="-")
    parser.set_defaults(func=evidence)


class Parser(argparse.ArgumentParser):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, allow_abbrev=False, **kwargs)


def build_parser() -> argparse.ArgumentParser:
    parser = Parser(
        description="Evidence-carrying operations for AI-assisted Kubernetes.",
        epilog=(
            "Run `kube-actuary help` for workflow help, or "
            "`kube-actuary help agents --format json` for machine-readable guidance."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"kube-actuary {VERSION}")
    sub = parser.add_subparsers(dest="command_name", required=True)

    draft_parser = sub.add_parser("draft", help="create an operation capsule draft")
    draft_parser.add_argument("--intent", required=True)
    source = draft_parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--command")
    source.add_argument("--manifest")
    draft_parser.add_argument("--require-policy", action="append", choices=POLICIES, default=[])
    draft_parser.add_argument("--expires-at", help="UTC expiration such as 2026-12-29T12:00:00Z")
    draft_parser.add_argument("--actor", default=os.environ.get("USER") or getpass.getuser())
    draft_parser.add_argument("--context")
    draft_parser.add_argument("--namespace")
    draft_parser.add_argument("--out", default="-")
    draft_parser.set_defaults(func=draft)

    inspect_parser = sub.add_parser("inspect", help="print a capsule summary")
    inspect_parser.add_argument("file")
    inspect_parser.add_argument("--format", choices=["text", "json"], default="text")
    inspect_parser.set_defaults(func=inspect_capsule)

    validate_parser = sub.add_parser("validate", help="validate capsule JSON structure")
    validate_parser.add_argument("file")
    validate_parser.add_argument("--format", choices=["text", "json"], default="text")
    validate_parser.set_defaults(func=validate_capsule)

    doctor_parser = sub.add_parser("doctor", help="check local runtime and kubectl client diagnostics")
    doctor_parser.add_argument("--kubectl", default="kubectl")
    doctor_parser.add_argument(
        "--server-version", help="optional Kubernetes server version for minor-skew hints"
    )
    doctor_parser.add_argument("--format", choices=["text", "json"], default="text")
    doctor_parser.set_defaults(func=doctor)

    compat = sub.add_parser("compatibility", help="plan checks or explicitly probe one Kubernetes context")
    compat.add_argument("--provider", choices=PROVIDERS, default="upstream", help="operator-supplied label")
    compat.add_argument("--context", required=True)
    compat.add_argument("--stage", choices=("install", "runtime"), default="runtime")
    compat.add_argument("--namespace", help="one capsule namespace, required for runtime checks")
    compat.add_argument("--status-writes", action="store_true", help="also query status patch authorization")
    compat.add_argument("--kubectl", default="kubectl")
    compat.add_argument("--run", action="store_true", help="contact the selected API server")
    compat.add_argument("--out", default="-")
    compat.set_defaults(func=compatibility)

    for name in ("gate", "verify"):
        check = sub.add_parser(name, help="evaluate required evidence and operation safeguards")
        check.add_argument("file")
        check.add_argument("--format", choices=["text", "json"], default="text")
        check.add_argument("--expect-digest", help="trusted local spec digest, including sha256: prefix")
        check.add_argument(
            "--expect-receipt", help="trusted digest of the entire capsule, including evidence"
        )
        check.add_argument("--max-evidence-age", type=int, help="maximum age of required evidence in seconds")
        check.add_argument("--manifest", help="check the current manifest against the reviewed bytes")
        check.add_argument("--rollback-manifest", help="check the current rollback file")
        check.set_defaults(func=decision)

    attach = sub.add_parser("attach-evidence", help="attach manual review or external evidence")
    evidence_arguments(attach)
    attach.add_argument("--id", required=True)
    attach.add_argument("--summary", required=True)
    attach.add_argument("--source")
    attach.add_argument("--fail", action="store_true", help="mark this evidence as failed")
    attach.add_argument("--allow-extra", action="store_true")

    collect = sub.add_parser("collect", help="collect safe evidence for a capsule")
    sources = collect.add_subparsers(dest="collector_name", required=True)
    for name in ("auth", "dry-run", "diff", "rollback", "health-plan", "policy"):
        collector = sources.add_parser(name, help=f"attach {name} evidence")
        evidence_arguments(collector)
        if name in ("auth", "dry-run", "diff"):
            collector.add_argument("--kubectl", default="kubectl")
        if name in ("dry-run", "diff"):
            collector.add_argument("--manifest")
        if name == "rollback":
            plan = collector.add_mutually_exclusive_group(required=True)
            plan.add_argument("--command")
            plan.add_argument("--manifest")
        if name == "policy":
            collector.add_argument("--tool", choices=POLICIES, required=True)
            collector.add_argument("--report", required=True)
            collector.add_argument("--report-exit-code", type=int, help="captured policy tool exit status")

    render_parser = sub.add_parser("render-crd", help="render a capsule as an OperationCapsule CRD object")
    render_parser.add_argument("file")
    render_parser.add_argument("--name")
    render_parser.add_argument("--namespace")
    render_parser.add_argument("--actor-type", default="ai-agent", choices=ACTOR_TYPES)
    render_parser.add_argument("--rollback-command")
    render_parser.add_argument("--ttl-seconds-after-finished", type=int)
    render_parser.add_argument("--out", default="-")
    render_parser.add_argument("--format", choices=["yaml", "json"], default="yaml")
    render_parser.set_defaults(func=render_crd)

    demo_parser = sub.add_parser("demo", help="print a sample high-risk capsule")
    demo_parser.add_argument("--actor", default="ai-agent")
    demo_parser.set_defaults(func=demo)

    digest_parser = sub.add_parser("digest", help="print deterministic capsule spec digest")
    digest_parser.add_argument("file")
    digest_parser.set_defaults(func=digest_capsule)

    review = sub.add_parser("admission-review", help="evaluate a local AdmissionReview with trusted inputs")
    mode = review.add_mutually_exclusive_group(required=True)
    mode.add_argument("--review", help="AdmissionReview JSON file, or - for stdin")
    mode.add_argument("--serve", type=int, metavar="PORT", help="run a loopback-only HTTP simulator")
    review.add_argument("--capsule", required=True)
    review.add_argument("--manifest", required=True, help="exact reviewed JSON manifest")
    review.add_argument("--context", required=True)
    review.set_defaults(func=admission_review)

    mcp_parser = sub.add_parser("mcp", help="serve local in-memory capsule tools over stdio")
    mcp_parser.set_defaults(func=lambda _: mcp.serve())

    help_parser = sub.add_parser(
        "help",
        help="show workflow, safety, evidence, or agent guidance",
        description="Show KubeActuary help in a human-readable or agent-readable form.",
    )
    help_parser.add_argument("topic", nargs="?", default="overview", choices=HELP_TOPICS)
    help_parser.add_argument("--format", choices=["text", "json"], default="text")
    help_parser.set_defaults(func=help_command)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (OSError, ValueError) as exc:
        print(f"error: {display(exc)}", file=sys.stderr)
        return 1
