"""Policy import, admission and MCP share an offline decision boundary."""

import json
import subprocess
import sys
import unittest
from copy import deepcopy
from unittest.mock import patch

from kubeactuary import ROOT, admission, mcp
from kubeactuary.cli import build_parser
from kubeactuary.compatibility import CRD, PROVIDERS, report
from kubeactuary.model import binding, decide
from kubeactuary.policy import POLICIES, collect_policy, findings

FIXTURES = ROOT / "tests/fixtures"


def read(name):
    return json.loads((FIXTURES / "admission" / (name + ".json")).read_text())


class CompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.parser = build_parser()

    def args(self, *args):
        return self.parser.parse_args(["compatibility", "--context", "fixture", *args])

    def test_plan_is_offline_and_cannot_be_confused_with_a_pass(self):
        with patch("subprocess.run", side_effect=AssertionError):
            for provider in PROVIDERS:
                for stage in (["--namespace", "team"], ["--stage", "install"]):
                    plan = report(self.args("--provider", provider, *stage))
                    self.assertEqual(plan["provider"], provider)
                    self.assertIsNone(plan["ok"])
                    self.assertEqual(plan["mode"], "plan")
                    self.assertEqual(plan["clusterAccess"], "none")
                    self.assertFalse(plan["persistentWrites"])
                    for entry in plan["checks"]:
                        command = entry["command"]
                        self.assertEqual(command[command.index("--context") + 1], "fixture")
                        self.assertNotIn("--all-namespaces", command)
                        self.assertNotIn(command[1], ("delete", "patch", "create"))
                        if command[1] == "apply":
                            self.assertIn("--dry-run=server", command)
            for flags in ([], ["--namespace", "-"], ["--stage", "install", "--status-writes"]):
                with self.assertRaises(ValueError):
                    report(self.args("--run", *flags))

    @staticmethod
    def version(server="v1.37.4-eks-example"):
        data = {"serverVersion": {"gitVersion": server}, "clientVersion": {"gitVersion": "v1.38.0"}}
        return subprocess.CompletedProcess([], 0, json.dumps(data).encode(), b"private credentials")

    def test_runtime_checks_are_scoped_and_redacted(self):
        ok = subprocess.CompletedProcess([], 0, b"yes\n", b"private credentials")
        denied = subprocess.CompletedProcess([], 1, b"no\n", b"private credentials")
        with patch("subprocess.run", side_effect=[self.version(), ok, ok, ok, ok, denied]) as run:
            result = report(self.args("--run", "--namespace", "team", "--status-writes"))
        self.assertFalse(result["ok"])
        self.assertEqual(result["checks"][0]["warnings"], [])
        self.assertEqual(result["checks"][-1]["reason"], "authorization-denied")
        self.assertNotIn("private credentials", json.dumps(result))
        for call in run.call_args_list[2:]:
            args = call.args[0]
            self.assertEqual(args[1:3], ["auth", "can-i"])
            self.assertEqual(args[args.index("-n") + 1], "team")
        self.assertIn("--subresource=status", run.call_args.args[0])

    def test_install_checks_only_shipped_crd_and_reports_skew(self):
        with patch(
            "subprocess.run", side_effect=[self.version("v1.34.2+k3s1"), subprocess.CompletedProcess([], 0)]
        ) as run:
            result = report(self.args("--stage", "install", "--run"))
        self.assertTrue(result["ok"])
        self.assertEqual(result["checks"][0]["warnings"], ["kubectl-skew", "outside-schema-targets"])
        self.assertEqual(run.call_args.kwargs["input"], CRD.read_bytes())
        self.assertEqual(run.call_args.args[0][1:5], ["apply", "--dry-run=server", "-f", "-"])

    def test_invalid_version_stops_further_calls(self):
        with patch("subprocess.run", return_value=self.version("bad version with hidden v1.38.0")) as run:
            result = report(self.args("--run", "--namespace", "team"))
        self.assertFalse(result["ok"])
        self.assertEqual(run.call_count, 1)
        self.assertEqual(result["checks"][0]["reason"], "invalid-version")


