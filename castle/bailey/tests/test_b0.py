"""Offline tests for Bailey B0 scripts, library seeding, and host-store setup.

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

PINNED_IDS = {
    "localhost/bailey-pgvector:pg16": "5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596",
    "localhost/bailey-spm:v0.6.0": "7af3ab9d3fe9cf9318e578ed05188dc3c4bd012493bfb8946134f22ad5d0b640",
    "localhost/bailey-st:1.20.2": "40705ad485787aa8862fcee44e09b0eb42f0b00f17b9d150846255f32c214841",
}


def _make_fake_st_archive(
    dest_tar: Path,
    extra_entries: list[dict[str, str]] | None = None,
    symlink_member: str | None = None,
) -> str:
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
    if extra_entries:
        index.extend(extra_entries)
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
            if symlink_member == name:
                info = tarfile.TarInfo(name=name)
                info.type = tarfile.SYMTYPE
                info.linkname = "/etc/passwd"
                tf.addfile(info)
                continue
            info = tarfile.TarInfo(name=name)
            info.size = len(content)
            info.mode = 0o644
            tf.addfile(info, io.BytesIO(content))
    return hashlib.sha256(dest_tar.read_bytes()).hexdigest()


def _install_stub_podman(bin_dir: Path, state_dir: Path, wrong_id_for: str = "") -> None:
    """Install a stub `podman` script in bin_dir backed by state_dir."""
    stub = bin_dir / "podman"
    stub.write_text(
        f"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path

state = Path({str(state_dir)!r})
state.mkdir(parents=True, exist_ok=True)
db_path = state / "loaded.json"
db = json.loads(db_path.read_text()) if db_path.exists() else {{}}
pinned = {PINNED_IDS!r}
wrong_for = {wrong_id_for!r}

args = sys.argv[1:]
if args[:2] == ["load", "-i"]:
    arc = Path(args[2]).name
    if "pgvector" in arc:
        tag = "localhost/bailey-pgvector:pg16"
    elif "spm" in arc:
        tag = "localhost/bailey-spm:v0.6.0"
    elif "st" in arc:
        tag = "localhost/bailey-st:1.20.2"
    else:
        sys.exit(1)
    db[tag] = "deadbeef" * 8 if tag == wrong_for else pinned[tag]
    db_path.write_text(json.dumps(db))
    # Simulate root-only containers/storage metadata before chmod -R a+rX,go-w
    conf = os.environ.get("CONTAINERS_STORAGE_CONF", "")
    if conf:
        for ln in Path(conf).read_text().splitlines():
            if ln.startswith("graphroot = "):
                gr = Path(ln.split('"', 2)[1])
                (gr / "overlay-images").mkdir(parents=True, exist_ok=True)
                os.chmod(gr / "overlay-images", 0o700)
                f = gr / "overlay-images" / "images.json"
                f.write_text("[]")
                os.chmod(f, 0o600)
                # Simulate overlay/l/ symlinks (mode 0777 on Linux) created by real overlay stores
                (gr / "overlay" / "l").mkdir(parents=True, exist_ok=True)
                link = gr / "overlay" / "l" / "SHORTID"
                if not link.exists() and not link.is_symlink():
                    link.symlink_to("../layer/diff")
    sys.exit(0)
if args[:2] == ["image", "exists"]:
    sys.exit(0 if args[2] in db else 1)
if args[:2] == ["image", "inspect"]:
    tag = args[-1]
    if tag not in db:
        sys.exit(1)
    print(db[tag])
    sys.exit(0)
sys.exit(2)
""",
        encoding="utf-8",
    )
    os.chmod(stub, 0o755)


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

            for rel_dir in b0_seed_library.LIBRARY_DIRS:
                d = lib / rel_dir
                self.assertTrue(d.is_dir(), f"missing dir {rel_dir}")
                self.assertEqual(stat.S_IMODE(d.stat().st_mode), 0o755)

            seeded_rels = {rel for _, rel in manifest}
            self.assertIn("characters/default_Seraphina.png", seeded_rels)
            self.assertIn("themes/Dark Lite.json", seeded_rels)
            self.assertIn("backgrounds/_black.jpg", seeded_rels)
            self.assertIn("User Avatars/user-default.png", seeded_rels)
            self.assertIn("sysprompt/.migrated", seeded_rels)
            self.assertIn("instruct/Default.json", seeded_rels)

            self.assertNotIn("characters/extra_card.png", seeded_rels)
            self.assertNotIn("worlds/Eldoria.json", seeded_rels)
            self.assertEqual(list((lib / "worlds").iterdir()), [])
            self.assertEqual(list((lib / "_uploads").iterdir()), [])
            self.assertEqual(list((lib / "extensions").iterdir()), [])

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

    def test_seed_library_refuses_symlinks_and_nonregular_members(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            archive = td_path / "st.tar.gz"
            sha = _make_fake_st_archive(archive)

            # 1. Symlink destination
            real = td_path / "real"
            real.mkdir()
            link = td_path / "link"
            link.symlink_to(real)
            with self.assertRaises(ValueError):
                b0_seed_library.seed_library(archive, link, expected_sha256=sha)

            # 2. Symlink subdirectory
            lib2 = td_path / "lib2"
            lib2.mkdir()
            (lib2 / "themes").symlink_to(real)
            with self.assertRaises(ValueError):
                b0_seed_library.seed_library(archive, lib2, expected_sha256=sha)

            # 3. Symlink target file
            lib3 = td_path / "lib3"
            (lib3 / "themes").mkdir(parents=True)
            (lib3 / "themes" / "Dark Lite.json").symlink_to(real / "nope")
            with self.assertRaises(ValueError):
                b0_seed_library.seed_library(archive, lib3, expected_sha256=sha)

            # 4. Non-regular archive member (symlink inside tar)
            bad_arc = td_path / "bad.tar.gz"
            bad_sha = _make_fake_st_archive(
                bad_arc, symlink_member="build/default/content/themes/Dark Lite.json"
            )
            with self.assertRaises(ValueError):
                b0_seed_library.seed_library(bad_arc, td_path / "lib4", expected_sha256=bad_sha)

    def test_seed_library_refuses_duplicate_basenames(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            archive = td_path / "dup.tar.gz"
            sha = _make_fake_st_archive(
                archive,
                extra_entries=[{"filename": "themes/Dark Lite.json", "type": "theme"}],
            )
            with self.assertRaises(ValueError):
                b0_seed_library.seed_library(archive, td_path / "lib", expected_sha256=sha)

    def test_safe_rel_filename_blocks_traversal(self) -> None:
        for bad in ("../evil.json", "/etc/passwd", "a/../../b", "a\\b", ""):
            with self.assertRaises(ValueError):
                b0_seed_library.safe_rel_filename(bad)


class TestB0SetupHostStores(unittest.TestCase):
    def _prep_fixture(self, td_path: Path, wrong_id_for: str = "") -> dict[str, Path]:
        test_root = td_path / "root"
        stage = td_path / "stage"
        bin_dir = td_path / "bin"
        podman_state = td_path / "podman_state"
        stage.mkdir()
        bin_dir.mkdir()
        _install_stub_podman(bin_dir, podman_state, wrong_id_for=wrong_id_for)

        # Create synthetic OCI archives and matching images.sha256
        lines = []
        for name in (
            "bailey-pgvector-pg16.oci.tar",
            "bailey-spm-v0.6.0.oci.tar",
            "bailey-st-1.20.2.oci.tar",
        ):
            p = stage / name
            p.write_bytes(f"fake-oci-{name}".encode())
            lines.append(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {name}\n")
        images_manifest = td_path / "images.sha256"
        images_manifest.write_text("".join(lines), encoding="utf-8")

        # Use the real pinned ST 1.20.2 archive if present, else skip real-archive check.
        # For fast deterministic offline tests, we patch a copy of b0_seed_library.py only via
        # a synthetic archive? Better: if real archive is present on aiserver, test against it;
        # otherwise use synthetic archive with a thin wrapper.
        real_st = Path.home() / "staging/amdserver-st-1.20.2/SillyTavern-1.20.2-built-node26.tar.gz"
        self.assertTrue(real_st.is_file(), "expected staged ST 1.20.2 archive on aiserver")
        return {
            "test_root": test_root,
            "stage": stage,
            "bin_dir": bin_dir,
            "images_manifest": images_manifest,
            "st_archive": real_st,
        }

    def _run_setup(self, fx: dict[str, Path], *args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["BAILEY_TEST_ROOT"] = str(fx["test_root"])
        env["PATH"] = f"{fx['bin_dir']}:{env.get('PATH', '')}"
        return subprocess.run(
            ["bash", str(B0_DIR / "b0_setup_host_stores.sh"), *args],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_apply_check_rollback_happy_path_and_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            fx = self._prep_fixture(td_path)

            # 1. Partial images.sha256 is rejected
            partial = td_path / "partial.sha256"
            partial.write_text(fx["images_manifest"].read_text().splitlines()[0] + "\n")
            res = self._run_setup(
                fx,
                "apply",
                "--stage-dir", str(fx["stage"]),
                "--st-archive", str(fx["st_archive"]),
                "--images-manifest", str(partial),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("expected", res.stderr)

            # 2. Tampered archive is rejected
            orig = (fx["stage"] / "bailey-spm-v0.6.0.oci.tar").read_bytes()
            (fx["stage"] / "bailey-spm-v0.6.0.oci.tar").write_bytes(b"TAMPERED")
            res = self._run_setup(
                fx,
                "apply",
                "--stage-dir", str(fx["stage"]),
                "--st-archive", str(fx["st_archive"]),
                "--images-manifest", str(fx["images_manifest"]),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("FAILED", res.stdout + res.stderr)
            (fx["stage"] / "bailey-spm-v0.6.0.oci.tar").write_bytes(orig)

            # 3. Missing library manifest is rejected
            res = self._run_setup(
                fx,
                "apply",
                "--stage-dir", str(fx["stage"]),
                "--st-archive", str(fx["st_archive"]),
                "--images-manifest", str(fx["images_manifest"]),
                "--manifest", str(td_path / "nonexistent.sha256"),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("missing library manifest", res.stderr)

            # 4. Happy-path apply (includes overlay/l symlink in stub store)
            res = self._run_setup(
                fx,
                "apply",
                "--stage-dir", str(fx["stage"]),
                "--st-archive", str(fx["st_archive"]),
                "--images-manifest", str(fx["images_manifest"]),
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

            # Verify chmod -R a+rX,go-w made overlay-images/images.json readable by others
            img_json = fx["test_root"] / "var/lib/bailey/imagestore/overlay-images/images.json"
            self.assertTrue(bool(stat.S_IMODE(img_json.stat().st_mode) & stat.S_IROTH))

            # 5. Happy-path check
            res = self._run_setup(fx, "check")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

            # 5b. Genuinely group/world-writable regular file in imagestore fails check
            os.chmod(img_json, 0o664)
            res = self._run_setup(fx, "check")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("group/world-writable", res.stderr)
            os.chmod(img_json, 0o644)

            # 6. Extra unlisted file in library fails check AND blocks rollback
            extra = fx["test_root"] / "var/lib/bailey/library/characters/stray.png"
            extra.write_bytes(b"stray")
            os.chmod(extra, 0o644)
            res = self._run_setup(fx, "check")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("extra=1", res.stderr)
            res = self._run_setup(fx, "rollback")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("extra or altered", res.stderr)
            extra.unlink()

            # 7. Non-empty users dir blocks rollback
            (fx["test_root"] / "var/lib/bailey/users/bu-12345678").mkdir()
            res = self._run_setup(fx, "rollback")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("non-empty", res.stderr)
            (fx["test_root"] / "var/lib/bailey/users/bu-12345678").rmdir()

            # 8. Non-empty instances.json blocks rollback
            inst_json = fx["test_root"] / "etc/bailey/instances.json"
            inst_json.parent.mkdir(parents=True, exist_ok=True)
            inst_json.write_text('{"instances":[{"user_id":"u_12345678"}]}')
            res = self._run_setup(fx, "rollback")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("instances.json", res.stderr)
            inst_json.unlink()

            # 9. Partial library (missing files) still rolls back cleanly
            (fx["test_root"] / "var/lib/bailey/library/sysprompt/.migrated").unlink()
            res = self._run_setup(fx, "rollback")
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertFalse((fx["test_root"] / "var/lib/bailey/imagestore").exists())
            self.assertFalse((fx["test_root"] / "var/lib/bailey/library").exists())

    def test_wrong_image_id_fails_apply_and_rolls_back_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._prep_fixture(Path(td), wrong_id_for="localhost/bailey-spm:v0.6.0")
            res = self._run_setup(
                fx,
                "apply",
                "--stage-dir", str(fx["stage"]),
                "--st-archive", str(fx["st_archive"]),
                "--images-manifest", str(fx["images_manifest"]),
            )
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("image ID mismatch", res.stderr)
            # Rollback must recover cleanly even though library is still empty
            rb = self._run_setup(fx, "rollback")
            self.assertEqual(rb.returncode, 0, rb.stderr + rb.stdout)
            self.assertFalse((fx["test_root"] / "var/lib/bailey/imagestore").exists())

    def test_rollback_unmounts_submounts_and_stops_if_mount_remains(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            fx = self._prep_fixture(td_path)
            res = self._run_setup(
                fx,
                "apply",
                "--stage-dir", str(fx["stage"]),
                "--st-archive", str(fx["st_archive"]),
                "--images-manifest", str(fx["images_manifest"]),
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

            overlay_mount = str(fx["test_root"] / "var/lib/bailey/imagestore/overlay")
            mount_state = td_path / "mounts.txt"
            mount_state.write_text(f"/\n{overlay_mount}\n", encoding="utf-8")

            # Stub findmnt & umount (first case: umount fails to clear -> rollback refuses)
            findmnt_stub = fx["bin_dir"] / "findmnt"
            findmnt_stub.write_text(
                f"#!/usr/bin/env bash\ncat {str(mount_state)!r}\n",
                encoding="utf-8",
            )
            os.chmod(findmnt_stub, 0o755)
            umount_stub = fx["bin_dir"] / "umount"
            umount_stub.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            os.chmod(umount_stub, 0o755)

            rb_stuck = self._run_setup(fx, "rollback")
            self.assertNotEqual(rb_stuck.returncode, 0)
            self.assertIn("mounts remain", rb_stuck.stderr)
            self.assertTrue((fx["test_root"] / "var/lib/bailey/imagestore").exists())

            # Second case: umount removes the mount entry -> rollback succeeds
            umount_stub.write_text(
                f"""#!/usr/bin/env python3
import sys
from pathlib import Path
p = Path({str(mount_state)!r})
lines = [ln for ln in p.read_text().splitlines() if ln != sys.argv[1]]
p.write_text("\\n".join(lines) + "\\n")
""",
                encoding="utf-8",
            )
            os.chmod(umount_stub, 0o755)
            rb_ok = self._run_setup(fx, "rollback")
            self.assertEqual(rb_ok.returncode, 0, rb_ok.stderr + rb_ok.stdout)
            self.assertFalse((fx["test_root"] / "var/lib/bailey/imagestore").exists())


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
        self.assertIn("a+rX,go-w,a-s", text)
        self.assertIn("/usr/local/bin/npm", text)
        self.assertIn("/usr/local/bin/npx", text)
        self.assertIn("/usr/local/bin/corepack", text)
        self.assertIn("/var/lib/st/data/_errors", text)
        self.assertIn("/var/lib/st/data/_css", text)

    def test_committed_manifests_exist(self) -> None:
        lib_manifest = B0_DIR / "library_manifest.sha256"
        img_manifest = B0_DIR / "images.sha256"
        self.assertTrue(lib_manifest.is_file())
        self.assertTrue(img_manifest.is_file())
        lines = [ln.strip() for ln in lib_manifest.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(lines), 160)
        rels = {ln.split("  ", 1)[1] for ln in lines}
        self.assertIn("characters/default_Seraphina.png", rels)
        self.assertIn("sysprompt/.migrated", rels)
        self.assertNotIn("worlds/Eldoria.json", rels)
        img_lines = [ln.strip() for ln in img_manifest.read_text(encoding="utf-8").splitlines() if ln.strip()]
        self.assertEqual(len(img_lines), 3)


if __name__ == "__main__":
    unittest.main()
