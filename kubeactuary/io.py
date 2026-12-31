"""Bounded inputs, unambiguous JSON and atomic local outputs."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
import tempfile
from pathlib import Path
from typing import Any

MAX_BYTES = 2 * 1024 * 1024
MAX_DEPTH = 64


def display(value: object) -> str:
    """Escape control and direction-changing characters in terminal output."""
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in str(value))


def check_depth(value: Any, depth: int = 0) -> None:
    if not isinstance(value, (dict, list)):
        return
    if depth >= MAX_DEPTH:
        raise ValueError("JSON nesting is too deep")
    for item in value.values() if isinstance(value, dict) else value:
        check_depth(item, depth + 1)


def kubectl_environment() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("KUBECTL_EXTERNAL_DIFF", None)
    env["KUBERC"] = "off"
    env["KUBECTL_KUBERC"] = "false"
    return env


def unique_object(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key!r}")
        result[key] = value
    return result


def parse_json(data: bytes | str) -> Any:
    if isinstance(data, bytes):
        data = data.decode("utf-8")
    try:
        value = json.loads(data, object_pairs_hook=unique_object)
        check_depth(value)
        # Reject non-finite floats and unpaired surrogates even inside extensions.
        json.dumps(value, allow_nan=False, ensure_ascii=False).encode("utf-8")
        return value
    except RecursionError as exc:
        raise ValueError("JSON nesting is too deep") from exc


def read_bytes(path: str, *, stdin: bool = False) -> bytes:
    if stdin and path == "-":
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        file = Path(path)
        if not file.is_file():
            raise ValueError(f"expected a regular file: {path!r}")
        with file.open("rb") as source:
            data = source.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"input exceeds {MAX_BYTES} bytes")
    return data


def load_json(path: str) -> Any:
    return parse_json(read_bytes(path, stdin=True))


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def digest(document: Any) -> str:
    canonical = json.dumps(
        document, sort_keys=True, ensure_ascii=False, allow_nan=False, separators=(",", ":")
    )
    return "sha256:" + sha256(canonical.encode("utf-8"))


def write_text(data: str, output: str) -> None:
    if not data.endswith("\n"):
        data += "\n"
    if output == "-":
        sys.stdout.write(data)
        return
    path = Path(output)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"refusing non-regular output: {output!r}")
    mode = stat.S_IMODE(path.stat().st_mode) & 0o600 if path.exists() else 0o600
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(data.encode("utf-8"))
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.replace(tmp, path)
        except BaseException:
            tmp.unlink(missing_ok=True)
            raise


def write_json(document: Any, output: str = "-") -> None:
    data = json.dumps(document, indent=2, sort_keys=True, allow_nan=False)
    if (
        isinstance(document, dict)
        and document.get("kind") == "OperationCapsule"
        and len(data) + 1 > MAX_BYTES
    ):
        raise ValueError("capsule exceeds the input size limit")
    write_text(data, output)
