#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regenerate ui/minimal/integrity.json from the authoritative payload files."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MANIFEST = Path("ui/minimal/integrity.json")


def regenerate(root: Path = ROOT, check: bool = False) -> tuple[bool, str]:
    manifest_path = root / DEFAULT_MANIFEST
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, f"cannot read integrity manifest: {exc}"
    payload = root / "ui" / "minimal" / "payload"
    changed = []
    for entry in manifest.get("files", []):
        rel = str(entry.get("path") or "")
        if not rel or Path(rel).is_absolute() or ".." in Path(rel).parts:
            return False, f"invalid manifest path: {rel!r}"
        source = payload / Path(rel)
        try:
            digest = hashlib.sha256(source.read_bytes()).hexdigest().upper()
        except OSError as exc:
            return False, f"missing payload source {rel}: {exc}"
        if entry.get("sha256") != digest:
            changed.append(rel)
            entry["sha256"] = digest
    if check:
        return not changed, "up-to-date" if not changed else "stale entries: " + ", ".join(changed)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=4) + "\n", encoding="utf-8")
    return True, "updated: " + (", ".join(changed) if changed else "no changes")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT, help="repository root")
    parser.add_argument("--check", action="store_true", help="fail if manifest hashes are stale")
    args = parser.parse_args()
    ok, message = regenerate(args.root, args.check)
    print("[update_ui_integrity] " + message)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
