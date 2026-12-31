"""Release checks must run from the public tree without private scripts or a cluster."""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

from kubeactuary import ROOT, UPSTREAM_MINORS, VERSION, release
from kubeactuary.io import sha256
from kubeactuary.validation import SCHEMA


class ReleaseTests(unittest.TestCase):
    def test_api_freeze(self):
        freeze = json.loads((ROOT / "schemas/api-freeze.v0.9.2.json").read_text())
        self.assertEqual(freeze["policy"]["mode"], "additive-only")
        for mode in ("equals", "contains"):
            for pointer, expected in freeze["jsonSchema"][mode].items():
                field = SCHEMA
                for segment in pointer.strip("/").split("/"):
                    field = field[segment]
                if mode == "equals":
                    self.assertEqual(field, expected)
                else:
                    self.assertLessEqual(set(expected), set(field))
        crd = (ROOT / freeze["crd"]["path"]).read_text()
        for snippet in freeze["crd"]["requiredSnippets"]:
            self.assertIn(snippet, crd)

    def test_crd_copies_and_minor_matrix(self):
        crd = next((ROOT / "deploy/crds").glob("*.yaml"))
        for path in ("deploy/kustomize/base/crds", "charts/kubeactuary/crds"):
            self.assertEqual(crd.read_bytes(), (ROOT / path / crd.name).read_bytes())
        matrix = json.loads((ROOT / "tests/fixtures/conformance/upstream-supported-minors.json").read_text())
        self.assertEqual([t["minor"] for t in matrix["tracks"]], matrix["upstreamMinors"])
        self.assertEqual([t["track"] for t in matrix["tracks"]], ["N", "N-1", "N-2"])
        self.assertEqual(tuple(matrix["upstreamMinors"]), UPSTREAM_MINORS)
        minors = [int(m.split(".")[1]) for m in matrix["upstreamMinors"]]
        self.assertEqual(minors, [minors[0], minors[0] - 1, minors[0] - 2])

    def test_deployment_boundaries(self):
        base = ROOT / "deploy/controller"
        policy = (base / "network-policy/ingress.yaml").read_text()
        chart_policy = (ROOT / "charts/kubeactuary/templates/controller-network-policy.yaml").read_text()
        schema = json.loads((ROOT / "charts/kubeactuary/values.schema.json").read_text())
        policy_fields = schema["properties"]["controller"]["properties"]["networkPolicy"]["properties"]
        self.assertEqual(policy_fields["enabled"], {"type": "boolean"})
        self.assertEqual(policy_fields["apiServerEndpoints"]["items"]["required"], ["ip", "port"])
        for text in (policy, chart_policy):
            self.assertIn("app.kubernetes.io/component: controller", text)
            self.assertIn("Ingress", text)
            self.assertIn("ingress: []", text)
        self.assertNotIn("egress:", policy)
        self.assertIn("apiServerEndpoints: []", (ROOT / "charts/kubeactuary/values.yaml").read_text())
        self.assertIn("range $policy.apiServerEndpoints", chart_policy)
        for scope in ("namespace", "cluster"):
            overlay = ROOT / f"deploy/kustomize/overlays/controller-{scope}/controller"
            self.assertIn(
                "../../../controller/network-policy", (overlay.parent / "kustomization.yaml").read_text()
            )
            rbac = f"{scope}-scoped-rbac.yaml"
            permissions = (base / rbac).read_text()
            self.assertEqual(permissions, (overlay / rbac).read_text())
            self.assertIn('resources: ["operationcapsules"]', permissions)
            self.assertIn('verbs: ["get", "list", "watch"]', permissions)
            for denied in ('"*"', '"delete"', '"create"', '"update"', '"patch"', '"pods"', '"secrets"'):
                self.assertNotIn(denied, permissions)
            pod = (overlay / "deployment.yaml").read_text()
            for expected in (
                "--watch",
                "readOnlyRootFilesystem: true",
                "runAsNonRoot: true",
                "runAsGroup: 65532",
                "ephemeral-storage: 8Mi",
                "ephemeral-storage: 32Mi",
                "cpu: 50m",
                "memory: 64Mi",
                "allowPrivilegeEscalation: false",
            ):
                self.assertIn(expected, pod)
            self.assertNotIn("--execute", pod)
            self.assertEqual("--namespace" in pod, scope == "namespace")
        self.assertIn("enabled: false", (ROOT / "charts/kubeactuary/values.yaml").read_text())
        self.assertIn("statusWrites: false", (ROOT / "charts/kubeactuary/values.yaml").read_text())
        chart = ROOT / "charts/kubeactuary/templates/controller-rbac.yaml"
        self.assertIn('resources: ["operationcapsules/status"]', chart.read_text())
        self.assertIn('verbs: ["patch"]', chart.read_text())

    def test_versions_and_entrypoints(self):
        self.assertEqual((ROOT / "CHANGELOG.md").read_text().splitlines()[2], f"## {VERSION}")
        for path in ("README.md", "README.ko.md"):
            self.assertIn(f"[v{VERSION}](CHANGELOG.md)", (ROOT / path).read_text())
        chart = (ROOT / "charts/kubeactuary/Chart.yaml").read_text().splitlines()
        self.assertIn(f"version: {VERSION}", chart)
        self.assertIn(f'appVersion: "{VERSION}"', chart)
        self.assertIn(f'tag: "{VERSION}"', (ROOT / "charts/kubeactuary/values.yaml").read_text())
        self.assertIn(
            f"image: kubeactuary-controller:{VERSION}",
            (ROOT / "deploy/controller/deployment.yaml").read_text(),
        )
        for name in ("kube-actuary", "kubectl-actuary", "kube-actuary-controller"):
            self.assertTrue(os.access(ROOT / "bin" / name, os.X_OK))

    def test_controller_imports_with_only_dockerfile_payload(self):
        instructions = (ROOT / "controller/Dockerfile").read_text().splitlines()
        self.assertRegex(
            next(line for line in instructions if line.startswith("FROM ")),
            r"^FROM python:3\.14-slim@sha256:[0-9a-f]{64}$",
        )
        patterns = (ROOT / "controller/Dockerfile.dockerignore").read_text().splitlines()
        self.assertEqual(patterns[0], "**")
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp) / "app"
            for line in instructions:
                if not line.startswith("COPY "):
                    continue
                *sources, destination = line.split()[1:]
                folder = app / destination
                folder.mkdir(parents=True, exist_ok=True)
                for pattern in sources:
                    self.assertIn("!" + pattern, patterns)
                    matches = list(ROOT.glob(pattern))
                    self.assertTrue(matches)
                    for file in matches:
                        shutil.copyfile(file, folder / file.name)
            result = subprocess.run(
                [
                    sys.executable,
                    "-ISB",
                    str(app / "bin/kube-actuary-controller"),
                    "serve",
                    "--watch",
                    "--namespace",
                    "test",
                    "--print-config",
                ],
                capture_output=True,
                cwd=tmp,
                check=True,
                timeout=10,
            )
            config = json.loads(result.stdout)
            self.assertEqual(config["namespace"], "test")
            self.assertFalse(config["statusWrites"])
            self.assertFalse((app / "kubeactuary/mcp.py").exists())

    def test_bundle_is_reproducible_and_rejects_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "release"
            release.build(output)
            release.build(output, check=True)
            with self.assertRaises(ValueError):
                release.build(output)
            for line in (output / "SHA256SUMS").read_text().splitlines():
                expected, name = line.split("  ")
                self.assertEqual(expected, hashlib.sha256((output / name).read_bytes()).hexdigest())
            (output / release.ARCHIVE).write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "release mismatch"):
                release.build(output, check=True)

    def test_sbom_provenance_and_krew_agree(self):
        files = release.artifacts()
        bom = json.loads(files[release.SBOM])
        inputs = {item["name"]: item["hashes"][0]["content"] for item in bom["components"]}
        self.assertEqual(inputs, {name: sha256(data) for name, data in release.payload().items()})
        statement = json.loads(files[release.PROVENANCE])
        self.assertEqual(statement["predicateType"], "https://slsa.dev/provenance/v1")
        for subject in statement["subject"]:
            self.assertEqual(subject["digest"]["sha256"], sha256(files[subject["name"]]))
        krew = files["actuary.yaml"].decode()
        self.assertEqual(krew.count(sha256(files[release.ARCHIVE])), 4)
        self.assertIn(f"bin: {release.NAME}/bin/kubectl-actuary", krew)
        for value in ("os: darwin", "os: linux", "arch: amd64", "arch: arm64"):
            self.assertEqual(krew.count(value), 2)

    def test_portable_install_without_repository_or_site_packages(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp)
            bundle = dest / "bundle"
            release.build(bundle)
            with tarfile.open(bundle / release.ARCHIVE) as tar:
                for entry in tar:
                    self.assertTrue(entry.isfile())
                    parts = Path(entry.name).parts
                    self.assertEqual(parts[0], release.NAME)
                    self.assertFalse(
                        set(parts) & {"..", "scripts", "evidence", "__pycache__", ".git", "tests"}
                    )
                    target = dest / entry.name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(tar.extractfile(entry).read())
                    target.chmod(entry.mode)
            installed = dest / release.NAME
            plugin = dest / "kubectl-actuary"
            plugin.symlink_to(installed / "bin/kubectl-actuary")
            example = installed / "examples/read-pods.verified.capsule.json"
            for entry, args in (
                (plugin, ["--version"]),
                (installed / "bin/kube-actuary", ["gate", str(example), "--format", "json"]),
                (installed / "bin/kube-actuary-controller", ["serve", "--print-config"]),
            ):
                self.assertTrue(os.access(entry, os.X_OK))
                result = subprocess.run(
                    [sys.executable, "-ISB", str(entry), *args],
                    check=True,
                    cwd=dest,
                    capture_output=True,
                    text=True,
                )
                if entry == plugin:
                    self.assertIn(VERSION, result.stdout)
                else:
                    self.assertIsInstance(json.loads(result.stdout), dict)
