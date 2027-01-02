"""Offline unit tests for royal succession Increment A1 (gs-appoint & gs_appoint_install.sh).

Runs offline without root under both stdlib unittest (`/usr/bin/python3 -IB -m unittest`)
and pytest (`pytest royalty/succession/tests/test_gs_appoint.py`).
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import hashlib
import importlib.machinery
import importlib.util
import io
import os
import pty
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[3]
SUCCESSION_DIR = REPO_ROOT / "royalty" / "succession"
GS_APPOINT_SCRIPT = SUCCESSION_DIR / "gs-appoint"
INSTALL_SCRIPT = SUCCESSION_DIR / "gs_appoint_install.sh"

VALID_COMMIT = "a" * 40
VALID_SHA256 = "b" * 64
VALID_REVIEW_SHA = "c" * 64
VALID_REVIEW = f"docs/audits/geneline_gen1_r3_gemini.md:{VALID_REVIEW_SHA}"


def _load_gs_appoint():
    name = "gs_appoint_under_test"
    loader = importlib.machinery.SourceFileLoader(name, str(GS_APPOINT_SCRIPT))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


gs_appoint = _load_gs_appoint()


class GsAppointTestBase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.root = Path(self._tmpdir.name)
        self.base_dir = self.root / "gstories"
        self.hist_dir = self.base_dir / "appointments.d"
        self.appt_path = self.base_dir / "appointments"
        self.lock_path = self.base_dir / ".appointments.lock"
        self.base_dir.mkdir(mode=0o755)
        self.hist_dir.mkdir(mode=0o755)
        os.chmod(self.base_dir, 0o755)
        os.chmod(self.hist_dir, 0o755)

        self._patches = [
            mock.patch.object(gs_appoint, "BASE_DIR", str(self.base_dir)),
            mock.patch.object(gs_appoint, "APPOINTMENTS_PATH", str(self.appt_path)),
            mock.patch.object(gs_appoint, "HISTORY_DIR", str(self.hist_dir)),
            mock.patch.object(gs_appoint, "LOCK_PATH", str(self.lock_path)),
            mock.patch.object(gs_appoint, "EXPECTED_UID", os.geteuid()),
            mock.patch.object(gs_appoint, "EXPECTED_GID", os.getegid()),
            mock.patch.object(gs_appoint, "RESTORECON_PATH", ""),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        # Restore write bits if a test made directories read-only.
        for d in (self.hist_dir, self.base_dir):
            if d.exists() and not d.is_symlink():
                try:
                    os.chmod(d, 0o755)
                except OSError:
                    pass
        self._tmpdir.cleanup()

    @contextlib.contextmanager
    def pty_answer(self, payload: bytes):
        master_fd, slave_fd = pty.openpty()
        try:
            tty_name = os.ttyname(slave_fd)
            if payload:
                os.write(master_fd, payload)
            else:
                # Close master to deliver immediate EOF on slave read.
                os.close(master_fd)
                master_fd = -1
            with mock.patch.object(gs_appoint, "TTY_PATH", tty_name):
                yield master_fd
        finally:
            os.close(slave_fd)
            if master_fd >= 0:
                os.close(master_fd)

    def run_cli(self, argv: list[str], tty_input: bytes | None = b"yes\n") -> tuple[int, str, str]:
        out = io.StringIO()
        err = io.StringIO()
        if tty_input is None:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                rc = gs_appoint.main(argv)
        else:
            with self.pty_answer(tty_input):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                    rc = gs_appoint.main(argv)
        return rc, out.getvalue(), err.getvalue()

    def add_gen_args(
        self,
        gen: str = "1",
        *,
        agent: str = "gstories-royal-chat-gen1",
        appointed: str = "2026-12-28",
        seed_commit: str = VALID_COMMIT,
        seed_sha256: str = VALID_SHA256,
        review: str = VALID_REVIEW,
        role: str | None = None,
        status: str | None = None,
        ended: str | None = None,
    ) -> list[str]:
        argv = [
            "--add-gen",
            gen,
            "--agent",
            agent,
            "--appointed",
            appointed,
            "--seed-commit",
            seed_commit,
            "--seed-sha256",
            seed_sha256,
            "--review",
            review,
        ]
        if role is not None:
            argv.extend(["--role", role])
        if status is not None:
            argv.extend(["--status", status])
        if ended is not None:
            argv.extend(["--ended", ended])
        return argv


class ValidationRulesTests(GsAppointTestBase):
    def test_gen_validation_accepts_and_refuses(self) -> None:
        self.assertEqual(gs_appoint.validate_gen("1"), 1)
        self.assertEqual(gs_appoint.validate_gen("42"), 42)
        for bad in (
            "",
            "0",
            "-1",
            "+1",
            "01",
            "1_0",
            "1 ",
            " 1",
            "1\n",
            "1\t",
            "abc",
            "\u0661",
            "1" * 10,
            "9" * 5000,
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.validate_gen(bad)

    def test_role_validation_accepts_and_refuses(self) -> None:
        self.assertEqual(gs_appoint.validate_role("royalty"), "royalty")
        for bad in ("", "ROYALTY", "noble", "watcher", "steward", "royalty\n", "royalty "):
            with self.subTest(bad=bad):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.validate_role(bad)

    def test_agent_validation_accepts_and_refuses(self) -> None:
        for good in ("a", "gstories-royal-chat-gen1", "gen_2.0-rc1", "x" * 64):
            with self.subTest(good=good):
                self.assertEqual(gs_appoint.validate_agent(good), good)
        for bad in (
            "",
            "x" * 65,
            "Gen1",
            "agent name",
            "agent'1",
            'agent"1',
            "agent/1",
            "agent:1",
            "agent\t1",
            "agent\n",
        ):
            with self.subTest(bad=bad):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.validate_agent(bad)

    def test_dates_and_status_invariants_accept_and_refuse(self) -> None:
        # Valid leap-year date and ended >= appointed.
        row = gs_appoint.build_and_validate_row(
            gen_raw="1",
            role_raw="royalty",
            agent_raw="gen1",
            appointed_raw="2028-02-29",
            ended_raw="2028-02-29",
            status_raw="ended",
            seed_commit_raw=VALID_COMMIT,
            seed_sha256_raw=VALID_SHA256,
            review_raw=VALID_REVIEW,
        )
        self.assertEqual(row.appointed, "2028-02-29")

        # Invalid calendar dates (non-leap Feb 29, Apr 31, month 13, compact ISO, week ISO).
        for bad_date in (
            "2027-02-29",
            "2027-04-31",
            "2027-13-01",
            "2027-00-10",
            "2027-01-00",
            "2027-1-1",
            "20270101",
            "2027-W01-1",
            "2027-01-01\n",
            "-",
        ):
            with self.subTest(bad_date=bad_date):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.parse_calendar_date("appointed", bad_date)

        # status=active requires ended="-"
        with self.assertRaises(gs_appoint.AppointError):
            gs_appoint.build_and_validate_row(
                gen_raw="1",
                role_raw="royalty",
                agent_raw="gen1",
                appointed_raw="2027-01-01",
                ended_raw="2027-01-02",
                status_raw="active",
                seed_commit_raw=VALID_COMMIT,
                seed_sha256_raw=VALID_SHA256,
                review_raw=VALID_REVIEW,
            )

        # status=ended requires real date >= appointed
        for bad_ended in ("-", "2026-12-31"):
            with self.subTest(bad_ended=bad_ended):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.build_and_validate_row(
                        gen_raw="1",
                        role_raw="royalty",
                        agent_raw="gen1",
                        appointed_raw="2027-01-01",
                        ended_raw=bad_ended,
                        status_raw="ended",
                        seed_commit_raw=VALID_COMMIT,
                        seed_sha256_raw=VALID_SHA256,
                        review_raw=VALID_REVIEW,
                    )

    def test_lowercase_hex_validation_accepts_and_refuses(self) -> None:
        good40 = "0123456789abcdef" * 2 + "01234567"
        good64 = "0123456789abcdef" * 4
        self.assertEqual(gs_appoint.validate_hex40("seed_commit", good40), good40)
        self.assertEqual(gs_appoint.validate_hex64("seed_sha256", good64), good64)

        for bad40 in ("a" * 39, "a" * 41, "A" * 40, "g" * 40, good40 + "\n", good40 + " "):
            with self.subTest(bad40=bad40):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.validate_hex40("seed_commit", bad40)

        for bad64 in ("a" * 63, "a" * 65, "A" * 64, "g" * 64, good64 + "\n", good64 + "\t"):
            with self.subTest(bad64=bad64):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.validate_hex64("seed_sha256", bad64)

    def test_review_path_and_hex_validation_accepts_and_refuses(self) -> None:
        for good_path in (
            "docs/audits/geneline_gen1_r3_gemini.md",
            "report_v1.2-final.md",
            "A/B_c-1.2/review.md",
        ):
            val = f"{good_path}:{VALID_REVIEW_SHA}"
            with self.subTest(good=val):
                self.assertEqual(gs_appoint.validate_review(val), val)

        bad_reviews = (
            VALID_REVIEW_SHA,
            f":{VALID_REVIEW_SHA}",
            f"docs/audits/r.md:extra:{VALID_REVIEW_SHA}",
            f"/docs/audits/r.md:{VALID_REVIEW_SHA}",
            f"docs/audits/:{VALID_REVIEW_SHA}",
            f"../docs/audits/r.md:{VALID_REVIEW_SHA}",
            f"docs/../audits/r.md:{VALID_REVIEW_SHA}",
            f"docs/audits/..:{VALID_REVIEW_SHA}",
            f"..:{VALID_REVIEW_SHA}",
            f"./docs/audits/r.md:{VALID_REVIEW_SHA}",
            f"docs/./audits/r.md:{VALID_REVIEW_SHA}",
            f"docs//audits/r.md:{VALID_REVIEW_SHA}",
            f"docs/audits/r 1.md:{VALID_REVIEW_SHA}",
            f"docs/audits/r\t1.md:{VALID_REVIEW_SHA}",
            f"docs/audits/r.md\n:{VALID_REVIEW_SHA}",
            f"docs/audits/r.md:{'A' * 64}",
            f"docs/audits/r.md:{'a' * 63}",
            f"docs/audits/r.md:{VALID_REVIEW_SHA}\n",
        )
        for bad in bad_reviews:
            with self.subTest(bad=bad):
                with self.assertRaises(gs_appoint.AppointError):
                    gs_appoint.validate_review(bad)

    def test_cli_flag_hygiene_and_non_root_writer_refusal(self) -> None:
        # Abbreviated flags, duplicate flags, and cross-mode flags are rejected with exit 2.
        for bad_argv in (
            [],
            ["--ch"],
            ["--check", "--agent", "gen1"],
            ["--check", "--check"],
            ["--end-gen", "1"],
            ["--end-gen", "1", "--ended", "2027-01-01", "--agent", "gen1"],
            self.add_gen_args("1") + ["--agent", "duplicate"],
            self.add_gen_args("1", status="ended"),  # missing --ended
            self.add_gen_args("1", ended="2027-01-01"),  # missing --status ended
            self.add_gen_args("1", status="active", ended="2027-01-01"),
            self.add_gen_args("1", status="bogus"),
        ):
            with self.subTest(bad_argv=bad_argv):
                rc, _, _ = self.run_cli(bad_argv, tty_input=None)
                self.assertEqual(rc, 2)

        # Writer mode refuses when effective UID does not match EXPECTED_UID (0).
        with mock.patch.object(gs_appoint, "EXPECTED_UID", os.geteuid() + 1):
            rc, _, err = self.run_cli(self.add_gen_args("1"))
            self.assertEqual(rc, 1)
            self.assertIn("must run as root", err)
            self.assertFalse(self.appt_path.exists())


class WorkflowAndInvariantsTests(GsAppointTestBase):
    def test_generation_1_exception_and_first_use_handover(self) -> None:
        # Step 1 (First use): record Generation 1 as an ended historical generation
        # pinning its closing seed 0.9 and passing hand-over review.
        rc1, out1, err1 = self.run_cli(
            self.add_gen_args(
                "1",
                agent="gstories-royal-chat-gen1",
                appointed="2026-12-28",
                status="ended",
                ended="2027-01-01",
            )
        )
        self.assertEqual(rc1, 0, msg=err1)
        self.assertIn("--- Current", out1)
        self.assertIn("--- Proposed", out1)
        self.assertIn("--- Difference ---", out1)
        self.assertTrue(self.appt_path.is_file())
        self.assertEqual(stat.S_IMODE(self.appt_path.stat().st_mode), 0o644)
        # First creation writes NO snapshot to appointments.d/.
        self.assertEqual(list(self.hist_dir.iterdir()), [])

        # Between step 1 and step 2: zero active lines -> --check exits 3.
        rc_mid, out_mid, err_mid = self.run_cli(["--check"], tty_input=None)
        self.assertEqual(rc_mid, 3, msg=err_mid)
        self.assertEqual(out_mid.strip(), "no active appointment")

        step1_bytes = self.appt_path.read_bytes()

        # Step 2 (First use): add Generation 2 as active, inheriting the exact same
        # seed_commit, seed_sha256, and passing review as Generation 1's closing row.
        rc2, out2, err2 = self.run_cli(
            self.add_gen_args(
                "2",
                agent="gstories-royal-chat-gen2",
                appointed="2027-01-01",
            )
        )
        self.assertEqual(rc2, 0, msg=err2)
        self.assertIn("gstories-royal-chat-gen2", out2)

        # Snapshot + .sha256 of Step 1's bytes created with mode 0444.
        hist_files = sorted(p.name for p in self.hist_dir.iterdir())
        self.assertEqual(len(hist_files), 2)
        snap_file = self.hist_dir / hist_files[0]
        sha_file = self.hist_dir / hist_files[1]
        self.assertEqual(sha_file.name, f"{snap_file.name}.sha256")
        self.assertEqual(stat.S_IMODE(snap_file.stat().st_mode), 0o444)
        self.assertEqual(stat.S_IMODE(sha_file.stat().st_mode), 0o444)
        self.assertEqual(snap_file.read_bytes(), step1_bytes)
        expected_sha_line = f"{hashlib.sha256(step1_bytes).hexdigest()}  {snap_file.name}\n"
        self.assertEqual(sha_file.read_text(encoding="ascii"), expected_sha_line)

        # --check now exits 0 and prints Generation 2's active line.
        rc_chk, out_chk, err_chk = self.run_cli(["--check"], tty_input=None)
        self.assertEqual(rc_chk, 0, msg=err_chk)
        self.assertEqual(
            out_chk,
            f"2\troyalty\tgstories-royal-chat-gen2\t2027-01-01\t-\tactive\t"
            f"{VALID_COMMIT}\t{VALID_SHA256}\t{VALID_REVIEW}\n",
        )

    def test_increasing_gen_and_refusing_second_active(self) -> None:
        # Cannot start at gen 2 when file is absent.
        rc, _, err = self.run_cli(self.add_gen_args("2"))
        self.assertEqual(rc, 1)
        self.assertIn("expected 1", err)
        self.assertFalse(self.appt_path.exists())

        # Create active gen 1.
        rc, _, err = self.run_cli(self.add_gen_args("1", appointed="2027-01-01"))
        self.assertEqual(rc, 0, msg=err)
        before = self.appt_path.read_bytes()

        # Refuses adding gen 2 while gen 1 for royalty is active (both active and ended).
        for extra in ({}, {"status": "ended", "ended": "2027-01-01"}):
            rc2, _, err2 = self.run_cli(self.add_gen_args("2", appointed="2027-01-01", **extra))
            self.assertEqual(rc2, 1)
            self.assertIn("already has an active line", err2)
            self.assertEqual(self.appt_path.read_bytes(), before)

        # End gen 1, then verify skipping gen 2 (trying --add-gen 3 or duplicate 1) is refused.
        rc_end, _, err_end = self.run_cli(["--end-gen", "1", "--ended", "2027-01-02"])
        self.assertEqual(rc_end, 0, msg=err_end)
        after_end = self.appt_path.read_bytes()

        for bad_gen in ("1", "3"):
            rc_bad, _, err_bad = self.run_cli(self.add_gen_args(bad_gen, appointed="2027-01-02"))
            self.assertEqual(rc_bad, 1)
            self.assertIn("expected 2", err_bad)
            self.assertEqual(self.appt_path.read_bytes(), after_end)

    def test_end_gen_refuses_missing_already_ended_or_early_date(self) -> None:
        # Missing file -> generation not found.
        rc, _, err = self.run_cli(["--end-gen", "1", "--ended", "2027-01-01"])
        self.assertEqual(rc, 1)
        self.assertIn("not found", err)

        # Add active gen 1 on 2027-01-05.
        rc, _, _ = self.run_cli(self.add_gen_args("1", appointed="2027-01-05"))
        self.assertEqual(rc, 0)

        # Refuses missing gen 2.
        rc, _, err = self.run_cli(["--end-gen", "2", "--ended", "2027-01-06"])
        self.assertEqual(rc, 1)
        self.assertIn("not found", err)

        # Refuses ended date before appointed date.
        rc, _, err = self.run_cli(["--end-gen", "1", "--ended", "2027-01-04"])
        self.assertEqual(rc, 1)
        self.assertIn("on or after appointed", err)

        # Valid --end-gen succeeds.
        rc, _, err = self.run_cli(["--end-gen", "1", "--ended", "2027-01-05"])
        self.assertEqual(rc, 0, msg=err)

        # Second --end-gen on already-ended gen 1 is refused.
        ended_bytes = self.appt_path.read_bytes()
        rc, _, err = self.run_cli(["--end-gen", "1", "--ended", "2027-01-06"])
        self.assertEqual(rc, 1)
        self.assertIn("already ended", err)
        self.assertEqual(self.appt_path.read_bytes(), ended_bytes)


class TtySnapshotAndAtomicWriteTests(GsAppointTestBase):
    def test_non_tty_yes_and_non_exact_yes_are_refused(self) -> None:
        # 1. Regular file containing "yes\n" pointed to by TTY_PATH -> refused.
        fake_tty_file = self.root / "fake_tty_file"
        fake_tty_file.write_bytes(b"yes\n")
        with mock.patch.object(gs_appoint, "TTY_PATH", str(fake_tty_file)):
            rc, _, err = self.run_cli(self.add_gen_args("1"), tty_input=None)
        self.assertEqual(rc, 1)
        self.assertIn("not a character terminal", err)
        self.assertFalse(self.appt_path.exists())

        # 2. FIFO / named pipe containing "yes\n" pointed to by TTY_PATH -> refused.
        fifo_path = self.root / "fake_tty_fifo"
        os.mkfifo(fifo_path, 0o600)
        r_fd = os.open(fifo_path, os.O_RDONLY | os.O_NONBLOCK)
        w_fd = os.open(fifo_path, os.O_WRONLY | os.O_NONBLOCK)
        try:
            os.write(w_fd, b"yes\n")
            with mock.patch.object(gs_appoint, "TTY_PATH", str(fifo_path)):
                rc, _, err = self.run_cli(self.add_gen_args("1"), tty_input=None)
        finally:
            os.close(w_fd)
            os.close(r_fd)
        self.assertEqual(rc, 1)
        self.assertIn("not a character terminal", err)
        self.assertFalse(self.appt_path.exists())

        # 3. Symlink to a real pty slave -> refused by O_NOFOLLOW.
        m_fd, s_fd = pty.openpty()
        try:
            os.write(m_fd, b"yes\n")
            tty_link = self.root / "tty_symlink"
            tty_link.symlink_to(os.ttyname(s_fd))
            with mock.patch.object(gs_appoint, "TTY_PATH", str(tty_link)):
                rc, _, err = self.run_cli(self.add_gen_args("1"), tty_input=None)
        finally:
            os.close(s_fd)
            os.close(m_fd)
        self.assertEqual(rc, 1)
        self.assertFalse(self.appt_path.exists())

        # 4. Real pty with non-"yes\n" responses (EOF, no, y, YES, spaces, Ctrl-D without newline, overlong).
        for response in (
            b"\x04",
            b"no\n",
            b"y\n",
            b"YES\n",
            b"yes \n",
            b" yes\n",
            b"yes\x04\x04",
            b"x" * 80 + b"\n",
        ):
            with self.subTest(response=response):
                rc, _, err = self.run_cli(self.add_gen_args("1"), tty_input=response)
                self.assertEqual(rc, 1)
                self.assertIn("aborted", err)
                self.assertFalse(self.appt_path.exists())

        # Closed pty master (HUP / EIO) also refuses cleanly with exit 1 and no file written.
        rc_hup, _, _ = self.run_cli(self.add_gen_args("1"), tty_input=b"")
        self.assertEqual(rc_hup, 1)
        self.assertFalse(self.appt_path.exists())

    def test_piped_stdin_ignored_in_detached_session_without_controlling_tty(self) -> None:
        # Subprocess in setsid() has no /dev/tty even when "yes\n" is piped to stdin.
        code = (
            "import importlib.machinery, importlib.util, os, sys\n"
            f"loader = importlib.machinery.SourceFileLoader('m', {str(GS_APPOINT_SCRIPT)!r})\n"
            "spec = importlib.util.spec_from_loader('m', loader)\n"
            "m = importlib.util.module_from_spec(spec); loader.exec_module(m)\n"
            f"m.BASE_DIR = {str(self.base_dir)!r}\n"
            f"m.APPOINTMENTS_PATH = {str(self.appt_path)!r}\n"
            f"m.HISTORY_DIR = {str(self.hist_dir)!r}\n"
            f"m.LOCK_PATH = {str(self.lock_path)!r}\n"
            "m.EXPECTED_UID = os.geteuid(); m.EXPECTED_GID = os.getegid()\n"
            "m.RESTORECON_PATH = ''\n"
            "sys.exit(m.main(sys.argv[1:]))\n"
        )
        proc = subprocess.run(
            ["/usr/bin/python3", "-IB", "-c", code, *self.add_gen_args("1")],
            input=b"yes\n",
            capture_output=True,
            start_new_session=True,
            timeout=10,
            check=False,
        )
        self.assertEqual(proc.returncode, 1)
        self.assertIn(b"/dev/tty", proc.stderr)
        self.assertFalse(self.appt_path.exists())

    def test_snapshot_refuses_overwrite_with_o_excl(self) -> None:
        rc, _, err = self.run_cli(
            self.add_gen_args("1", status="ended", ended="2027-01-01")
        )
        self.assertEqual(rc, 0, msg=err)
        original_bytes = self.appt_path.read_bytes()

        fixed_ts = "20270101T210000.000000Z"
        existing_snap = self.hist_dir / fixed_ts
        existing_snap.write_bytes(b"pre-existing snapshot\n")
        os.chmod(existing_snap, 0o444)

        with mock.patch.object(gs_appoint, "_utc_timestamp", return_value=fixed_ts):
            rc2, _, err2 = self.run_cli(self.add_gen_args("2", appointed="2027-01-01"))
        self.assertEqual(rc2, 1)
        self.assertIn("refusing overwrite", err2)
        self.assertEqual(existing_snap.read_bytes(), b"pre-existing snapshot\n")
        self.assertEqual(self.appt_path.read_bytes(), original_bytes)

        # Also test collision on <timestamp>.sha256: cleans up newly created <timestamp> and aborts.
        fixed_ts2 = "20270101T210001.000000Z"
        existing_sha = self.hist_dir / f"{fixed_ts2}.sha256"
        existing_sha.write_bytes(b"pre-existing sha\n")
        os.chmod(existing_sha, 0o444)

        with mock.patch.object(gs_appoint, "_utc_timestamp", return_value=fixed_ts2):
            rc3, _, err3 = self.run_cli(self.add_gen_args("2", appointed="2027-01-01"))
        self.assertEqual(rc3, 1)
        self.assertIn("refusing overwrite", err3)
        self.assertFalse((self.hist_dir / fixed_ts2).exists())
        self.assertEqual(existing_sha.read_bytes(), b"pre-existing sha\n")
        self.assertEqual(self.appt_path.read_bytes(), original_bytes)

    def test_atomic_write_leaves_old_file_and_cleans_up_on_failure(self) -> None:
        rc, _, err = self.run_cli(
            self.add_gen_args("1", status="ended", ended="2027-01-01")
        )
        self.assertEqual(rc, 0, msg=err)
        old_bytes = self.appt_path.read_bytes()
        old_ino = self.appt_path.stat().st_ino

        # 1. Pre-rename failures (os.write, temp-file os.fsync, os.replace, restorecon):
        # old file untouched, temp file removed, unapplied snapshot removed.
        with mock.patch("os.replace", side_effect=OSError(errno.EIO, "simulated rename failure")):
            rc_rep, _, err_rep = self.run_cli(self.add_gen_args("2", appointed="2027-01-01"))
        self.assertEqual(rc_rep, 1)
        self.assertIn("simulated rename failure", err_rep)
        self.assertEqual(self.appt_path.read_bytes(), old_bytes)
        self.assertEqual(self.appt_path.stat().st_ino, old_ino)
        self.assertEqual(
            [p.name for p in self.base_dir.iterdir() if p.name.startswith(".appointments.tmp.")],
            [],
        )
        self.assertEqual(list(self.hist_dir.iterdir()), [])

        orig_write_all = gs_appoint._write_all

        def fail_on_tmp_write(fd: int, data: bytes) -> None:
            if b"gstories-royal-chat-gen2" in data:
                raise OSError(errno.ENOSPC, "simulated write failure")
            orig_write_all(fd, data)

        with mock.patch.object(gs_appoint, "_write_all", side_effect=fail_on_tmp_write):
            rc_wr, _, err_wr = self.run_cli(
                self.add_gen_args("2", agent="gstories-royal-chat-gen2", appointed="2027-01-01")
            )
        self.assertEqual(rc_wr, 1)
        self.assertIn("simulated write failure", err_wr)
        self.assertEqual(self.appt_path.read_bytes(), old_bytes)
        self.assertEqual(self.appt_path.stat().st_ino, old_ino)
        self.assertEqual(
            [p.name for p in self.base_dir.iterdir() if p.name.startswith(".appointments.tmp.")],
            [],
        )
        self.assertEqual(list(self.hist_dir.iterdir()), [])

        # Pre-rename fsync failure on temp file (3rd fsync call: snap_fd, sha_fd, hist_dir_fd, then tmp_fd).
        real_fsync = os.fsync
        fsync_calls = 0

        def fail_tmp_fsync(fd: int) -> None:
            nonlocal fsync_calls
            fsync_calls += 1
            if fsync_calls == 4:
                raise OSError(errno.EIO, "simulated temp fsync failure")
            real_fsync(fd)

        with mock.patch("os.fsync", side_effect=fail_tmp_fsync):
            rc_fs, _, err_fs = self.run_cli(self.add_gen_args("2", appointed="2027-01-01"))
        self.assertEqual(rc_fs, 1)
        self.assertIn("simulated temp fsync failure", err_fs)
        self.assertEqual(self.appt_path.read_bytes(), old_bytes)
        self.assertEqual(self.appt_path.stat().st_ino, old_ino)
        self.assertEqual(
            [p.name for p in self.base_dir.iterdir() if p.name.startswith(".appointments.tmp.")],
            [],
        )
        self.assertEqual(list(self.hist_dir.iterdir()), [])

        # 2. Real subprocess execution in _apply_selinux_label with stub RESTORECON_PATH:
        # first a non-zero exit code on temp file (aborts cleanly, preserves old file & removes snapshot),
        # plus direct verification of a zero-exit restorecon stub.
        fake_enforce = self.root / "fake_selinux_enforce"
        fake_enforce.write_text("1\n", encoding="ascii")
        fail_restorecon = self.root / "stub_restorecon_fail"
        fail_restorecon.write_text(
            "#!/usr/bin/bash\n"
            'for arg in "$@"; do\n'
            '  case "$arg" in *.appointments.tmp.*) exit 1 ;; esac\n'
            "done\n"
            "exit 0\n",
            encoding="utf-8",
        )
        os.chmod(fail_restorecon, 0o755)

        with (
            mock.patch.object(gs_appoint, "SELINUX_ENFORCE_PATH", str(fake_enforce)),
            mock.patch.object(gs_appoint, "RESTORECON_PATH", str(fail_restorecon)),
        ):
            rc2, _, err2 = self.run_cli(self.add_gen_args("2", appointed="2027-01-01"))
        self.assertEqual(rc2, 1)
        self.assertIn("restorecon exited 1", err2)
        self.assertEqual(self.appt_path.read_bytes(), old_bytes)
        self.assertEqual(self.appt_path.stat().st_ino, old_ino)
        self.assertEqual(
            [p.name for p in self.base_dir.iterdir() if p.name.startswith(".appointments.tmp.")],
            [],
        )
        self.assertEqual(list(self.hist_dir.iterdir()), [])

        # 3. Post-rename base_dir fsync failure (5th fsync call): rename HAS committed the new
        # appointments file, so the pre-change history snapshot MUST be preserved even on OSError
        # or KeyboardInterrupt (R1 finding 1, R2 note 2).
        fsync_calls = 0

        def fail_post_rename_dir_fsync(fd: int) -> None:
            nonlocal fsync_calls
            fsync_calls += 1
            if fsync_calls == 5:
                raise OSError(errno.EIO, "simulated post-rename dir fsync failure")
            real_fsync(fd)

        with mock.patch("os.fsync", side_effect=fail_post_rename_dir_fsync):
            rc_post, _, err_post = self.run_cli(self.add_gen_args("2", appointed="2027-01-01"))
        self.assertEqual(rc_post, 1)
        self.assertIn("simulated post-rename dir fsync failure", err_post)
        gen2_bytes = self.appt_path.read_bytes()
        self.assertNotEqual(gen2_bytes, old_bytes)
        preserved = sorted(p.name for p in self.hist_dir.iterdir())
        self.assertEqual(len(preserved), 2)
        self.assertEqual((self.hist_dir / preserved[0]).read_bytes(), old_bytes)

        # Also verify KeyboardInterrupt during post-rename dir fsync preserves the new snapshot.
        rc_end2, _, _ = self.run_cli(["--end-gen", "2", "--ended", "2027-01-02"])
        self.assertEqual(rc_end2, 0)
        gen2_ended_bytes = self.appt_path.read_bytes()
        snap_count_before = len(list(self.hist_dir.iterdir()))
        fsync_calls = 0

        def interrupt_post_rename_dir_fsync(fd: int) -> None:
            nonlocal fsync_calls
            fsync_calls += 1
            if fsync_calls == 5:
                raise KeyboardInterrupt()
            real_fsync(fd)

        with mock.patch("os.fsync", side_effect=interrupt_post_rename_dir_fsync):
            with self.assertRaises(KeyboardInterrupt):
                self.run_cli(self.add_gen_args("3", appointed="2027-01-02"))
        self.assertNotEqual(self.appt_path.read_bytes(), gen2_ended_bytes)
        self.assertEqual(len(list(self.hist_dir.iterdir())), snap_count_before + 2)

    def test_flock_refuses_concurrent_writer(self) -> None:
        lock_fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            rc, _, err = self.run_cli(self.add_gen_args("1"))
            self.assertEqual(rc, 1)
            self.assertIn("holds", err)
            self.assertFalse(self.appt_path.exists())
        finally:
            os.close(lock_fd)


class CheckExitCodesAndPermissionsTests(GsAppointTestBase):
    def _write_valid_active_file(self) -> None:
        rc, _, err = self.run_cli(self.add_gen_args("1", appointed="2027-01-01"))
        self.assertEqual(rc, 0, msg=err)

    def test_check_exit_codes_0_3_and_invalid_formats(self) -> None:
        # Missing file -> exit 1.
        rc, _, _ = self.run_cli(["--check"], tty_input=None)
        self.assertEqual(rc, 1)

        # Header-only valid file (0 active rows) -> exit 3.
        self.appt_path.write_text(gs_appoint.HEADER_LINE + "\n", encoding="utf-8")
        os.chmod(self.appt_path, 0o644)
        rc, out, _ = self.run_cli(["--check"], tty_input=None)
        self.assertEqual(rc, 3)
        self.assertEqual(out.strip(), "no active appointment")

        # Active row -> exit 0.
        self.appt_path.unlink()
        self._write_valid_active_file()
        rc, _, _ = self.run_cli(["--check"], tty_input=None)
        self.assertEqual(rc, 0)

        # Invalid file contents -> exit 1 (never 0 or 3).
        valid_line = (
            f"1\troyalty\tgen1\t2027-01-01\t-\tactive\t"
            f"{VALID_COMMIT}\t{VALID_SHA256}\t{VALID_REVIEW}"
        )
        ended_line_2 = (
            f"2\troyalty\tgen2\t2027-01-02\t2027-01-03\tended\t"
            f"{VALID_COMMIT}\t{VALID_SHA256}\t{VALID_REVIEW}"
        )
        active_line_2 = (
            f"2\troyalty\tgen2\t2027-01-02\t-\tactive\t"
            f"{VALID_COMMIT}\t{VALID_SHA256}\t{VALID_REVIEW}"
        )
        corrupt_payloads = [
            b"",
            (gs_appoint.HEADER_LINE + "\n" + valid_line).encode("utf-8"),  # no trailing \n
            (gs_appoint.HEADER_LINE + "\r\n" + valid_line + "\r\n").encode("utf-8"),  # CRLF
            (gs_appoint.HEADER_LINE + "\n\n").encode("utf-8"),  # blank line
            b"wrong\theader\n",
            (gs_appoint.HEADER_LINE + "\n1\troyalty\tonly_three\n").encode("utf-8"),
            (gs_appoint.HEADER_LINE + "\n" + valid_line + "\x00\n").encode("utf-8"),
            b"\xff\xfe\n",
            # Duplicate active role
            (gs_appoint.HEADER_LINE + "\n" + valid_line + "\n" + active_line_2 + "\n").encode("utf-8"),
            # Non-increasing gen (2 then 1)
            (
                gs_appoint.HEADER_LINE
                + "\n"
                + ended_line_2
                + "\n"
                + valid_line
                + "\n"
            ).encode("utf-8"),
        ]
        for payload in corrupt_payloads:
            with self.subTest(payload=payload[:40]):
                self.appt_path.write_bytes(payload)
                os.chmod(self.appt_path, 0o644)
                rc, _, _ = self.run_cli(["--check"], tty_input=None)
                self.assertEqual(rc, 1)

    def test_check_mode_ownership_and_symlink_checks(self) -> None:
        self._write_valid_active_file()

        # Wrong file mode (writable by group/others or restrictive 0600) -> exit 1.
        for bad_fmode in (0o664, 0o666, 0o600, 0o755):
            with self.subTest(bad_fmode=oct(bad_fmode)):
                os.chmod(self.appt_path, bad_fmode)
                rc, _, err = self.run_cli(["--check"], tty_input=None)
                self.assertEqual(rc, 1)
                self.assertIn("mode", err)
        os.chmod(self.appt_path, 0o644)

        # Wrong folder mode on BASE_DIR -> exit 1.
        for bad_dmode in (0o775, 0o777, 0o700):
            with self.subTest(bad_dmode=oct(bad_dmode)):
                os.chmod(self.base_dir, bad_dmode)
                rc, _, err = self.run_cli(["--check"], tty_input=None)
                self.assertEqual(rc, 1)
                self.assertIn("mode", err)
        os.chmod(self.base_dir, 0o755)

        # Wrong folder mode on HISTORY_DIR -> exit 1.
        os.chmod(self.hist_dir, 0o775)
        rc, _, err = self.run_cli(["--check"], tty_input=None)
        self.assertEqual(rc, 1)
        self.assertIn("mode", err)
        os.chmod(self.hist_dir, 0o755)

        # Wrong UID or GID -> exit 1.
        with mock.patch.object(gs_appoint, "EXPECTED_UID", os.geteuid() + 1):
            rc, _, err = self.run_cli(["--check"], tty_input=None)
            self.assertEqual(rc, 1)
            self.assertIn("owner", err)
        with mock.patch.object(gs_appoint, "EXPECTED_GID", os.getegid() + 1):
            rc, _, err = self.run_cli(["--check"], tty_input=None)
            self.assertEqual(rc, 1)
            self.assertIn("owner", err)

        # Symlinked appointments file -> exit 1.
        real_copy = self.root / "outside_appointments"
        shutil.copy2(self.appt_path, real_copy)
        self.appt_path.unlink()
        self.appt_path.symlink_to(real_copy)
        rc, _, _ = self.run_cli(["--check"], tty_input=None)
        self.assertEqual(rc, 1)

        # Symlinked BASE_DIR -> exit 1.
        base_link = self.root / "gstories_link"
        base_link.symlink_to(self.base_dir)
        with (
            mock.patch.object(gs_appoint, "BASE_DIR", str(base_link)),
            mock.patch.object(gs_appoint, "APPOINTMENTS_PATH", str(base_link / "appointments")),
            mock.patch.object(gs_appoint, "LOCK_PATH", str(base_link / ".appointments.lock")),
        ):
            rc, _, _ = self.run_cli(["--check"], tty_input=None)
            self.assertEqual(rc, 1)


class NoEnvVarOverrideAndInstallerTests(unittest.TestCase):
    def test_no_env_var_or_cli_flag_changes_any_path(self) -> None:
        source = GS_APPOINT_SCRIPT.read_text(encoding="utf-8")
        self.assertTrue(source.startswith("#!/usr/bin/python3 -IB\n"))
        self.assertNotIn("os.environ", source)
        self.assertNotIn("os.getenv", source)

        with tempfile.TemporaryDirectory() as td:
            fake_dir = Path(td) / "etc_gstories"
            fake_dir.mkdir(mode=0o755)
            fake_appt = fake_dir / "appointments"
            fake_appt.write_text(
                gs_appoint.HEADER_LINE
                + f"\n1\troyalty\tgen1\t2027-01-01\t-\tactive\t"
                f"{VALID_COMMIT}\t{VALID_SHA256}\t{VALID_REVIEW}\n",
                encoding="utf-8",
            )
            os.chmod(fake_appt, 0o644)

            hostile_env = {
                "PATH": "/usr/sbin:/usr/bin",
                "BASE_DIR": str(fake_dir),
                "APPOINTMENTS_PATH": str(fake_appt),
                "HISTORY_DIR": str(fake_dir / "appointments.d"),
                "LOCK_PATH": str(fake_dir / ".appointments.lock"),
                "GS_APPOINT_DIR": str(fake_dir),
                "GS_APPOINTMENTS": str(fake_appt),
                "GSTORIES_DIR": str(fake_dir),
                "ETC_DIR": str(fake_dir),
                "DESTDIR": td,
                "ROOT": td,
                "PREFIX": td,
            }
            # Inspect constants in a fresh `python3 -IB` process under hostile_env.
            probe = (
                "import importlib.machinery, importlib.util\n"
                f"l = importlib.machinery.SourceFileLoader('g', {str(GS_APPOINT_SCRIPT)!r})\n"
                "s = importlib.util.spec_from_loader('g', l)\n"
                "m = importlib.util.module_from_spec(s); l.exec_module(m)\n"
                "assert m.BASE_DIR == '/etc/gstories', m.BASE_DIR\n"
                "assert m.APPOINTMENTS_PATH == '/etc/gstories/appointments', m.APPOINTMENTS_PATH\n"
                "assert m.HISTORY_DIR == '/etc/gstories/appointments.d', m.HISTORY_DIR\n"
                "assert m.LOCK_PATH == '/etc/gstories/.appointments.lock', m.LOCK_PATH\n"
                "assert m.TTY_PATH == '/dev/tty', m.TTY_PATH\n"
                "assert m.EXPECTED_UID == 0 and m.EXPECTED_GID == 0\n"
            )
            res = subprocess.run(
                ["/usr/bin/python3", "-IB", "-c", probe],
                env=hostile_env,
                capture_output=True,
                timeout=10,
                check=False,
            )
            self.assertEqual(res.returncode, 0, msg=res.stderr.decode("utf-8", errors="replace"))

            # Path override CLI flags are rejected with exit 2.
            for flag in ("--path", "--file", "--dir", "--base-dir", "--root", "--appointments"):
                proc = subprocess.run(
                    ["/usr/bin/python3", "-IB", str(GS_APPOINT_SCRIPT), "--check", flag, str(fake_appt)],
                    env=hostile_env,
                    capture_output=True,
                    timeout=10,
                    check=False,
                )
                self.assertEqual(proc.returncode, 2)

    def test_installer_syntax_static_checklist_and_sourced_flow(self) -> None:
        # 1. bash -n syntax check.
        syn = subprocess.run(
            ["/usr/bin/bash", "-n", str(INSTALL_SCRIPT)],
            capture_output=True,
            timeout=5,
            check=False,
        )
        self.assertEqual(syn.returncode, 0, msg=syn.stderr.decode("utf-8", errors="replace"))

        # 2. Static root-script checklist: no sudo, no grep -q, set -euo pipefail, no env-var path fallbacks.
        script_text = INSTALL_SCRIPT.read_text(encoding="utf-8")
        self.assertIn("set -euo pipefail", script_text)
        self.assertIn("umask 022", script_text)
        self.assertIsNone(re.search(r"\bsudo\b", script_text))
        self.assertIsNone(re.search(r"\bgrep\s+-[A-Za-z]*q", script_text))
        self.assertNotIn(":-/etc/gstories", script_text)
        self.assertNotIn(":-/usr/local/sbin", script_text)

        # 3. Direct non-root execution refuses with exit 1.
        if os.geteuid() != 0:
            for verb in ("apply", "check", "rollback"):
                proc = subprocess.run(
                    ["/usr/bin/bash", str(INSTALL_SCRIPT), verb],
                    capture_output=True,
                    timeout=5,
                    check=False,
                )
                self.assertEqual(proc.returncode, 1)
                self.assertIn(b"run as root", proc.stderr)

        # 4. Offline sourced test of apply -> check -> rollback guards -> clean rollback.
        with tempfile.TemporaryDirectory() as td:
            troot = Path(td)
            src_dir = troot / "run_succession"
            src_dir.mkdir(mode=0o700)
            shutil.copy2(GS_APPOINT_SCRIPT, src_dir / "gs-appoint")
            shutil.copy2(INSTALL_SCRIPT, src_dir / "gs_appoint_install.sh")

            usr_local = troot / "usr_local"
            bin_dir = usr_local / "bin"
            bin_dir.mkdir(parents=True, mode=0o755)
            sbin_link = usr_local / "sbin"
            sbin_link.symlink_to("bin")  # Mirrors Fedora 45 /usr/local/sbin -> bin

            etc_gstories = troot / "etc" / "gstories"
            stubs_dir = troot / "stubs"
            stubs_dir.mkdir(mode=0o755)

            (stubs_dir / "restorecon").write_text("#!/usr/bin/bash\nexit 0\n", encoding="utf-8")
            (stubs_dir / "matchpathcon").write_text(
                "#!/usr/bin/bash\n"
                'if [[ "$1" == "-V" ]]; then exit 0; fi\n'
                'if [[ "$1" == "-n" ]]; then\n'
                '  shift; [[ "${1:-}" == "--" ]] && shift\n'
                '  case "$1" in\n'
                '    */sbin/*|*/bin/*) echo "system_u:object_r:bin_t:s0" ;;\n'
                '    *) echo "system_u:object_r:etc_t:s0" ;;\n'
                "  esac\n"
                "  exit 0\n"
                "fi\n"
                "exit 1\n",
                encoding="utf-8",
            )
            os.chmod(stubs_dir / "restorecon", 0o755)
            os.chmod(stubs_dir / "matchpathcon", 0o755)

            # Build an offline gs-appoint copy in src_dir whose constants point to etc_gstories
            # so cmd_check's step 10 (`"$BIN_DST" --check`) exercises the real installed script.
            patched_src = GS_APPOINT_SCRIPT.read_text(encoding="utf-8")
            patched_src = (
                patched_src.replace('BASE_DIR = "/etc/gstories"', f'BASE_DIR = "{etc_gstories}"')
                .replace(
                    'APPOINTMENTS_PATH = "/etc/gstories/appointments"',
                    f'APPOINTMENTS_PATH = "{etc_gstories / "appointments"}"',
                )
                .replace(
                    'HISTORY_DIR = "/etc/gstories/appointments.d"',
                    f'HISTORY_DIR = "{etc_gstories / "appointments.d"}"',
                )
                .replace(
                    'LOCK_PATH = "/etc/gstories/.appointments.lock"',
                    f'LOCK_PATH = "{etc_gstories / ".appointments.lock"}"',
                )
                .replace("EXPECTED_UID = 0", f"EXPECTED_UID = {os.geteuid()}")
                .replace("EXPECTED_GID = 0", f"EXPECTED_GID = {os.getegid()}")
            )
            (src_dir / "gs-appoint").write_text(patched_src, encoding="utf-8")
            os.chmod(src_dir / "gs-appoint", 0o755)

            harness = f"""
