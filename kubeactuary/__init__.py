"""KubeActuary's local evidence contract."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
UPSTREAM_MINORS = ("1.38", "1.37", "1.36")
