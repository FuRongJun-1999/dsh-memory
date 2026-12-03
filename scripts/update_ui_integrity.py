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
    entries = manifest.get("files", [])
    listed = set()
    for entry in entries:
        rel = str(entry.get("path") or "")
        path = Path(rel)
        if not rel or path.is_absolute() or ".." in path.parts:
            return False, f"invalid manifest path: {rel!r}"
        if rel in listed:
            return False, f"duplicate manifest path: {rel}"
        listed.add(rel)
    actual = {p.relative_to(payload).as_posix() for p in payload.rglob("*") if p.is_file()} if payload.is_dir() else set()
    missing = sorted(actual - listed)
    extra = sorted(listed - actual)
    if missing or extra:
        details = []
        if missing:
            details.append("unlisted payload files: " + ", ".join(missing))
        if extra:
            details.append("manifest files absent from payload: " + ", ".join(extra))
        return False, "; ".join(details)
    # The published integrity contract hashes Git-normalized LF bytes. Reject a
    # CRLF working tree instead of recording platform-dependent hashes.
    crlf = []
    for rel in sorted(listed):
        try:
            if b"\r\n" in (payload / Path(rel)).read_bytes():
                crlf.append(rel)
        except OSError as exc:
            return False, f"missing payload source {rel}: {exc}"
    if crlf:
        return False, "CRLF payload files are not allowed (normalize to LF): " + ", ".join(crlf)
    changed = []
    for entry in entries:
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