set -euo pipefail
source {str(src_dir / "gs_appoint_install.sh")!r}
SRC_DIR={str(src_dir)!r}
SBIN_DIR={str(sbin_link)!r}
BIN_DST={str(sbin_link / "gs-appoint")!r}
BASE_DIR={str(etc_gstories)!r}
HISTORY_DIR={str(etc_gstories / "appointments.d")!r}
APPOINTMENTS_FILE={str(etc_gstories / "appointments")!r}
LOCK_FILE={str(etc_gstories / ".appointments.lock")!r}
EXPECTED_UID={os.geteuid()}
EXPECTED_GID={os.getegid()}
RESTORECON_BIN={str(stubs_dir / "restorecon")!r}
MATCHPATHCON_BIN={str(stubs_dir / "matchpathcon")!r}
"$@"
"""

            def run_action(action: str) -> subprocess.CompletedProcess[bytes]:
                return subprocess.run(
                    ["/usr/bin/bash", "-c", harness, "harness", action],
                    capture_output=True,
                    timeout=10,
                    check=False,
                )

            # apply succeeds, creates 0600 lockfile, and runs 10/10 check.
            r_apply = run_action("cmd_apply")
            self.assertEqual(r_apply.returncode, 0, msg=r_apply.stderr.decode())
            self.assertIn(b"RESULT: ALL PASS (10/10 checks)", r_apply.stdout)
            self.assertTrue((bin_dir / "gs-appoint").is_file())
            self.assertTrue(etc_gstories.is_dir())
            self.assertTrue((etc_gstories / "appointments.d").is_dir())
            self.assertTrue((etc_gstories / ".appointments.lock").is_file())
            self.assertEqual(stat.S_IMODE((etc_gstories / ".appointments.lock").stat().st_mode), 0o600)
            self.assertFalse((etc_gstories / "appointments").exists())

            # Guard 1: rollback refuses when appointments file exists.
            (etc_gstories / "appointments").write_text(gs_appoint.HEADER_LINE + "\n", encoding="utf-8")
            os.chmod(etc_gstories / "appointments", 0o644)
            r_check_with_appt = run_action("cmd_check")
            self.assertEqual(r_check_with_appt.returncode, 0, msg=r_check_with_appt.stderr.decode())
            self.assertIn(b"RESULT: ALL PASS (10/10 checks)", r_check_with_appt.stdout)

            r_rb_guard1 = run_action("cmd_rollback")
            self.assertEqual(r_rb_guard1.returncode, 1)
            self.assertIn(b"refusing rollback", r_rb_guard1.stderr)
            self.assertTrue((bin_dir / "gs-appoint").is_file())
            (etc_gstories / "appointments").unlink()

            # Guard 2: rollback refuses when appointments.d holds a snapshot.
            snap = etc_gstories / "appointments.d" / "20270101T000000.000000Z"
            snap.write_text("snap\n", encoding="utf-8")
            r_rb_guard2 = run_action("cmd_rollback")
            self.assertEqual(r_rb_guard2.returncode, 1)
            self.assertIn(b"not empty", r_rb_guard2.stderr)
            self.assertTrue((bin_dir / "gs-appoint").is_file())
            snap.unlink()

            # Guard 3: rollback refuses when .appointments.lock is held by an active writer.
            lfd = os.open(etc_gstories / ".appointments.lock", os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)
            try:
                fcntl.flock(lfd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                r_rb_guard3 = run_action("cmd_rollback")
                self.assertEqual(r_rb_guard3.returncode, 1)
                self.assertIn(b"holds", r_rb_guard3.stderr)
                self.assertTrue((bin_dir / "gs-appoint").is_file())
            finally:
                os.close(lfd)

            # Clean rollback removes binary, unlocked .appointments.lock, appointments.d, and gstories.
            r_rb_ok = run_action("cmd_rollback")
            self.assertEqual(r_rb_ok.returncode, 0, msg=r_rb_ok.stderr.decode())
            self.assertIn(b"RESULT: ALL PASS (4/4 rollback steps)", r_rb_ok.stdout)
            self.assertFalse((bin_dir / "gs-appoint").exists())
            self.assertFalse(etc_gstories.exists())

            # Re-apply, delete .appointments.lock manually, and verify rollback's missing-lock branch also succeeds.
            r_reapply = run_action("cmd_apply")
            self.assertEqual(r_reapply.returncode, 0, msg=r_reapply.stderr.decode())
            (etc_gstories / ".appointments.lock").unlink()
            r_rb_nolock = run_action("cmd_rollback")
            self.assertEqual(r_rb_nolock.returncode, 0, msg=r_rb_nolock.stderr.decode())
            self.assertIn(b"RESULT: ALL PASS (4/4 rollback steps)", r_rb_nolock.stdout)
            self.assertFalse((bin_dir / "gs-appoint").exists())
            self.assertFalse(etc_gstories.exists())


if __name__ == "__main__":
    unittest.main()
