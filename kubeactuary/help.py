"""CLI help and the machine-readable discovery contract."""

from __future__ import annotations

import argparse
from typing import Any

from . import VERSION
from .io import write_json, write_text
from .policy import POLICIES

HELP_SCHEMA_VERSION = "kube-actuary.help.v1"
HELP_COMPATIBILITY = {
    "schemaVersion": HELP_SCHEMA_VERSION,
    "introducedIn": "0.2.3",
    "backwardCompatibleUntil": "1.0.0",
    "requiredTopLevelFields": [
        "schemaVersion",
        "compatibility",
        "name",
        "version",
        "summary",
        "selectedTopic",
        "usage",
        "topics",
        "workflow",
        "safety",
        "commands",
        "evidence",
        "agentContract",
    ],
    "requiredCommandFields": [
        "name",
        "summary",
        "clusterAccess",
        "clusterWrites",
        "capsuleWrites",
        "examples",
    ],
}

HELP_TOPICS = ("overview", "workflow", "commands", "evidence", "safety", "agents", "all")

COMMAND_HELP: list[dict[str, Any]] = [
    {
        "name": "draft",
        "summary": "Create an OperationCapsule draft from a command or manifest.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": True,
        "examples": [
            'python3 bin/kube-actuary draft --intent "inspect pods" --command "kubectl get pods -n default"',
            'python3 bin/kube-actuary draft --intent "apply demo config" --manifest examples/configmap-demo.yaml --context demo',
        ],
    },
    {
        "name": "inspect",
        "summary": "Print capsule target, risk, state, and evidence status.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["python3 bin/kube-actuary inspect capsule.json"],
    },
    {
        "name": "validate",
        "summary": "Validate capsule JSON structure without contacting the cluster.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": [
            "python3 bin/kube-actuary validate capsule.json",
            "python3 bin/kube-actuary validate capsule.json --format json",
        ],
    },
    {
        "name": "doctor",
        "summary": "Check local runtime dependencies and kubectl version hints.",
        "clusterAccess": "kubectl version --client=true -o json",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": [
            "python3 bin/kube-actuary doctor",
            "python3 bin/kube-actuary doctor --kubectl /path/to/kubectl --server-version v1.38.0",
        ],
    },
    {
        "name": "compatibility",
        "summary": "Print a plan. Only --run contacts an explicitly named context.",
        "clusterAccess": "with --run only, version and explain or CRD dry-run, plus scoped auth checks for runtime",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["kube-actuary compatibility --provider eks --context review --namespace default"],
    },
    {
        "name": "attach-evidence",
        "summary": "Attach manual or external evidence to a capsule.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": True,
        "examples": [
            'python3 bin/kube-actuary attach-evidence capsule.json --id owner-approval --summary "approved" --actor reviewer --out capsule.approved.json'
        ],
    },
    {
        "name": "collect auth",
        "summary": "Attach kubectl auth can-i evidence without running the proposed operation.",
        "clusterAccess": "kubectl auth can-i",
        "clusterWrites": False,
        "capsuleWrites": True,
        "evidence": ["read-auth", "write-auth"],
        "examples": ["python3 bin/kube-actuary collect auth capsule.json --out capsule.with-auth.json"],
    },
    {
        "name": "collect dry-run",
        "summary": "Attach server-side dry-run evidence for a manifest-based operation.",
        "clusterAccess": "kubectl apply --dry-run=server -f -",
        "clusterWrites": False,
        "capsuleWrites": True,
        "evidence": ["server-dry-run"],
        "examples": [
            "python3 bin/kube-actuary collect dry-run capsule.json --manifest manifest.yaml --out capsule.with-dry-run.json"
        ],
    },
    {
        "name": "collect diff",
        "summary": "Attach kubectl diff evidence for a manifest-based operation.",
        "clusterAccess": "kubectl diff -f -",
        "clusterWrites": False,
        "capsuleWrites": True,
        "evidence": ["diff"],
        "examples": [
            "python3 bin/kube-actuary collect diff capsule.json --manifest manifest.yaml --out capsule.with-diff.json"
        ],
    },
    {
        "name": "collect rollback",
        "summary": "Attach an explicit rollback command or rollback manifest hash.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": True,
        "evidence": ["rollback"],
        "examples": [
            'python3 bin/kube-actuary collect rollback capsule.json --command "kubectl rollout undo deployment app -n default"',
            "python3 bin/kube-actuary collect rollback capsule.json --manifest examples/configmap-demo.rollback.yaml",
        ],
    },
    {
        "name": "collect health-plan",
        "summary": "Attach the declared post-change check plan without polling the cluster.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": True,
        "evidence": ["post-checks"],
        "examples": [
            "python3 bin/kube-actuary collect health-plan capsule.json --out capsule.with-health.json"
        ],
    },
    {
        "name": "collect policy",
        "summary": "Evaluate a captured report for a policy required at draft time.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": True,
        "evidence": list(POLICIES.values()),
        "examples": [
            "kube-actuary collect policy capsule.json --tool opa --report opa.json",
            'kube-actuary collect policy capsule.json --tool pluto --report pluto.json --report-exit-code "$PLUTO_EXIT"',
        ],
    },
    {
        "name": "admission-review",
        "summary": "Simulate an AdmissionReview with a trusted local capsule and JSON manifest.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": [
            "kube-actuary admission-review --review review.json --capsule op.json --manifest object.json --context demo"
        ],
    },
    {
        "name": "mcp",
        "summary": "Serve five in-memory proposal and decision tools over stdio.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["kube-actuary mcp"],
    },
    {
        "name": "verify",
        "summary": "Return success only when all required evidence is present and successful.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["python3 bin/kube-actuary verify capsule.json"],
    },
    {
        "name": "gate",
        "summary": "Recompute an advisory decision. The caller retains responsibility for authorization.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["python3 bin/kube-actuary gate capsule.json --format json --max-evidence-age 3600"],
    },
    {
        "name": "render-crd",
        "summary": "Render a local capsule as an OperationCapsule CRD object.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["python3 bin/kube-actuary render-crd capsule.json --name my-op --namespace default"],
    },
    {
        "name": "digest",
        "summary": "Print a deterministic SHA-256 digest over capsule identity and spec.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["python3 bin/kube-actuary digest capsule.json"],
    },
    {
        "name": "demo",
        "summary": "Print a sample high-risk capsule.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": ["python3 bin/kube-actuary demo"],
    },
    {
        "name": "help",
        "summary": "Print human-readable help or agent-readable JSON help.",
        "clusterAccess": "none",
        "clusterWrites": False,
        "capsuleWrites": False,
        "examples": [
            "python3 bin/kube-actuary help workflow",
            "python3 bin/kube-actuary help agents --format json",
        ],
    },
]

