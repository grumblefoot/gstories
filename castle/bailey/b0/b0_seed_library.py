#!/usr/bin/env python3
"""Plan E7b step G2, B0: deterministic curated library seeder (Q6).

Extracts ONLY SillyTavern 1.20.2's stock non-card defaults (themes, backgrounds,
presets, avatar, sysprompt/.migrated) plus stock default_Seraphina.png and an
empty _uploads/ directory from the SHA-256-verified release archive.

Never parses or prints card prose (E-D4 / Q6): copies raw bytes only and emits
a deterministic sorted SHA-256 manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import posixpath
import sys
import tarfile
import tempfile
from pathlib import Path

EXPECTED_ARCHIVE_SHA256 = "b0dbb9594e549987bd5fbdb8f4b78dc36a0f150a20770f77f657e727f5ded3c0"

# All 20 top-level RO directories mounted under default-user/ (plus _uploads/ at DATA_ROOT).
LIBRARY_DIRS: tuple[str, ...] = (
    "_uploads",
    "characters",
    "worlds",
    "backgrounds",
    "User Avatars",
    "themes",
    "groups",
    "extensions",
    "user",
    "user/images",
    "user/workflows",
    "user/files",
    "NovelAI Settings",
    "KoboldAI Settings",
    "OpenAI Settings",
    "TextGen Settings",
    "movingUI",
    "instruct",
    "context",
    "QuickReplies",
    "assets",
    "vectors",
    "sysprompt",
    "reasoning",
)

# Stock content types from build/default/content/index.json seeded in B0 (Q6).
# Excludes: settings (seeded per-instance by inst create), world (Eldoria — B2 intake),
# sprites (optional), workflow (no ComfyUI), error_page & stylesheet (in container image).
TYPE_TO_DIR: dict[str, str] = {
    "character": "characters",
    "background": "backgrounds",
    "avatar": "User Avatars",
    "theme": "themes",
    "novel_preset": "NovelAI Settings",
    "kobold_preset": "KoboldAI Settings",
    "openai_preset": "OpenAI Settings",
    "textgen_preset": "TextGen Settings",
    "moving_ui": "movingUI",
    "instruct": "instruct",
    "context": "context",
    "quick_replies": "QuickReplies",
    "sysprompt": "sysprompt",
    "reasoning": "reasoning",
}

ALLOWED_CHARACTER_FILENAMES = frozenset({"default_Seraphina.png"})


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1024 * 1024)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def safe_rel_filename(name: str) -> str:
    if not name or name.startswith("/") or "\\" in name:
        raise ValueError(f"unsafe archive filename: {name!r}")
    norm = posixpath.normpath(name)
    if norm in (".", "..") or norm.startswith("../") or "/../" in norm:
        raise ValueError(f"path traversal in archive filename: {name!r}")
    return norm


def seed_library(
    archive_path: Path,
    dest: Path,
    expected_sha256: str = EXPECTED_ARCHIVE_SHA256,
    manifest_out: Path | None = None,
) -> list[tuple[str, str]]:
    if not archive_path.is_file():
        raise FileNotFoundError(f"archive not found: {archive_path}")

    actual_sha = sha256_file(archive_path)
    if actual_sha != expected_sha256:
        raise ValueError(
            f"archive SHA-256 mismatch: got {actual_sha}, want {expected_sha256}"
        )

    if dest.is_symlink():
        raise ValueError(f"refusing symlink destination: {dest}")

    dest.mkdir(parents=True, exist_ok=True)
    os.chmod(dest, 0o755)

    for rel_dir in LIBRARY_DIRS:
        d = dest / rel_dir
        if d.is_symlink():
            raise ValueError(f"refusing symlink directory: {d}")
        d.mkdir(parents=True, exist_ok=True)
        os.chmod(d, 0o755)

    with tarfile.open(archive_path, "r:gz") as tf:
        members = {m.name: m for m in tf.getmembers()}
        idx_member = members.get("build/default/content/index.json")
        if idx_member is None or not idx_member.isfile():
            raise ValueError("archive missing build/default/content/index.json")
        index_entries = json.loads(tf.extractfile(idx_member).read().decode("utf-8"))

        seen_targets: set[Path] = set()
        for entry in index_entries:
            ctype = entry.get("type")
            raw_fname = entry.get("filename")
            if ctype not in TYPE_TO_DIR or not isinstance(raw_fname, str):
                continue
            rel_fname = safe_rel_filename(raw_fname)
            base_name = posixpath.basename(rel_fname)
            if ctype == "character" and base_name not in ALLOWED_CHARACTER_FILENAMES:
                continue

            member_name = f"build/default/content/{rel_fname}"
            member = members.get(member_name)
            if member is None or not member.isfile():
                raise ValueError(f"expected regular file in archive: {member_name}")

            target_dir = dest / TYPE_TO_DIR[ctype]
            target_file = target_dir / base_name
            if target_file in seen_targets:
                raise ValueError(f"duplicate destination filename: {target_file}")
            seen_targets.add(target_file)
            if target_file.is_symlink():
                raise ValueError(f"refusing symlink target: {target_file}")

            src_stream = tf.extractfile(member)
            assert src_stream is not None
            data = src_stream.read()
            tmp_fd, tmp_name = tempfile.mkstemp(prefix=".seed-", dir=dest.parent)
            try:
                with os.fdopen(tmp_fd, "wb") as tmp_f:
                    tmp_f.write(data)
                os.chmod(tmp_name, 0o644)
                os.replace(tmp_name, target_file)
            except BaseException:
                if os.path.exists(tmp_name):
                    os.unlink(tmp_name)
                raise

    # Create sysprompt/.migrated sentinel so SillyTavern never tries to write it on :ro mount.
    migrated = dest / "sysprompt" / ".migrated"
    if migrated.is_symlink():
        raise ValueError(f"refusing symlink target: {migrated}")
    migrated.write_bytes(b"")
    os.chmod(migrated, 0o644)

    # Build deterministic sorted SHA-256 manifest of all seeded files.
    manifest: list[tuple[str, str]] = []
    for root, dirs, files in os.walk(dest, followlinks=False):
        dirs.sort()
        files.sort()
        for fname in files:
            fpath = Path(root) / fname
            if fpath.is_symlink():
                raise ValueError(f"unexpected symlink in seeded library: {fpath}")
            rel = fpath.relative_to(dest).as_posix()
            manifest.append((sha256_file(fpath), rel))

    manifest.sort(key=lambda item: item[1])

    if manifest_out is not None:
        manifest_out.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"{digest}  {rel}\n" for digest, rel in manifest]
        manifest_out.write_text("".join(lines), encoding="utf-8")
        os.chmod(manifest_out, 0o644)

    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed Bailey curated library from ST 1.20.2 archive.")
    parser.add_argument("--archive", required=True, type=Path, help="Path to ST 1.20.2 tar.gz")
    parser.add_argument("--dest", required=True, type=Path, help="Destination library directory")
    parser.add_argument(
        "--expected-sha256",
        default=EXPECTED_ARCHIVE_SHA256,
        help="Expected SHA-256 of the ST archive",
    )
    parser.add_argument("--manifest", type=Path, default=None, help="Output SHA-256 manifest path")
    args = parser.parse_args(argv)

    manifest = seed_library(
        archive_path=args.archive,
        dest=args.dest,
        expected_sha256=args.expected_sha256,
        manifest_out=args.manifest,
    )
    print(f"seeded_files={len(manifest)} dest={args.dest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

