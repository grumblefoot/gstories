"""Offline tests for Bailey B0 scripts and library seeding.

Runs strictly against scratch paths on aiserver: never touches AMDServer, never
runs useradd/systemctl/nft/podman against the real host.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import subprocess
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

BAILEY_DIR = Path(__file__).resolve().parent.parent
B0_DIR = BAILEY_DIR / "b0"
sys.path.insert(0, str(B0_DIR))

import b0_seed_library  # noqa: E402


def _make_fake_st_archive(dest_tar: Path) -> str:
    """Create a minimal synthetic ST 1.20.2 tar.gz for offline unit tests."""
    index = [
        {"filename": "settings.json", "type": "settings"},
        {"filename": "themes/Dark Lite.json", "type": "theme"},
        {"filename": "backgrounds/_black.jpg", "type": "background"},
        {"filename": "default_Seraphina.png", "type": "character"},
        {"filename": "extra_card.png", "type": "character"},
        {"filename": "Eldoria.json", "type": "world"},
        {"filename": "user-default.png", "type": "avatar"},
        {"filename": "presets/instruct/Default.json", "type": "instruct"},
        {"filename": "presets/context/Default.json", "type": "context"},
        {"filename": "presets/sysprompt/Blank.json", "type": "sysprompt"},
        {"filename": "presets/reasoning/Blank.json", "type": "reasoning"},
        {"filename": "errors/url-not-found.html", "type": "error_page"},
        {"filename": "user.css", "type": "stylesheet"},
    ]
    files = {
        "build/default/content/index.json": json.dumps(index).encode(),
        "build/default/content/settings.json": b'{"test":true}',
        "build/default/content/themes/Dark Lite.json": b'{"theme":"dark"}',
        "build/default/content/backgrounds/_black.jpg": b"\xff\xd8\xff\xd9",
        "build/default/content/default_Seraphina.png": b"\x89PNG\r\n\x1a\n",
        "build/default/content/extra_card.png": b"\x89PNG\r\n\x1a\nEXTRA",
        "build/default/content/Eldoria.json": b'{"world":"eldoria"}',
        "build/default/content/user-default.png": b"\x89PNG\r\n\x1a\nAV",
        "build/default/content/presets/instruct/Default.json": b"{}",
        "build/default/content/presets/context/Default.json": b"{}",
        "build/default/content/presets/sysprompt/Blank.json": b"{}",
        "build/default/content/presets/reasoning/Blank.json": b"{}",
        "build/default/content/errors/url-not-found.html": b"<h1>404</h1>",
        "build/default/content/user.css": b"/* css */",
    }
    with tarfile.open(dest_tar, "w:gz") as tf:
        for name, content in files.items():
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            info.mode = 0o644
            tf.addfile(info, io.BytesIO(content))
    return hashlib.sha256(dest_tar.read_bytes()).hexdigest()


class TestB0LibrarySeeder(unittest.TestCase):
    def test_seed_library_populates_expected_dirs_and_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            archive = td_path / "st.tar.gz"
            sha = _make_fake_st_archive(archive)
            lib = td_path / "library"
            manifest_path = td_path / "manifest.sha256"

            manifest = b0_seed_library.seed_library(
                archive_path=archive,
                dest=lib,
                expected_sha256=sha,
                manifest_out=manifest_path,
            )

            # All 24 required directories exist with mode 0755
            for rel_dir in b0_seed_library.LIBRARY_DIRS:
                d = lib / rel_dir
                self.assertTrue(d.is_dir(), f"missing dir {rel_dir}")
                self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o755)

            # Expected seeded files present with mode 0644
            seeded_rels = {rel for _, rel in manifest}
            self.assertIn("characters/default_Seraphina.png", seeded_rels)
            self.assertIn("themes/Dark Lite.json", seeded_rels)
            self.assertIn("backgrounds/_black.jpg", seeded_rels)
            self.assertIn("User Avatars/user-default.png", seeded_rels)
            self.assertIn("sysprompt/.migrated", seeded_rels)
            self.assertIn("instruct/Default.json", seeded_rels)

            # Excluded items must NOT be seeded
            self.assertNotIn("characters/extra_card.png", seeded_rels)
            self.assertNotIn("worlds/Eldoria.json", seeded_rels)
            self.assertEqual(list((lib / "worlds").iterdir()), [])
            self.assertEqual(list((lib / "_uploads").iterdir()), [])
            self.assertEqual(list((lib / "extensions").iterdir()), [])

            # File modes are 0644 and manifest verifies with sha256sum -c
            for _, rel in manifest:
                f = lib / rel
                self.assertEqual(stat.S_IMODE(f.stat().st_mode), 0o644)
            res = subprocess.run(
                ["sha256sum", "-c", "--quiet", str(manifest_path)],
                cwd=lib,
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stderr)

    def test_seed_library_rejects_bad_archive_sha(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            archive = td_path / "st.tar.gz"
            _make_fake_st_archive(archive)
            with self.assertRaises(ValueError):
                b0_seed_library.seed_library(
                    archive_path=archive,
                    dest=td_path / "lib",
                    expected_sha256="0" * 64,
                )

    def test_seed_library_refuses_symlink_dest(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            archive = td_path / "st.tar.gz"
            sha = _make_fake_st_archive(archive)
            real = td_path / "real"
            real.mkdir()
            link = td_path / "link"
            link.symlink_to(real)
            with self.assertRaises(ValueError):
                b0_seed_library.seed_library(
                    archive_path=archive,
                    dest=link,
                    expected_sha256=sha,
                )

    def test_safe_rel_filename_blocks_traversal(self) -> None:
        for bad in ("../evil.json", "/etc/passwd", "a/../../b", "a\\b", ""):
            with self.assertRaises(ValueError):
                b0_seed_library.safe_rel_filename(bad)


class TestB0StaticChecks(unittest.TestCase):
    def test_shell_scripts_syntax_valid(self) -> None:
        for script in ("b0_build_images.sh", "b0_setup_host_stores.sh"):
            res = subprocess.run(
                ["bash", "-n", str(B0_DIR / script)],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(res.returncode, 0, f"{script}: {res.stderr}")

    def test_containerfile_pins_node_digest_and_strips_npm(self) -> None:
        text = (B0_DIR / "Containerfile.st").read_text(encoding="utf-8")
        self.assertIn("FROM docker.io/library/node@sha256:", text)
        self.assertIn("USER 10002:10002", text)
        self.assertIn("/usr/local/bin/npm", text)
        self.assertIn("/usr/local/bin/npx", text)
        self.assertIn("/usr/local/bin/corepack", text)
        self.assertIn("/var/lib/st/data/_errors", text)
        self.assertIn("/var/lib/st/data/_css", text)

    def test_committed_library_manifest_exists_and_has_expected_entries(self) -> None:
        manifest_path = B0_DIR / "library_manifest.sha256"
        self.assertTrue(manifest_path.is_file(), "b0/library_manifest.sha256 must be committed")
        lines = [ln.strip() for ln in manifest_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertGreater(len(lines), 100)
        rels = {ln.split("  ", 1)[1] for ln in lines}
        self.assertIn("characters/default_Seraphina.png", rels)
        self.assertIn("sysprompt/.migrated", rels)
        self.assertNotIn("worlds/Eldoria.json", rels)


if __name__ == "__main__":
    unittest.main()