WORKFLOW_HELP = [
    "Draft one command or manifest with an explicit namespace for namespaced actions and context for changes.",
    "Inspect the parsed target, risk, and required evidence.",
    "Use trusted collectors for auth, diff and dry-run. Record rollback and health plans locally.",
    "Import required policy reports and record independent approvals after reviewing the final plan.",
    "Use verify or gate to check evidence, freshness, reviewed files and a protected receipt digest.",
    "Hand the reviewed capsule to a human or separate delivery system.",
]

SAFETY_HELP = [
    "KubeActuary does not execute the proposed Kubernetes write.",
    "collect auth runs kubectl auth can-i.",
    "collect dry-run uses kubectl apply --dry-run=server -f - with the reviewed bytes on stdin.",
    "collect diff uses kubectl diff -f - and accepts exit 0 and 1. Raw diff output is discarded.",
    "Use a trusted kubectl and kubeconfig. Credential plugins may run during preflight.",
    "doctor runs kubectl version --client=true -o json for local client diagnostics only.",
    "compatibility --run requires an explicit context and only checks the selected stage.",
    "Rollback, health plans, policy import, admission simulation, MCP and local review never call kubectl.",
    "A recorded actor is a label. Check identity separately and pin the full receipt before handoff.",
    "When no manifest is available, dry-run and diff attach failed inapplicable evidence instead of running imperative writes.",
]