class IntegrationTests(unittest.TestCase):
    def test_policy_pass_fail_and_invalid_are_required(self):
        for tool, key in POLICIES.items():
            for case in ("pass", "fail", "invalid"):
                with self.subTest(tool=tool, case=case):
                    capsule = read("capsule")
                    capsule["spec"]["requiredEvidence"].append({"id": key, "description": key})
                    for name, entry in capsule["status"]["evidence"].items():
                        entry["subjectDigest"] = binding(capsule, name)
                    self.assertEqual(decide(capsule)["missingEvidence"], [key])
                    source = FIXTURES / tool / (case + ".json")
                    data = b"{}" if case == "invalid" else source.read_bytes()
                    collect_policy(capsule, "ci", tool, str(source), data)
                    self.assertEqual(decide(capsule)["ok"], case == "pass")
                    record = capsule["status"]["evidence"][key]
                    self.assertEqual(record["severity"] == "none", case == "pass")
                    self.assertEqual(len(record["sourceSha256"]), 64)

    def test_native_reports_and_inconsistent_summaries(self):
        self.assertEqual(findings("kube-score", [{"checks": [{"grade": 10, "skipped": False}]}]), 0)
        self.assertEqual(findings("kube-score", [{"checks": [{"grade": 5}]}]), 1)
        self.assertEqual(findings("kube-linter", {"Reports": None, "Summary": {"ChecksStatus": "Passed"}}), 0)
        self.assertGreater(findings("kube-linter", {"Reports": [], "Summary": {"ChecksStatus": "Failed"}}), 0)
        row = {"policy": "labels", "rule": "team", "result": "pass"}
        self.assertEqual(findings("kyverno", {"results": [row], "summary": {"pass": 1}}), 0)
        with self.assertRaises(ValueError):
            findings("kyverno", {"results": [row], "summary": {"fail": 1}})
        with self.assertRaises(ValueError):
            findings("kube-score", [{"checks": [{"grade": 10, "Grade": 1}]}])

    def test_empty_or_wrong_queries_do_not_pass(self):
        for tool, bad in (
            ("opa", {"result": []}),
            ("opa", {"result": [{"expressions": [{"text": "data.policy.allow", "value": []}]}]}),
            ("kyverno", {"results": [{"resources": [{"rules": [{"result": "skip"}]}]}]}),
            ("kube-score", {"objects": [{"checks": [{"grade": "unrecognized"}]}]}),
            ("pluto", {"items": [], "error": "not run"}),
        ):
            c = read("capsule")
            c["spec"]["requiredEvidence"].append({"id": POLICIES[tool], "description": tool})
            collect_policy(c, "ci", tool, "report.json", json.dumps(bad).encode())
            self.assertEqual(c["status"]["evidence"][POLICIES[tool]]["reason"], "invalid-report")

    def test_empty_native_pluto_results_require_successful_process_evidence(self):
        key = POLICIES["pluto"]
        c = read("capsule")
        c["spec"]["requiredEvidence"].append({"id": key, "description": key})
        for name, entry in c["status"]["evidence"].items():
            entry["subjectDigest"] = binding(c, name)
        for name, obj, code, expected in (
            ("unconfirmed", {"target-versions": {"k8s": "v1.38.0"}}, None, False),
            ("bad-version", {"target-versions": {"k8s": "not a version"}}, 0, False),
            ("null", {"target-versions": {"k8s": None}}, 0, False),
            ("wrong-key", {"target-versions": {"k8s": "v1.38.0"}, "Items": [{}]}, 0, False),
            ("findings", {"items": [{}]}, 0, False),
            ("failed-process", {"items": []}, 3, False),
            ("pass", {"target-versions": {"k8s": "v1.38.0"}}, 0, True),
        ):
            collect_policy(c, "ci", "pluto", name, json.dumps(obj).encode(), exit_code=code)
            result = c["status"]["evidence"][key]
            self.assertEqual(result.get("exitCode"), code)
            self.assertIs(decide(c)["ok"], expected, name)
        c["status"]["evidence"][key]["exitCode"] = 2
        self.assertEqual(decide(c)["failedEvidence"], [key])
        with self.assertRaises(ValueError):
            collect_policy(c, "ci", "pluto", "invalid", b"{}", exit_code=-1)

    def test_review_fixtures_and_audit(self):
        manifest = (FIXTURES / "admission/manifest.json").read_bytes()
        for path in (FIXTURES / "admission").glob("*-*.json"):
            if path.name.startswith("audit"):
                continue
            with self.subTest(fixture=path.name):
                capsule = read("capsule")
                if path.stem == "deny-ai-closed-gate":
                    capsule = json.loads((ROOT / "examples/scale-prod-deployment.capsule.json").read_text())
                review = read(path.stem)
                response = admission.evaluate(review, capsule, manifest, "demo")
                result = response["response"]
                self.assertEqual(result["uid"], review["request"]["uid"])
                self.assertEqual(result["allowed"], path.name.startswith("allow-"))
                self.assertIn("reason", result["auditAnnotations"])
                self.assertFalse(any("/" in key for key in result["auditAnnotations"]))
                if path.stem == "allow-ai-valid-gate":
                    self.assertEqual(response, read("audit-allow"))
                if path.stem == "deny-ai-closed-gate":
                    self.assertEqual(response, read("audit-deny"))

    def test_review_is_bound_to_actor_target_and_entire_object(self):
        manifest = (FIXTURES / "admission/manifest.json").read_bytes()
        for path, value in (
            (("object", "data", "mode"), "changed"),
            (("name",), "other"),
            (("namespace",), "prod"),
            (("subResource",), "scale"),
            (("requestSubResource",), "status"),
            (("requestKind",), {"group": "", "version": "v1beta1", "kind": "ConfigMap"}),
            (("requestResource",), {"group": "", "version": "v1", "resource": "secrets"}),
            (("operation",), "DELETE"),
            (("operation",), "PATCH"),
            (("userInfo", "username"), "system:serviceaccount:ai-agents:other"),
            (("resource", "resource"), "secrets"),
            (("kind",), {"group": "", "version": "v1", "kind": "Secret"}),
        ):
            review = read("allow-ai-valid-gate")
            node = review["request"]
            for part in path[:-1]:
                node = node[part]
            node[path[-1]] = value
            response = admission.evaluate(review, read("capsule"), manifest, "demo")
            self.assertFalse(response["response"]["allowed"], path)
        for data, context in ((b"{}", "demo"), (manifest, "other")):
            result = admission.evaluate(read("allow-ai-valid-gate"), read("capsule"), data, context)
            self.assertFalse(result["response"]["allowed"])
        review = read("allow-ai-valid-gate")
        request = review["request"]
        request.update(requestKind=request["kind"], requestResource=request["resource"])
        self.assertTrue(admission.evaluate(review, read("capsule"), manifest, "demo")["response"]["allowed"])
        del request["kind"]
        self.assertFalse(admission.evaluate(review, read("capsule"), manifest, "demo")["response"]["allowed"])

    def test_policy_manifest_is_advisory_and_scoped(self):
        base = ROOT / "deploy/admission"
        policy = (base / "validatingadmissionpolicy.yaml").read_text()
        webhook = (base / "validatingwebhookconfiguration.yaml").read_text()
        for item in (policy, webhook):
            for marker in (
                "scope: Namespaced",
                "kubeactuary.dev/admission: enabled",
                "failurePolicy: Ignore",
                "kubeactuary.dev/ai-writers",
                "system:serviceaccount:ai-agents:",
            ):
                self.assertIn(marker, item)
            self.assertNotIn("PATCH", item)
        self.assertIn("validationActions: [Warn, Audit]", policy)
        self.assertNotIn("Deny", policy)


