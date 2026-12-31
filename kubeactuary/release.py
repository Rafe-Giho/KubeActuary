"""Reproducible, portable source release. Never publishes or signs."""

from __future__ import annotations

import argparse
import gzip
import io
import json
import re
import tarfile
import tempfile
from pathlib import Path

from . import ROOT, VERSION
from .io import sha256

PROJECT = "https://github.com/Rafe-Giho/KubeActuary"
NAME = f"kubeactuary-{VERSION}"
ARCHIVE = NAME + ".tar.gz"
SBOM = NAME + ".cdx.json"
PROVENANCE = NAME + ".intoto.json"
INCLUDE = (
    "VERSION",
    "LICENSE",
    "NOTICE",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CHANGELOG.md",
    "README.md",
    "README.ko.md",
    "assets/brand/kubeactuary-symbol.png",
    "bin/kube-actuary",
    "bin/kubectl-actuary",
    "bin/kube-actuary-controller",
    "kubeactuary/*.py",
    "controller/*.py",
    "controller/Dockerfile",
    "controller/Dockerfile.dockerignore",
    "schemas/*.json",
    "charts/kubeactuary/**/*.yaml",
    "charts/kubeactuary/values.schema.json",
    "deploy/**/*.yaml",
    "examples/*.json",
    "examples/*.yaml",
    "examples/*.md",
    "docs/*.md",
)


def payload(root: Path = ROOT) -> dict[str, bytes]:
    files = {}
    for pattern in INCLUDE:
        paths = sorted(root.glob(pattern))
        if not paths:
            raise ValueError(f"missing release input {pattern}")
        for path in paths:
            name = path.relative_to(root).as_posix()
            if (
                path.resolve() != path.absolute()
                or not path.is_file()
                or any(part.startswith(".") for part in Path(name).parts)
            ):
                raise ValueError(f"unsafe release input {name}")
            files[name] = path.read_bytes()
    return dict(sorted(files.items()))


def archive(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with gzip.GzipFile(fileobj=buffer, mode="wb", mtime=0, filename="", compresslevel=9) as compressed:
        with tarfile.open(fileobj=compressed, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for name, data in sorted(files.items()):
                entry = tarfile.TarInfo(f"{NAME}/{name}")
                entry.size = len(data)
                entry.mode = 0o755 if name.startswith("bin/") else 0o644
                tar.addfile(entry, io.BytesIO(data))
    return buffer.getvalue()


def krew(checksum: str) -> str:
    platforms = []
    for system in ("darwin", "linux"):
        for arch in ("amd64", "arm64"):
            platforms.append(f"""    - selector:
        matchLabels:
          os: {system}
          arch: {arch}
      uri: {PROJECT}/releases/download/v{VERSION}/{ARCHIVE}
      sha256: "{checksum}"
      bin: {NAME}/bin/kubectl-actuary""")
    return (
        f"""apiVersion: krew.googlecontainertools.github.com/v1alpha2
kind: Plugin
metadata:
  name: actuary
spec:
  version: "v{VERSION}"
  homepage: {PROJECT}
  shortDescription: Review Kubernetes operations with evidence capsules
  description: |
    Draft and verify OperationCapsules without executing proposed changes.
    Requires Python 3.11 or later on PATH as python3.
  platforms:
"""
        + "\n".join(platforms)
        + "\n"
    )


def encoded(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, indent=2) + "\n").encode("utf-8")


def artifacts() -> dict[str, bytes]:
    if not re.fullmatch(r"\d+\.\d+\.\d+", VERSION):
        raise ValueError("expected a stable release version")
    files = payload()
    hashes = {name: sha256(data) for name, data in files.items()}
    results = {ARCHIVE: archive(files)}
    results["actuary.yaml"] = krew(sha256(results[ARCHIVE])).encode()
    results[SBOM] = encoded(
        {
            "bomFormat": "CycloneDX",
            "specVersion": "1.6",
            "version": 1,
            "metadata": {
                "component": {
                    "type": "application",
                    "name": "KubeActuary",
                    "version": VERSION,
                    "licenses": [{"license": {"id": "MIT"}}],
                }
            },
            "components": [
                {"type": "file", "name": name, "hashes": [{"alg": "SHA-256", "content": value}]}
                for name, value in hashes.items()
            ],
        }
    )
    results[PROVENANCE] = encoded(
        {
            "_type": "https://in-toto.io/Statement/v1",
            "subject": [
                {"name": name, "digest": {"sha256": sha256(data)}} for name, data in sorted(results.items())
            ],
            "predicateType": "https://slsa.dev/provenance/v1",
            "predicate": {
                "buildDefinition": {
                    "buildType": PROJECT + "/blob/main/docs/supply-chain.md#portable-source-v1",
                    "externalParameters": {"version": VERSION},
                    "resolvedDependencies": [
                        {"name": name, "digest": {"sha256": value}} for name, value in hashes.items()
                    ],
                },
                "runDetails": {"builder": {"id": "urn:kubeactuary:local-builder:v1"}},
            },
        }
    )
    results["SHA256SUMS"] = "".join(
        f"{sha256(data)}  {name}\n" for name, data in sorted(results.items())
    ).encode()
    return results


def build(destination: Path, *, check: bool = False) -> None:
    data = artifacts()
    if check:
        if {p.name for p in destination.iterdir()} != set(data):
            raise ValueError("release file set differs")
        for name, expected in data.items():
            file = destination / name
            if file.is_symlink() or not file.is_file() or file.read_bytes() != expected:
                raise ValueError(f"release mismatch in {name}")
        return
    if destination.exists() or destination.is_symlink():
        raise ValueError("choose an unused output directory or use --check")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as stage:
        for name, content in data.items():
            (Path(stage) / name).write_bytes(content)
        Path(stage).rename(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("dist") / NAME)
    parser.add_argument("--check", action="store_true", help="compare a local bundle with a clean rebuild")
    args = parser.parse_args()
    try:
        build(args.output_dir, check=args.check)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print("checked" if args.check else "built", args.output_dir)


if __name__ == "__main__":
    main()