def help_payload(selected_topic: str) -> dict[str, Any]:
    return {
        "schemaVersion": HELP_SCHEMA_VERSION,
        "compatibility": HELP_COMPATIBILITY,
        "name": "kube-actuary",
        "version": VERSION,
        "summary": "Evidence-carrying operations for AI-assisted Kubernetes.",
        "selectedTopic": selected_topic,
        "usage": [
            "kube-actuary <command> [flags]",
            "kubectl actuary <command> [flags]",
            "kube-actuary help [topic] [--format text|json]",
        ],
        "topics": list(HELP_TOPICS),
        "workflow": WORKFLOW_HELP,
        "safety": SAFETY_HELP,
        "commands": COMMAND_HELP,
        "evidence": [
            {"id": "intent", "requiredFor": "all capsules", "description": "the intent was reviewed"},
            {
                "id": "parsed-target",
                "requiredFor": "all capsules",
                "description": "the parsed target was reviewed",
            },
            {
                "id": "read-auth",
                "requiredFor": "read-only capsules",
                "description": "kubectl auth can-i proves read permission",
            },
            {
                "id": "write-auth",
                "requiredFor": "mutating capsules",
                "description": "kubectl auth can-i proves write permission",
            },
            {
                "id": "server-dry-run",
                "requiredFor": "mutating capsules",
                "description": "server-side dry-run succeeds",
            },
            {
                "id": "diff",
                "requiredFor": "mutating capsules",
                "description": "diff or external imperative review is attached",
            },
            {
                "id": "rollback",
                "requiredFor": "mutating capsules",
                "description": "rollback command or manifest is attached",
            },
            {
                "id": "post-checks",
                "requiredFor": "mutating capsules",
                "description": "post-change health checks are declared",
            },
            {
                "id": "blast-radius",
                "requiredFor": "high or critical risk",
                "description": "affected resources are enumerated",
            },
            {
                "id": "owner-approval",
                "requiredFor": "high or critical risk",
                "description": "owner approval is attached",
            },
            {
                "id": "second-approval",
                "requiredFor": "critical risk",
                "description": "independent second approval is attached",
            },
            {
                "id": "maintenance-window",
                "requiredFor": "critical risk",
                "description": "approved execution window is attached",
            },
            *[
                {
                    "id": key,
                    "requiredFor": f"draft --require-policy {tool}",
                    "description": f"passing {tool} report",
                }
                for tool, key in POLICIES.items()
            ],
        ],
        "agentContract": {
            "defaultOutput": "Most commands print text. draft and evidence commands can write JSON capsules with --out.",
            "decisionSchema": "kube-actuary.decision.v1",
            "structuredDecision": "kube-actuary gate capsule.json --format json",
            "structuredHelp": "Use kube-actuary help agents --format json.",
            "safeClusterCommands": [
                "kubectl version --client=true -o json",
                "kubectl version -o json --context <context>",
                "kubectl explain operationcapsule.spec.proposedAction ...",
                "kubectl auth can-i ...",
                "kubectl apply --dry-run=server -f -",
                "kubectl diff -f -",
            ],
            "neverExecutes": [
                "the capsule spec.proposedCommand",
                "kubectl scale",
                "kubectl delete",
                "kubectl apply without --dry-run=server",
                "interactive kubectl exec/attach/port-forward/proxy/debug",
            ],
            "exitCodes": {
                "verify": {
                    "0": "all required evidence is present and successful",
                    "1": "missing or failed evidence",
                },
                "validate": {"0": "capsule structure is valid", "1": "capsule structure is invalid"},
                "doctor": {
                    "0": "local checks passed or produced warnings",
                    "1": "a required local check failed",
                },
                "gate": {"0": "gate is open", "1": "gate is closed"},
                "collect": {
                    "0": "evidence was attached, even when the evidence itself is failed or inapplicable"
                },
            },
        },
    }


