"""Prepare stable aliases for a verified versioned archive. No extraction."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEGACY_SHA256 = "aba221b5b8f97a987ff37258415cecd5055e91f502a3cf10c94fc6ecb4f406b7"


def alias(path: Path, payload: bytes) -> None:
    path.write_bytes(payload)
    digest = hashlib.sha256(payload).hexdigest()
    path.with_name(path.name + ".sha256").write_text(f"{digest}  {path.name}\n", encoding="ascii")


def prepare(directory: Path, repository: str, version: str, legacy: Path | None) -> None:
    if not repository or repository.startswith(".") or Path(repository).name != repository:
        raise ValueError("expected a repository name")
    current = (directory / f"{repository}-v{version}.tar.gz").read_bytes()
    if legacy is None:
        alias(directory / f"{repository}.tar.gz", current)
        return
    frozen = legacy.read_bytes()
    if hashlib.sha256(frozen).hexdigest() != LEGACY_SHA256:
        raise ValueError("unexpected legacy v0.2.0 archive digest")
    alias(directory / f"{repository}-schema2.tar.gz", current)
    alias(directory / f"{repository}.tar.gz", frozen)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=ROOT / "dist")
    parser.add_argument("--asset-name", default=ROOT.name)
    parser.add_argument("--legacy", type=Path)
    args = parser.parse_args()
    manifest = json.loads((ROOT / "manifest.json").read_text())
    prepare(args.out, args.asset_name, manifest["version"], args.legacy)
