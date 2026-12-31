"""Functional invariants shared by command-line, controller and agent consumers."""

import json
import subprocess
import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from itertools import product
from pathlib import Path
from unittest.mock import patch

from controller.reconcile import reconcile_status
from kubeactuary import ROOT, collectors
from kubeactuary.crd import from_resource, to_resource, yaml_scalar
from kubeactuary.io import parse_json, read_bytes, write_json
from kubeactuary.model import (
    attach,
    binding,
    decide,
    make_capsule,
    operation_digest,
    spec_digest,
)
from kubeactuary.targets import manifest_target, parse_command
from kubeactuary.validation import validate_capsule_document


def example(name="apply-configmap.preflight"):
    return json.loads((ROOT / "examples" / f"{name}.capsule.json").read_text())


class ContractTests(unittest.TestCase):
    def test_all_read_and_manifest_evidence_combinations(self):
        for name in ("read-pods.verified", "apply-configmap.preflight"):
            original = example(name)
            keys = [item["id"] for item in original["spec"]["requiredEvidence"]]
            for outcomes in product((None, False, True), repeat=len(keys)):
                capsule = deepcopy(original)
                records = capsule["status"]["evidence"]
                for key, outcome in zip(keys, outcomes, strict=True):
                    if outcome is None:
                        del records[key]
                    else:
                        records[key]["ok"] = outcome
                result = decide(capsule)
                state = reconcile_status(to_resource(capsule))
                self.assertIs(result["ok"], all(outcomes), (name, outcomes))
                self.assertIs(result["executionAllowed"], False)
                self.assertEqual(state["gate"].lower(), result["gate"], (name, outcomes))
                for field in ("missingEvidence", "failedEvidence"):
                    self.assertEqual(state[field], result[field], (name, outcomes))

    def test_public_examples_agree_with_reconciliation(self):
        for path in (ROOT / "examples").glob("*.capsule.json"):
            with self.subTest(path=path):
                capsule = json.loads(path.read_text())
                self.assertEqual(validate_capsule_document(capsule), [])
                expected = path.name in {
                    "read-pods.verified.capsule.json",
                    "apply-configmap.preflight.capsule.json",
                }
                result = decide(capsule)
                self.assertIs(result["ok"], expected)
                self.assertIs(result["executionAllowed"], False)
                crd = to_resource(capsule)
                state = reconcile_status(crd)
                self.assertEqual(state["gate"].lower(), result["gate"])
                self.assertEqual(state["digest"], operation_digest(capsule))
                self.assertEqual(state["digest"], operation_digest(from_resource(crd)))
                self.assertEqual(
                    crd["metadata"]["annotations"]["kubeactuary.dev/capsule-digest"], spec_digest(capsule)
                )
                for field in ("missingEvidence", "failedEvidence"):
                    self.assertEqual(result[field], state[field])

    def test_every_requirement_is_mandatory_and_typed(self):
        capsule = example()
        for key in capsule["status"]["evidence"]:
            for ok in (None, False, "true", 1, 0, [], {}):
                with self.subTest(key=key, ok=ok):
                    bad = deepcopy(capsule)
                    record = bad["status"]["evidence"][key]
                    if ok is None:
                        del record["ok"]
                    else:
                        record["ok"] = ok
                    self.assertFalse(decide(bad)["ok"])
            for field in ("actor", "attachedAt", "summary", "subjectDigest"):
                bad = deepcopy(capsule)
                del bad["status"]["evidence"][key][field]
                self.assertFalse(decide(bad)["ok"])
            bad = deepcopy(capsule)
            bad["spec"]["requiredEvidence"] = [r for r in bad["spec"]["requiredEvidence"] if r["id"] != key]
            self.assertFalse(decide(bad)["ok"])
            bad = deepcopy(capsule)
            bad["status"]["evidence"][key]["inapplicable"] = True
            self.assertFalse(decide(bad)["ok"])

    def test_invalid_input_never_opens(self):
        for obj in (
            None,
            [],
            {},
            1,
            "capsule",
            {"spec": {"requiredEvidence": []}},
            {"status": {"state": "verified"}},
        ):
            self.assertFalse(decide(obj)["ok"])
        for text in (
            '{"ok":1,"ok":true}',
            '{"x":{"y":false,"y":true}}',
            "NaN",
            "Infinity",
            "1e999",
            r'"\ud800"',
            "[" * 2000 + "]" * 2000,
        ):
            with self.assertRaises(ValueError):
                parse_json(text)

    def test_duplicate_and_stale_records_close(self):
        c = example()
        c["spec"]["requiredEvidence"].append(c["spec"]["requiredEvidence"][0])
        self.assertFalse(decide(c)["ok"])
        resource = to_resource(example())
        resource["spec"]["evidence"].append(resource["spec"]["evidence"][0])
        self.assertEqual(reconcile_status(resource)["gate"], "Closed")
        for path, new in (
            (("metadata", "id"), "opcap-changed"),
            (("spec", "intent"), "other"),
            (("spec", "actor"), "other"),
            (("spec", "kubeContext"), "prod"),
            (("spec", "target", "namespace"), "prod"),
            (("spec", "target", "scope"), "cluster"),
            (("spec", "target", "modifiesCluster"), False),
            (("spec", "risk", "level"), "low"),
            (("spec", "rollback", "provided"), False),
            (("spec", "rollback", "manifestSha256"), "0" * 64),
            (("spec", "rollback", "required"), False),
            (("spec", "postChecks"), []),
            (("spec", "manifestSha256"), "0" * 64),
            (("status", "state"), "executed"),
            (("status", "evidence", "diff", "sourceSha256"), "0" * 64),
            (("status", "evidence", "write-auth", "exitCode"), 1),
            (("status", "evidence", "server-dry-run", "exitCode"), 7),
        ):
            with self.subTest(path=path):
                bad = example()
                node = bad
                for part in path[:-1]:
                    node = node[part]
                node[path[-1]] = new
                self.assertFalse(decide(bad)["ok"])

    def test_approvals_are_independent_and_bound_to_rollback(self):
        c = example()
        c["spec"]["risk"]["level"] = "critical"
        for key in ("blast-radius", "owner-approval", "second-approval", "maintenance-window"):
            c["spec"]["requiredEvidence"].append({"id": key, "description": key})
        for key, item in c["status"]["evidence"].items():
            item["subjectDigest"] = binding(c, key)
        for key in ("blast-radius", "owner-approval", "second-approval", "maintenance-window"):
            collectors.manual_evidence(c, key, "reviewer", "confirmed", ok=True)
        self.assertEqual(decide(c)["failedEvidence"], ["second-approval"])
        collectors.manual_evidence(c, "second-approval", "CI", "confirmed", ok=True)
        self.assertFalse(decide(c)["ok"])
        collectors.manual_evidence(c, "second-approval", "second", "confirmed", ok=True)
        self.assertTrue(decide(c)["ok"])
        collectors.collect_rollback(c, "ci", "kubectl delete configmap kubeactuary-demo -n default", None)
        self.assertIn("owner-approval", decide(c)["failedEvidence"])
        self.assertNotIn("manifestSha256", c["spec"]["rollback"])
        self.assertNotIn("manifestPath", c["spec"]["rollback"])

    def test_rollback_must_be_for_the_reviewed_object(self):
        c = example()
        before = deepcopy(c)
        for command in (
            "kubectl delete configmap other -n default",
            "kubectl delete cm kubeactuary-demo -n prod",
            "kubectl delete secrets kubeactuary-demo -n default",
            "kubectl delete cm kubeactuary-demo --context other",
            "kubectl delete cm --all",
            "kubectl get cm kubeactuary-demo",
            "echo rolled-back",
        ):
            with self.assertRaises(ValueError):
                collectors.collect_rollback(c, "ci", command, None)
            self.assertEqual(c, before)
        command = "kubectl delete cm/kubeactuary-demo --context demo -n default"
        collectors.collect_rollback(c, "ci", command, None)
        self.assertTrue(decide(c)["ok"])
        self.assertEqual(reconcile_status(to_resource(c))["gate"], "Open")
        c["spec"]["rollback"]["command"] = "kubectl delete cm other -n default"
        c["status"]["evidence"]["rollback"]["subjectDigest"] = binding(c, "rollback")
        self.assertFalse(decide(c)["rollbackReady"])
        with self.assertRaises(ValueError):
            collectors.collect_rollback(
                example("scale-prod-deployment"),
                "ci",
                None,
                str(ROOT / "examples/configmap-demo.rollback.yaml"),
            )

    def test_contradictory_collectors_fail_in_both_representations(self):
        for key in ("server-dry-run", "diff", "post-checks", "rollback", "write-auth"):
            c = example()
            c["status"]["evidence"][key]["reason"] = "command-failed"
            self.assertEqual(decide(c)["failedEvidence"], [key])
            self.assertEqual(reconcile_status(to_resource(c))["failedEvidence"], [key])
        c = example()
        c["status"]["evidence"]["intent"]["severity"] = "critical"
        self.assertFalse(decide(c)["ok"])

    def test_external_review_cannot_override_a_failed_process_result(self):
        c = example("scale-prod-deployment")
        with tempfile.TemporaryDirectory() as directory:
            report = Path(directory) / "report.txt"
            report.write_text("independent review of the proposed scale operation")
            for key in ("server-dry-run", "diff"):
                collectors.manual_evidence(c, key, "reviewer", "checked", ok=True, source=str(report))
                self.assertNotIn(key, decide(c)["failedEvidence"])
                self.assertNotIn(key, reconcile_status(to_resource(c))["failedEvidence"])
                for field, value in (("exitCode", 7), ("reason", "command-failed"), ("diffFound", True)):
                    record = c["status"]["evidence"][key]
                    record[field] = value
                    self.assertIn(key, decide(c)["failedEvidence"])
                    self.assertIn(key, reconcile_status(to_resource(c))["failedEvidence"])
                    del record[field]

    def test_receipt_pin_covers_evidence_outside_spec(self):
        c = example()
        original = decide(c)
        c["status"]["evidence"]["intent"]["actor"] = "changed"
        result = decide(c, expected_receipt=original["receiptDigest"])
        self.assertFalse(result["ok"])
        self.assertEqual(original["digest"], result["digest"])
        self.assertNotEqual(original["receiptDigest"], result["receiptDigest"])

    def test_device_allocation_is_high_risk(self):
        doc = {
            "apiVersion": "resource.k8s.io/v1",
            "kind": "ResourceClaim",
            "metadata": {"name": "batch-gpu", "namespace": "training"},
        }
        c = make_capsule(
            "allocate", "agent", data=json.dumps(doc).encode(), manifest="gpu.json", context="lab"
        )
        self.assertEqual(c["spec"]["risk"]["level"], "high")
        self.assertIn("owner-approval", decide(c)["missingEvidence"])
        self.assertEqual(c["spec"]["target"]["resource"], "resourceclaims.resource.k8s.io")

    def test_gateway_and_inference_changes_need_owner_review(self):
        for kind, plural in (
            ("InferencePool", "inferencepools"),
            ("HTTPRoute", "httproutes"),
            ("GRPCRoute", "grpcroutes"),
            ("Gateway", "gateways"),
            ("GatewayClass", "gatewayclasses"),
        ):
            group = ("inference" if kind == "InferencePool" else "gateway") + ".networking.k8s.io"
            metadata = {"name": "model"}
            if kind != "GatewayClass":
                metadata["namespace"] = "team"
            doc = {"apiVersion": f"{group}/v1", "kind": kind, "metadata": metadata}
            c = make_capsule(
                "route", "agent", data=json.dumps(doc).encode(), manifest="route.json", context="lab"
            )
            target = c["spec"]["target"]
            self.assertEqual(target["scope"], "cluster" if kind == "GatewayClass" else "namespace")
            self.assertEqual(collectors.permissions(target)[1], ["create", f"{plural}.{group}"])
            self.assertIn("owner-approval", decide(c)["missingEvidence"])
        self.assertEqual(parse_command("kubectl get gatewayclass")["scope"], "cluster")

    def test_age_and_digest_pins(self):
        c = example()
        now = datetime(2026, 7, 5, 0, 10, tzinfo=timezone.utc)
        self.assertTrue(decide(c, now=now, max_age=600, expected_digest=spec_digest(c))["ok"])
        self.assertFalse(decide(c, now=now, max_age=1)["ok"])
        self.assertFalse(decide(c, now=now, expected_digest="sha256:" + "0" * 64)["ok"])
        self.assertFalse(decide(c, now=now - timedelta(days=1))["ok"])
        c["spec"]["expiresAt"] = "2026-07-05T00:10:00Z"
        self.assertTrue(decide(c, now=now)["expired"])
        self.assertEqual(reconcile_status(to_resource(c))["phase"], "Expired")

    def test_technical_evidence_cannot_be_replaced_by_prose(self):
        c = example()
        for key in collectors.TECHNICAL:
            with self.assertRaises(ValueError):
                collectors.manual_evidence(c, key, "reviewer", "asserted", ok=True)
        before = spec_digest(c)
        attach(c, "intent", {"actor": "owner", "summary": "confirmed", "ok": True})
        self.assertEqual(spec_digest(c), before)
        self.assertIn("previousDigest", c["status"]["observations"][-1])

    def test_target_and_authorization(self):
        cases = (
            ("kubectl get pods -n dev", [["list", "pods"]]),
            ("kubectl --namespace=dev get pod/demo", [["get", "pod/demo"]]),
            ("kubectl get pods -w -n=dev", [["list", "pods"], ["watch", "pods"]]),
            ("kubectl logs demo -ndev", [["get", "pods/demo"], ["get", "pods/demo", "--subresource=log"]]),
            (
                "kubectl delete deployment/demo --context=lab -n dev",
                [["get", "deployment/demo"], ["delete", "deployment/demo"]],
            ),
        )
        for command, expected in cases:
            target = parse_command(command)
            self.assertEqual(target["namespace"], "dev")
            self.assertEqual(collectors.permissions(target), expected)
        scale = parse_command("kubectl --context lab scale deployment/demo --replicas=3 -n prod")
        self.assertIn(["update", "deployment/demo", "--subresource=scale"], collectors.permissions(scale))
        self.assertEqual(parse_command("kubectl get nodes -A")["scope"], "cluster")
        unknown = parse_command("kubectl get unrecognized -n default")
        self.assertEqual(unknown["scope"], "unknown")
        self.assertEqual(collectors.permissions(unknown), [])
        for command in (
            "kubectl unsafe-plugin",
            "kubectl get pods -n dev --namespace prod",
            "kubectl get pods && echo ignored",
            "kubectl get pods --as=other",
            "sh -c something",
        ):
            with self.assertRaises(ValueError):
                parse_command(command)

    def test_logs_checks_the_pod_even_when_its_name_is_a_resource_alias(self):
        for args in ("pod worker", "pod -c worker", "pod --container=worker", "pods/pod worker"):
            with self.subTest(args=args):
                target = parse_command(f"kubectl logs {args} -n dev")
                self.assertEqual(target["namespace"], "dev")
                self.assertEqual(
                    collectors.permissions(target),
                    [["get", "pods/pod"], ["get", "pods/pod", "--subresource=log"]],
                )
        for args in (
            "logs pod worker -c other",
            "logs pod --container=bad.name",
            "logs pod -l app=worker",
            "logs pod -A",
            "get pods/pod -c worker",
            "get pods/pod -A",
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                parse_command(f"kubectl {args}")

    def test_yaml_escapes_line_breaks_without_splitting_unicode(self):
        text = "검토 🚀\x7f\x85\u2028\u2029\ufeff\ufffe\uffff"
        rendered = yaml_scalar(text)
        self.assertEqual(rendered, r'"검토 🚀\u007f\u0085\u2028\u2029\ufeff\ufffe\uffff"')
        self.assertEqual(json.loads(rendered), text)

    def test_manifest_requires_one_unambiguous_target(self):
        data = (ROOT / "examples/configmap-demo.yaml").read_bytes()
        expected = manifest_target(data, "default", "demo")
        self.assertEqual(expected["resource"], "configmaps")
        self.assertEqual(
            collectors.permissions(expected),
            [
                ["get", "configmaps/kubeactuary-demo"],
                ["create", "configmaps"],
                ["patch", "configmaps/kubeactuary-demo"],
            ],
        )
        for invalid in (
            data + b"---\n" + data,
            data + b"kind: Secret\n",
            b"{}",
            b"[]",
            data.replace(b"kind: ConfigMap", b"kind: Unknown"),
            b"metadata: {}\n",
            data.replace(b"kubeactuary-demo", b"false"),
            data.replace(b"kubeactuary-demo", b"demo#x"),
        ):
            with self.assertRaises(ValueError):
                manifest_target(invalid, "default", "demo")
        with self.assertRaises(ValueError):
            manifest_target(data, "prod", "demo")

    def test_atomic_write_rejects_symlinks_and_preserves_input_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "capsule"
            target.write_text("old")
            link = Path(tmp) / "link"
            link.symlink_to(target)
            with self.assertRaises(ValueError):
                write_json({}, str(link))
            with patch("os.replace", side_effect=OSError):
                with self.assertRaises(OSError):
                    write_json({}, str(target))
            self.assertEqual(target.read_text(), "old")
            self.assertEqual(len(list(Path(tmp).iterdir())), 2)

    def test_manifest_snapshot_and_redaction(self):
        c = example()
        path = str(ROOT / c["spec"]["manifestPath"])
        with patch.dict("os.environ", {"KUBECTL_EXTERNAL_DIFF": "unused"}):
            with patch(
                "subprocess.run",
                return_value=subprocess.CompletedProcess(
                    [],
                    1,
                    b"DIFF_SENTINEL_93F7",
                    b"STDERR_SENTINEL_93F7",
                ),
            ) as run:
                collectors.collect_manifest(c, "ci", "kubectl", "diff", path)
                argv = run.call_args.args[0]
                self.assertEqual(argv, ["kubectl", "diff", "-f", "-", "--context", "demo", "-n", "default"])
                self.assertEqual(run.call_args.kwargs["input"], read_bytes(path))
                self.assertNotIn("KUBECTL_EXTERNAL_DIFF", run.call_args.kwargs["env"])
                self.assertEqual(run.call_args.kwargs["env"]["KUBERC"], "off")
                self.assertEqual(run.call_args.kwargs["env"]["KUBECTL_KUBERC"], "false")
                self.assertNotIn("DIFF_SENTINEL_93F7", json.dumps(c))
                self.assertNotIn("STDERR_SENTINEL_93F7", json.dumps(c))
                self.assertNotIn("stdout", c["status"]["evidence"]["diff"])
        other = str(ROOT / "examples/configmap-demo.rollback.yaml")
        with patch("subprocess.run") as run:
            collectors.collect_manifest(c, "ci", "kubectl", "diff", other)
            run.assert_not_called()
        self.assertFalse(decide(c)["ok"])

    def test_collector_errors_are_failed_evidence(self):
        for failure in (subprocess.TimeoutExpired(["kubectl"], 30), FileNotFoundError("kubectl")):
            c = example()
            with patch("subprocess.run", side_effect=failure):
                collectors.collect_auth(c, "ci", "kubectl")
            self.assertEqual(decide(c)["failedEvidence"], ["write-auth"])