def command_line(command: dict[str, Any]) -> str:
    return f"  {command['name'] + ':':<22} {command['summary']}"


def format_bullets(lines: list[str]) -> list[str]:
    return [f"  {line}" for line in lines]


def command_group(names: set[str]) -> list[dict[str, Any]]:
    return [command for command in COMMAND_HELP if command["name"] in names]


def render_overview_help() -> str:
    core = command_group(
        {
            "draft",
            "inspect",
            "validate",
            "doctor",
            "attach-evidence",
            "verify",
            "gate",
            "render-crd",
            "digest",
        }
    )
    collectors = command_group(
        {
            "collect auth",
            "collect dry-run",
            "collect diff",
            "collect rollback",
            "collect health-plan",
            "collect policy",
        }
    )
    additional = command_group({"demo", "help", "mcp", "admission-review", "compatibility"})
    lines = [
        "Evidence-carrying operations for AI-assisted Kubernetes.",
        "",
        "USAGE",
        "  kube-actuary <command> [flags]",
        "  kubectl actuary <command> [flags]",
        "",
        "CORE COMMANDS",
        *[command_line(command) for command in core],
        "",
        "COLLECTOR COMMANDS",
        *[command_line(command) for command in collectors],
        "",
        "ADDITIONAL COMMANDS",
        *[command_line(command) for command in additional],
        "",
        "HELP TOPICS",
        "  workflow:              End-to-end capsule flow",
        "  commands:              Full command reference",
        "  evidence:              Required evidence ids and meanings",
        "  safety:                What the CLI may and may not execute",
        "  agents:                Machine-readable usage contract",
        "  all:                   Full help bundle",
        "",
        "FLAGS",
        "  --help                 Show argparse help for a command",
        "  --version              Show kube-actuary version",
        "",
        "EXAMPLES",
        '  kube-actuary draft --intent "inspect pods" --command "kubectl get pods -n default"',
        "  kube-actuary collect auth capsule.json --out capsule.with-auth.json",
        "  kube-actuary gate capsule.with-evidence.json",
        "  kube-actuary help agents --format json",
        "",
        "SAFETY MODEL",
        "  The CLI collects evidence and opens/closes a gate. It does not execute proposed writes.",
        "",
        "LEARN MORE",
        "  Use `kube-actuary <command> --help` for command flags.",
        "  Use `kube-actuary help <topic>` for workflow, evidence, safety, or agent guidance.",
    ]
    return "\n".join(lines) + "\n"


def render_workflow_help() -> str:
    lines = [
        "WORKFLOW",
        *[f"  {index}. {step}" for index, step in enumerate(WORKFLOW_HELP, start=1)],
        "",
        "TYPICAL COMMAND PATH",
        "  draft -> inspect -> collect/attach evidence -> verify -> gate -> external execution path",
        "",
        "EXAMPLES",
        '  kube-actuary draft --intent "apply demo config" --manifest examples/configmap-demo.yaml --context demo --out capsule.json',
        "  kube-actuary attach-evidence capsule.json --id intent --summary reviewed --actor owner --in-place",
        "  kube-actuary attach-evidence capsule.json --id parsed-target --summary reviewed --actor owner --in-place",
        "  kube-actuary collect auth capsule.json --out capsule.auth.json",
        "  kube-actuary collect dry-run capsule.auth.json --out capsule.dry-run.json",
        "  kube-actuary collect diff capsule.dry-run.json --out capsule.diff.json",
        "  kube-actuary collect rollback capsule.diff.json --manifest examples/configmap-demo.rollback.yaml --out capsule.rollback.json",
        "  kube-actuary collect health-plan capsule.rollback.json --out capsule.ready.json",
        "  kube-actuary gate capsule.ready.json --manifest examples/configmap-demo.yaml --rollback-manifest examples/configmap-demo.rollback.yaml --format json",
    ]
    return "\n".join(lines) + "\n"