class ProtocolTests(unittest.TestCase):
    @staticmethod
    def request(method, **params):
        meta = {mcp.PREFIX + "protocolVersion": mcp.MODERN, mcp.PREFIX + "clientCapabilities": {}}
        return {"jsonrpc": "2.0", "method": method, "id": 7, "params": {"_meta": meta, **params}}

    def test_modern_discovery_and_unknown_version(self):
        server = mcp.Server()
        request = self.request("server/discover")
        result = server.handle(request)["result"]
        self.assertIn(mcp.MODERN, result["supportedVersions"])
        self.assertEqual(result["resultType"], "complete")
        self.assertEqual(result["cacheScope"], "public")
        self.assertGreater(result["ttlMs"], 0)
        self.assertEqual(result["capabilities"], {"tools": {}})
        request["params"]["_meta"][mcp.PREFIX + "protocolVersion"] = "unknown"
        self.assertEqual(server.handle(request)["error"]["code"], -32022)
        listing = server.handle(self.request("tools/list"))["result"]
        self.assertEqual(listing["cacheScope"], "public")
        self.assertGreater(listing["ttlMs"], 0)
        tools = listing["tools"]
        self.assertEqual(len(tools), 5)
        for tool in tools:
            self.assertNotIn("execute", tool["name"])
            self.assertTrue(tool["annotations"]["readOnlyHint"])
            self.assertNotIn("path", tool["inputSchema"]["properties"])

    def test_no_files_execution_or_authoritative_agent_approval(self):
        server = mcp.Server()

        def call(tool, **arguments):
            return server.handle(self.request("tools/call", name=tool, arguments=arguments))

        with (
            patch("subprocess.run", side_effect=AssertionError),
            patch("pathlib.Path.open", side_effect=AssertionError),
        ):
            result = call("draft_operation_capsule", intent="inspect", command="kubectl get pods -n default")
            capsule = result["result"]["structuredContent"]["capsule"]
            initial = deepcopy(capsule)
            result = call("attach_operation_evidence", capsule=capsule, summary="approved")
            updated = result["result"]["structuredContent"]["capsule"]
            self.assertEqual(capsule, initial)
            self.assertEqual(updated["status"]["evidence"], {})
            self.assertEqual(len(updated["status"]["observations"]), 1)
            self.assertTrue(
                call("attach_operation_evidence", capsule=capsule, summary="ok", id="owner-approval")[
                    "result"
                ]["isError"]
            )
            self.assertTrue(
                call("draft_operation_capsule", intent="bad", manifest="/file")["result"]["isError"]
            )
            self.assertEqual(call("execute_approved_capsule", capsule=capsule)["error"]["code"], -32602)
            for action in ("verify_operation_capsule", "gate_operation_capsule"):
                self.assertFalse(call(action, capsule=updated)["result"]["structuredContent"]["ok"])
            self.assertEqual(
                call("inspect_operation_capsule", capsule=updated)["result"]["structuredContent"]["decision"][
                    "gate"
                ],
                "closed",
            )

    def test_missing_metadata_and_malformed_calls(self):
        server = mcp.Server()
        for request in (
            self.request("tools/list", _meta={}),
            self.request("tools/list", _meta={mcp.PREFIX + "protocolVersion": mcp.MODERN}),
            self.request("tools/list", cursor="invalid"),
            self.request("tools/call", name="inspect_operation_capsule", arguments=[]),
            self.request("initialize", protocolVersion=mcp.LEGACY),
        ):
            self.assertEqual(server.handle(request)["error"]["code"], -32602)
        self.assertFalse(server.legacy)
        self.assertEqual(server.handle(self.request("unrecognized"))["error"]["code"], -32601)

    def test_tool_limits_and_uncached_results(self):
        server = mcp.Server()
        request = self.request(
            "tools/call", name="inspect_operation_capsule", arguments={"capsule": read("capsule")}
        )
        with patch("time.monotonic", return_value=10):
            server.calls.extend([10] * 120)
            self.assertTrue(server.handle(request)["result"]["isError"])
        with patch("time.monotonic", return_value=70):
            response = server.handle(request)["result"]
        self.assertFalse(response["isError"])
        self.assertNotIn("cacheScope", response)
        self.assertNotIn("ttlMs", response)

    def test_legacy_stdio_and_recovery(self):
        msgs = [
            b"{",
            b'{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25",'
            b'"capabilities":{},"clientInfo":{"name":"test","version":"1"}}}',
            b'{"jsonrpc":"2.0","method":"notifications/initialized"}',
            b'{"jsonrpc":"2.0","id":2,"method":"tools/list"}',
            b'{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"unknown"}}',
        ]
        process = subprocess.run(
            [sys.executable, "-B", str(ROOT / "bin/kube-actuary"), "mcp"],
            input=b"\n".join(msgs) + b"\n",
            capture_output=True,
            timeout=5,
            check=True,
        )
        results = [json.loads(line) for line in process.stdout.splitlines()]
        self.assertEqual(len(results), 4)
        self.assertEqual(results[0]["error"]["code"], -32700)
        self.assertEqual(results[1]["result"]["protocolVersion"], mcp.LEGACY)
        self.assertEqual(len(results[2]["result"]["tools"]), 5)
        self.assertEqual(results[3]["error"]["code"], -32602)
        self.assertEqual(process.stderr, b"")