def render_commands_help() -> str:
    lines = ["COMMANDS"]
    lines.extend(command_line(command) for command in COMMAND_HELP)
    lines.extend(
        [
            "",
            "COMMAND DETAILS",
        ]
    )
    for command in COMMAND_HELP:
        lines.append(f"  {command['name']}")
        lines.append(f"    cluster access: {command['clusterAccess']}")
        lines.append(f"    cluster writes: {str(command['clusterWrites']).lower()}")
        lines.append(f"    capsule writes: {str(command['capsuleWrites']).lower()}")
        if command.get("evidence"):
            lines.append(f"    evidence: {', '.join(command['evidence'])}")
    return "\n".join(lines) + "\n"


def render_evidence_help() -> str:
    payload = help_payload("evidence")
    lines = [
        "EVIDENCE IDS",
        *[
            f"  {item['id'] + ':':<22} {item['description']} ({item['requiredFor']})"
            for item in payload["evidence"]
        ],
        "",
        "GATE RULE",
        "  gate checks structure, minimum requirements, bound successful records, rollback and expiry.",
        "  failed required evidence blocks the gate.",
    ]
    return "\n".join(lines) + "\n"


def render_safety_help() -> str:
    lines = [
        "SAFETY MODEL",
        *format_bullets(SAFETY_HELP),
        "",
        "SAFE CLUSTER CALLS",
        "  kubectl version --client=true -o json",
        "  kubectl auth can-i ...",
        "  kubectl apply --dry-run=server -f -",
        "  kubectl diff -f -",
        "",
        "NEVER EXECUTED BY KUBEACTUARY",
        "  spec.proposedCommand",
        "  kubectl scale/delete/apply without server dry-run",
        "  interactive exec/attach/port-forward/proxy/debug",
    ]
    return "\n".join(lines) + "\n"


def render_agents_help() -> str:
    payload = help_payload("agents")
    contract = payload["agentContract"]
    lines = [
        "AGENT CONTRACT",
        f"  schema version: {payload['schemaVersion']}",
        f"  structured help: {contract['structuredHelp']}",
        f"  default output: {contract['defaultOutput']}",
        "",
        "RECOMMENDED AGENT FLOW",
        "  1. Run `kube-actuary help agents --format json` once and cache the contract.",
        "  2. Draft a capsule and inspect the target and risk.",
        "  3. Obtain evidence through trusted collectors and reviewers.",
        "  4. Treat `gate` exit 0 as advisory. Preserve independent authorization controls.",
        "",
        "JSON CONTRACT FIELDS",
        "  commands[].clusterWrites says whether the command writes to the cluster.",
        "  commands[].clusterAccess says which cluster call, if any, the command may run.",
        "  compatibility.requiredCommandFields lists fields agents can rely on.",
        "  agentContract.neverExecutes lists operations the CLI refuses to run.",
        "  agentContract.exitCodes lists stable success/failure meanings.",
    ]
    return "\n".join(lines) + "\n"


def render_help_text(topic: str) -> str:
    if topic == "all":
        return (
            "\n\n".join(
                [
                    render_overview_help().rstrip(),
                    render_workflow_help().rstrip(),
                    render_commands_help().rstrip(),
                    render_evidence_help().rstrip(),
                    render_safety_help().rstrip(),
                    render_agents_help().rstrip(),
                ]
            )
            + "\n"
        )
    renderers = {
        "overview": render_overview_help,
        "workflow": render_workflow_help,
        "commands": render_commands_help,
        "evidence": render_evidence_help,
        "safety": render_safety_help,
        "agents": render_agents_help,
    }
    return renderers[topic]()


def help_command(args: argparse.Namespace) -> int:
    if args.format == "json":
        write_json(help_payload(args.topic), "-")
        return 0
    write_text(render_help_text(args.topic), "-")
    return 0
