#!/usr/bin/env python3
"""Offline unit and integration tests for Steward S1 (gs-update and s1_gs_update_deploy.sh).

Covers SPEC.md v0.10 (ST-R9, ST-R10, ST-C7 a-i, ST-C8), PLAN.md v0.9 (S1), and
Contract v1.0 (Interface 2), including direct wire-compatibility verification
against Watcher W1's gsmon-status.collect_update().
"""

from __future__ import annotations

import datetime
import fcntl
import importlib.machinery
import importlib.util
import io
import json
import os
import pty
import signal
import stat
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
GS_UPDATE_PATH = REPO_ROOT / "amdserver" / "e8" / "h1" / "gs-update"
S1_DEPLOY_PATH = REPO_ROOT / "amdserver" / "e8" / "s1_gs_update_deploy.sh"
GSMON_STATUS_PATH = REPO_ROOT / "nobility" / "watcher" / "w1" / "gsmon-status"


def _load_script_module(name: str, path: Path) -> Any:
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


gs_update = _load_script_module("gs_update_s1", GS_UPDATE_PATH)
gsmon_status = _load_script_module("gsmon_status_w1", GSMON_STATUS_PATH)


class FakePopen:
    """Minimal Popen double for testing systemd-run, dnf, and logger."""

    def __init__(
        self,
        cmd: list[str],
        *,
        returncode: int = 0,
        stdout_text: str = "",
        wait_hook: Any = None,
    ) -> None:
        self.cmd = list(cmd)
        self._target_rc = returncode
        self.returncode: int | None = None
        self.stdout = io.StringIO(stdout_text)
        self._wait_hook = wait_hook
        self._wait_calls = 0
        self.terminated = False
        self.killed = False

    def poll(self) -> int | None:
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        self._wait_calls += 1
        if self._wait_hook is not None:
            res = self._wait_hook(self, self._wait_calls, timeout)
            if res == "timeout":
                raise subprocess.TimeoutExpired(self.cmd, timeout or 0.0)
        if self.returncode is None:
            self.returncode = self._target_rc
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = -15

    def kill(self) -> None:
        self.killed = True
        self.returncode = -9


class FakeHarness:
    """Configurable test harness for run_gs_update()."""

    def __init__(self, tmpdir: Path) -> None:
        self.root = tmpdir
        self.lock_path = tmpdir / "run" / "gs-update.lock"
        self.running_path = tmpdir / "run" / "gs-update.running"
        self.update_dir = tmpdir / "var" / "lib" / "gs-update"
        self.wants_dir = tmpdir / "etc" / "systemd" / "system" / "multi-user.target.wants"
        self.cgroup_root = tmpdir / "sys" / "fs" / "cgroup"
        self.proc_root = tmpdir / "proc"
        self.lock_path.parent.mkdir(parents=True, exist_ok=True)
        self.update_dir.mkdir(parents=True, exist_ok=True)
        self.wants_dir.mkdir(parents=True, exist_ok=True)
        self.cgroup_root.mkdir(parents=True, exist_ok=True)
        self.proc_root.mkdir(parents=True, exist_ok=True)

        self.euid = 0
        self.egress_svc_rc = 0
        self.egress_table_rc = 0
        self.update_cg_stdout = "table inet egress {\n  set update_cg {\n    type cgroupsv2\n  }\n}\n"
        self.dl_rc = 0
        self.dl_wait_hook: Any = None
        self.install_rc = 0
        self.install_wait_hook: Any = None
        self.before_rpms = "bash.x86_64\tbash-5.2-1.fc45.x86_64\n"
        self.after_rpms = self.before_rpms
        self.after_rpm_rc = 0
        self._rpm_calls = 0
        self.needs_reboot_rc = 0
        self.needs_reboot_exc: Exception | None = None
        self.needs_svc_rc = 0
        self.needs_svc_stdout = ""
        self.llm_chat_list_units = ""
        self.llm_chat_list_units_rc = 0
        self.llm_chat_list_units_exc: Exception | None = None
        self.control_groups: dict[str, str] = {}
        self.gsmon_present: set[str] = set()
        self.gsmon_restart_rc: dict[str, int] = {}

        self.stdout_buf = io.StringIO()
        self.events: list[str] = []
        self.journal_lines: list[str] = []
        self.commands: list[list[str]] = []
        self.dl_killed = False
        self._clock = datetime.datetime(2026, 12, 30, 14, 0, 0, tzinfo=datetime.timezone.utc)
        self._mono = 100.0
        self._pipe_r, self._pipe_w = os.pipe()

    def close_pipes(self) -> None:
        for fd in (self._pipe_r, self._pipe_w):
            try:
                os.close(fd)
            except OSError:
                pass

    def now_utc(self) -> datetime.datetime:
        cur = self._clock
        self._clock += datetime.timedelta(seconds=1)
        return cur

    def monotonic(self) -> float:
        return self._mono

    def run_cmd(self, cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        self.commands.append(list(cmd))
        bin_name = Path(cmd[0]).name

        if bin_name == "logger":
            if "--" in cmd:
                self.journal_lines.append(cmd[cmd.index("--") + 1])
            return subprocess.CompletedProcess(cmd, 0, "", "")

        if bin_name == "systemctl":
            if cmd[1:3] == ["is-active", "--quiet"] and cmd[3] == "egress-rules.service":
                self.events.append("check_egress")
                return subprocess.CompletedProcess(cmd, self.egress_svc_rc, "", "")
            if cmd[1:3] == ["kill", "-s"] and cmd[4] == gs_update.DL_UNIT:
                self.dl_killed = True
                self.events.append("kill_dl")
                return subprocess.CompletedProcess(cmd, 0, "", "")
            if cmd[1] == "list-units":
                if self.llm_chat_list_units_exc is not None:
                    raise self.llm_chat_list_units_exc
                return subprocess.CompletedProcess(
                    cmd, self.llm_chat_list_units_rc, self.llm_chat_list_units, ""
                )
            if cmd[1] == "show" and "-p" in cmd and "ControlGroup" in cmd:
                unit = cmd[-1]
                return subprocess.CompletedProcess(cmd, 0, self.control_groups.get(unit, "") + "\n", "")
            if cmd[1] == "cat":
                unit = cmd[2]
                rc = 0 if unit in self.gsmon_present else 1
                return subprocess.CompletedProcess(cmd, rc, "", "")

        if bin_name == "timeout" and len(cmd) >= 5 and Path(cmd[2]).name == "systemctl" and cmd[3] == "restart":
            unit = cmd[4]
            self.events.append(f"refresh:{unit}:running_exists={os.path.lexists(self.running_path)}")
            return subprocess.CompletedProcess(cmd, self.gsmon_restart_rc.get(unit, 0), "", "")

        if bin_name == "nft":
            if cmd[1:4] == ["list", "table", "inet"]:
                return subprocess.CompletedProcess(cmd, self.egress_table_rc, "", "")
            if cmd[1:4] == ["list", "set", "inet"]:
                return subprocess.CompletedProcess(cmd, 0, self.update_cg_stdout, "")

        if bin_name == "rpm":
            self._rpm_calls += 1
            if self._rpm_calls == 1:
                return subprocess.CompletedProcess(cmd, 0, self.before_rpms, "")
            return subprocess.CompletedProcess(cmd, self.after_rpm_rc, self.after_rpms, "")

        if bin_name == "dnf":
            if "needs-restarting" in cmd:
                self.events.append(
                    f"needs_restarting:unreviewed_exists={os.path.lexists(self.update_dir / 'unreviewed')}"
                )
                if "-s" in cmd:
                    return subprocess.CompletedProcess(cmd, self.needs_svc_rc, self.needs_svc_stdout, "")
                if self.needs_reboot_exc is not None:
                    raise self.needs_reboot_exc
                return subprocess.CompletedProcess(cmd, self.needs_reboot_rc, "", "")
            if "history" in cmd:
                return subprocess.CompletedProcess(cmd, 0, "  42 | upgrade -y | 2026-12-30\n", "")

        return subprocess.CompletedProcess(cmd, 0, "", "")

    def popen_cmd(self, cmd: list[str], **_kwargs: Any) -> FakePopen:
        self.commands.append(list(cmd))
        bin_name = Path(cmd[0]).name
        if bin_name == "systemd-run":
            self.events.append("download")
            return FakePopen(cmd, returncode=self.dl_rc, wait_hook=self.dl_wait_hook)
        if bin_name == "dnf":
            self.events.append(
                f"install:installing_exists={os.path.lexists(self.update_dir / 'installing')}"
            )
            return FakePopen(
                cmd,
                returncode=self.install_rc,
                stdout_text="dnf output\n",
                wait_hook=self.install_wait_hook,
            )
        return FakePopen(cmd, returncode=0)

    def make_config(self, *, stdout_fd: int | None = None) -> Any:
        return gs_update.Config(
            lock_path=self.lock_path,
            running_path=self.running_path,
            update_dir=self.update_dir,
            wants_dir=self.wants_dir,
            cgroup_root=self.cgroup_root,
            proc_root=self.proc_root,
            stdout_fd=self._pipe_w if stdout_fd is None else stdout_fd,
            poll_interval_sec=0.05,
            cg_wait_attempts=3,
            cg_wait_sleep_sec=0.0,
            get_euid=lambda: self.euid,
            now_utc=self.now_utc,
            monotonic=self.monotonic,
            sleep=lambda _s: None,
            run_cmd=self.run_cmd,
            popen_cmd=self.popen_cmd,
            stdout_stream=self.stdout_buf,
        )


class TestGsUpdateS1(unittest.TestCase):
    def setUp(self) -> None:
        self._td = tempfile.TemporaryDirectory()
        self.h = FakeHarness(Path(self._td.name))

    def tearDown(self) -> None:
        self.h.close_pipes()
        self._td.cleanup()

    def test_not_root_refused(self) -> None:
        self.h.euid = 1000
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 1)
        self.assertEqual(self.h.stdout_buf.getvalue(), "")

    def test_invalid_args_refused_64(self) -> None:
        rc = gs_update.run_gs_update(["gs-update", "badarg"], self.h.make_config())
        self.assertEqual(rc, 64)
        self.assertEqual(self.h.stdout_buf.getvalue(), "REFUSED_ARGS\n")
        self.assertFalse(os.path.lexists(self.h.update_dir / "last-run.json"))

    def test_lock_hardened_in_place_and_stale_running_cleared(self) -> None:
        # Pre-create a loose 0644 lock and a stale running marker
        self.h.lock_path.write_text("", encoding="utf-8")
        os.chmod(self.h.lock_path, 0o644)
        orig_ino = os.stat(self.h.lock_path).st_ino
        self.h.running_path.write_text('{"stale":true}\n', encoding="utf-8")

        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 0)
        self.assertEqual(self.h.stdout_buf.getvalue(), "OK_NONE\n")
        st = os.stat(self.h.lock_path)
        self.assertEqual(st.st_ino, orig_ino)
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o600)
        self.assertFalse(os.path.lexists(self.h.running_path))

    def test_lock_contention_refused_75_untouched(self) -> None:
        self.h.lock_path.write_text("", encoding="utf-8")
        self.h.running_path.write_text('{"version":1}\n', encoding="utf-8")
        last_run = self.h.update_dir / "last-run.json"
        last_run.write_text('{"sentinel":1}\n', encoding="utf-8")

        fd = os.open(self.h.lock_path, os.O_RDWR)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        finally:
            os.close(fd)

        self.assertEqual(rc, 75)
        self.assertEqual(self.h.stdout_buf.getvalue(), "REFUSED_LOCKED\n")
        self.assertTrue(os.path.lexists(self.h.running_path))
        self.assertEqual(last_run.read_text(encoding="utf-8"), '{"sentinel":1}\n')

    def test_unreviewed_and_installing_files_and_symlinks_refused_76(self) -> None:
        for name, is_symlink in [
            ("unreviewed", False),
            ("unreviewed", True),
            ("installing", False),
            ("installing", True),
        ]:
            with self.subTest(name=name, is_symlink=is_symlink):
                # Fresh temp dir per subtest
                with tempfile.TemporaryDirectory() as td:
                    h = FakeHarness(Path(td))
                    try:
                        h.egress_svc_rc = 1  # Must refuse BEFORE egress check
                        mark = h.update_dir / name
                        if is_symlink:
                            os.symlink("/nonexistent/target", mark)
                        else:
                            mark.write_text('{"keep":true}\n', encoding="utf-8")
                        last_run = h.update_dir / "last-run.json"
                        last_run.write_text('{"prior":true}\n', encoding="utf-8")
                        h.running_path.write_text('{"stale":true}\n', encoding="utf-8")

                        rc = gs_update.run_gs_update(["gs-update"], h.make_config())
                        self.assertEqual(rc, 76)
                        self.assertEqual(h.stdout_buf.getvalue(), "REFUSED_UNREVIEWED\n")
                        self.assertTrue(os.path.lexists(mark))
                        self.assertEqual(last_run.read_text(encoding="utf-8"), '{"prior":true}\n')
                        self.assertNotIn("check_egress", h.events)
                        self.assertNotIn("download", h.events)
                        # Stale running marker was cleared under lock (M8)
                        self.assertFalse(os.path.lexists(h.running_path))
                    finally:
                        h.close_pipes()

    def test_egress_inactive_refused_77(self) -> None:
        self.h.egress_svc_rc = 3
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 77)
        self.assertEqual(self.h.stdout_buf.getvalue(), "REFUSED_EGRESS_INACTIVE\n")
        lr = json.loads((self.h.update_dir / "last-run.json").read_text(encoding="utf-8"))
        self.assertEqual(lr["result"], "refused_egress_inactive")
        self.assertIsNone(lr["installed_at"])
        self.assertEqual(lr["packages_count"], 0)
        self.assertFalse(lr["reboot_or_restart_waiting"])

    def test_download_only_mode_ok_writes_no_marks(self) -> None:
        rc = gs_update.run_gs_update(["gs-update", "download"], self.h.make_config())
        self.assertEqual(rc, 0)
        self.assertEqual(self.h.stdout_buf.getvalue(), "DOWNLOAD_ONLY_OK\n")
        self.assertLessEqual(len(self.h.stdout_buf.getvalue().encode("utf-8")), 64)
        self.assertFalse(os.path.lexists(self.h.update_dir / "last-run.json"))
        self.assertFalse(os.path.lexists(self.h.update_dir / "unreviewed"))
        self.assertFalse(os.path.lexists(self.h.update_dir / "installing"))
        self.assertFalse(os.path.lexists(self.h.running_path))

    def test_ssh_drop_mid_download_pipe_no_tty(self) -> None:
        def hook(_proc: FakePopen, calls: int, _timeout: float | None) -> str:
            if calls == 1:
                os.close(self.h._pipe_r)
                self.h._pipe_r = -1
                return "timeout"
            return "done"

        self.h.dl_wait_hook = hook
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 78)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_DOWNLOAD\n")
        self.assertTrue(self.h.dl_killed)
        self.assertFalse(any(e.startswith("install:") for e in self.h.events))
        lr = json.loads((self.h.update_dir / "last-run.json").read_text(encoding="utf-8"))
        self.assertEqual(lr["result"], "failed_download")
        self.assertFalse(os.path.lexists(self.h.update_dir / "installing"))
        self.assertFalse(os.path.lexists(self.h.update_dir / "unreviewed"))

    def test_ssh_drop_mid_download_with_pty(self) -> None:
        master_fd, slave_fd = pty.openpty()
        try:
            def hook(_proc: FakePopen, calls: int, _timeout: float | None) -> str:
                nonlocal master_fd
                if calls == 1:
                    os.close(master_fd)
                    master_fd = -1
                    return "timeout"
                return "done"

            self.h.dl_wait_hook = hook
            rc = gs_update.run_gs_update(
                ["gs-update"], self.h.make_config(stdout_fd=slave_fd)
            )
            self.assertEqual(rc, 78)
            self.assertTrue(self.h.dl_killed)
            self.assertFalse(any(e.startswith("install:") for e in self.h.events))
        finally:
            if master_fd >= 0:
                os.close(master_fd)
            os.close(slave_fd)

    def test_download_failed_and_cg_not_empty(self) -> None:
        self.h.dl_rc = 1
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 78)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_DOWNLOAD\n")
        self.assertEqual(
            json.loads((self.h.update_dir / "last-run.json").read_text())["result"],
            "failed_download",
        )

        # Now test update_cg not empty
        self.h.dl_rc = 0
        self.h.stdout_buf = io.StringIO()
        self.h.update_cg_stdout = "elements = { \"system.slice/gs-update-dl.service\" }\n"
        rc2 = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc2, 79)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_CG_NOT_EMPTY\n")
        self.assertEqual(
            json.loads((self.h.update_dir / "last-run.json").read_text())["result"],
            "failed_cg_not_empty",
        )

    def test_ok_installed_ordering_wire_compat_and_gsmon_independence(self) -> None:
        self.h.before_rpms = (
            "bash.x86_64\tbash-5.2-1.fc45.x86_64\n"
            "oldpkg.noarch\toldpkg-1.0-1.fc45.noarch\n"
            "stay.x86_64\tstay-1.0-1.fc45.x86_64\n"
        )
        self.h.after_rpms = (
            "bash.x86_64\tbash-5.2-2.fc45.x86_64\n"
            "newpkg.x86_64\tnewpkg-3.1-1.fc45.x86_64\n"
            "stay.x86_64\tstay-1.0-1.fc45.x86_64\n"
        )
        self.h.needs_reboot_rc = 1
        self.h.needs_svc_rc = 1
        self.h.needs_svc_stdout = "sshd.service\n"
        self.h.gsmon_present = {"gsmon-hash.service", "gsmon-status.service"}
        self.h.gsmon_restart_rc = {"gsmon-hash.service": 1, "gsmon-status.service": 0}

        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 0)
        self.assertEqual(self.h.stdout_buf.getvalue(), "OK_INSTALLED\n")

        # Verify ordering: installing existed during install, unreviewed existed before needs-restarting,
        # running was removed before gsmon refresh, and gsmon-status still ran despite gsmon-hash failure
        self.assertIn("install:installing_exists=True", self.h.events)
        self.assertIn("needs_restarting:unreviewed_exists=True", self.h.events)
        self.assertIn("refresh:gsmon-hash.service:running_exists=False", self.h.events)
        self.assertIn("refresh:gsmon-status.service:running_exists=False", self.h.events)
        self.assertFalse(os.path.lexists(self.h.update_dir / "installing"))
        self.assertFalse(os.path.lexists(self.h.running_path))

        unrev = json.loads((self.h.update_dir / "unreviewed").read_text(encoding="utf-8"))
        self.assertEqual(unrev["version"], 1)
        self.assertEqual(unrev["packages_count"], 3)
        self.assertFalse(unrev["packages_truncated"])
        self.assertEqual(
            unrev["packages"],
            [
                "bash-5.2-2.fc45.x86_64",
                "newpkg-3.1-1.fc45.x86_64",
                "oldpkg-1.0-1.fc45.noarch",
            ],
        )

        # Verify wire compatibility directly with Watcher W1's collect_update()
        gsmon_base = self.h.root / "var" / "lib" / "gsmon"
        (gsmon_base / "detail").mkdir(parents=True, exist_ok=True)
        w1_out = gsmon_status.collect_update(
            update_dir=self.h.update_dir,
            running_path=self.h.running_path,
            base_dir=gsmon_base,
            gsmon_gid=None,
        )
        self.assertTrue(w1_out["unreviewed"])
        self.assertEqual(w1_out["last_result"], "ok_installed")
        self.assertEqual(w1_out["packages_count"], 3)
        self.assertTrue(w1_out["needs_reboot"])
        self.assertEqual(w1_out["services_waiting_count"], 1)
        self.assertTrue(w1_out["reboot_or_restart_waiting"])
        self.assertEqual(
            (gsmon_base / "detail" / "update_packages.txt").read_text(encoding="ascii").splitlines(),
            unrev["packages"],
        )

    def test_ok_installed_neither_gsmon_unit_present(self) -> None:
        self.h.before_rpms = "bash.x86_64\tbash-5.2-1.fc45.x86_64\n"
        self.h.after_rpms = "bash.x86_64\tbash-5.2-2.fc45.x86_64\n"
        self.h.gsmon_present = set()
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 0)
        self.assertEqual(self.h.stdout_buf.getvalue(), "OK_INSTALLED\n")
        self.assertFalse(any(e.startswith("refresh:") for e in self.h.events))
        self.assertFalse(os.path.lexists(self.h.update_dir / "installing"))
        self.assertFalse(os.path.lexists(self.h.running_path))

    def test_failed_install_writes_unreviewed_defensively_exit_80(self) -> None:
        self.h.install_rc = 1
        self.h.gsmon_present = {"gsmon-status.service"}
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 80)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_INSTALL\n")
        self.assertTrue(os.path.lexists(self.h.update_dir / "unreviewed"))
        self.assertFalse(os.path.lexists(self.h.update_dir / "installing"))
        self.assertIn("refresh:gsmon-status.service:running_exists=False", self.h.events)
        lr = json.loads((self.h.update_dir / "last-run.json").read_text(encoding="utf-8"))
        self.assertEqual(lr["result"], "failed_install")

    def test_unreviewed_payload_truncation_500_and_65536_bytes(self) -> None:
        many = [f"pkg-{i:04d}-1.0-1.fc45.x86_64" for i in range(550)]
        p1, dropped1 = gs_update.build_unreviewed_payload(
            run_id="2026-12-30T14:00:00Z",
            installed_at="2026-12-30T14:05:00Z",
            packages_count=550,
            changed_nevras=many,
        )
        self.assertEqual(dropped1, 0)
        self.assertTrue(p1["packages_truncated"])
        self.assertEqual(len(p1["packages"]), 500)

        # 500 x 128-byte NEVRAs + JSON exceeds 65536 bytes; must trim under cap
        long_pkgs = [f"p{i:03d}-" + ("a" * 123) for i in range(500)]
        p2, dropped2 = gs_update.build_unreviewed_payload(
            run_id="2026-12-30T14:00:00Z",
            installed_at="2026-12-30T14:05:00Z",
            packages_count=500,
            changed_nevras=long_pkgs,
        )
        self.assertEqual(dropped2, 0)
        encoded = (json.dumps(p2, separators=(",", ":")) + "\n").encode("utf-8")
        self.assertLessEqual(len(encoded), 65536)
        self.assertTrue(p2["packages_truncated"])
        self.assertLess(len(p2["packages"]), 500)

        # Invalid NEVRAs (e.g. gpg-pubkey with parens) are counted in dropped_invalid
        p3, dropped3 = gs_update.build_unreviewed_payload(
            run_id="2026-12-30T14:00:00Z",
            installed_at="2026-12-30T14:05:00Z",
            packages_count=2,
            changed_nevras=["bash-5.2-2.fc45.x86_64", "gpg-pubkey-1234.(none)"],
        )
        self.assertEqual(dropped3, 1)
        self.assertEqual(p3["packages"], ["bash-5.2-2.fc45.x86_64"])

    def test_deleted_usr_scan_and_llm_chat_selection(self) -> None:
        # Two active/activating llm-chat instances: active ranks first
        self.h.llm_chat_list_units = (
            "llm-chat@alpha.service loaded activating start-pre Alpha\n"
            "llm-chat@zeta.service loaded active running Zeta\n"
        )
        self.h.control_groups = {
            "stfront.service": "/system.slice/stfront.service",
            "sillytavern.service": "/system.slice/sillytavern.service",
            "forebuilding.service": "/system.slice/forebuilding.service",
            "llm-chat@zeta.service": "/system.slice/llm-chat@zeta.service",
        }
        # stfront has a deleted /usr/ mapping (counted)
        cg1 = self.h.cgroup_root / "system.slice" / "stfront.service"
        cg1.mkdir(parents=True)
        (cg1 / "cgroup.procs").write_text("1001\n", encoding="ascii")
        p1 = self.h.proc_root / "1001"
        p1.mkdir()
        (p1 / "maps").write_text(
            "7f00-7f01 r-xp 0000 00:01 123 /usr/lib64/libssl.so.3 (deleted)\n",
            encoding="ascii",
        )

        # sillytavern has only a deleted /tmp/ mapping (ignored!)
        cg2 = self.h.cgroup_root / "system.slice" / "sillytavern.service"
        cg2.mkdir(parents=True)
        (cg2 / "cgroup.procs").write_text("1002\n", encoding="ascii")
        p2 = self.h.proc_root / "1002"
        p2.mkdir()
        (p2 / "maps").write_text(
            "7f00-7f01 r-xp 0000 00:01 124 /tmp/scratch.bin (deleted)\n",
            encoding="ascii",
        )

        # llm-chat@zeta has a deleted /usr/ mapping (counted!)
        cg3 = self.h.cgroup_root / "system.slice" / "llm-chat@zeta.service"
        cg3.mkdir(parents=True)
        (cg3 / "cgroup.procs").write_text("1003\n", encoding="ascii")
        p3 = self.h.proc_root / "1003"
        p3.mkdir()
        (p3 / "maps").write_text(
            "7f00-7f01 r-xp 0000 00:01 125 /usr/bin/llama-server (deleted)\n",
            encoding="ascii",
        )

        # forebuilding.service (Contract v1.1 §2.3) has a deleted /usr/ mapping (counted!)
        cg4 = self.h.cgroup_root / "system.slice" / "forebuilding.service"
        cg4.mkdir(parents=True)
        (cg4 / "cgroup.procs").write_text("1004\n", encoding="ascii")
        p4 = self.h.proc_root / "1004"
        p4.mkdir()
        (p4 / "maps").write_text(
            "7f00-7f01 r-xp 0000 00:01 126 /usr/bin/python3.15 (deleted)\n",
            encoding="ascii",
        )

        # Also test non-zero -s rc with empty output -> counts as 1
        self.h.needs_svc_rc = 1
        self.h.needs_svc_stdout = ""

        needs_reboot, svc_waiting = gs_update.check_needs_restarting(self.h.make_config())
        self.assertFalse(needs_reboot)
        self.assertEqual(
            svc_waiting, 4
        )  # 1 (empty -s rc!=0) + 3 (stfront + forebuilding + llm-chat@zeta)

    def test_llm_chat_wants_fallback_matches_w1_2(self) -> None:
        self.h.llm_chat_list_units = ""

        # 0 symlinks -> None
        self.assertIsNone(gs_update.select_llm_chat_unit(self.h.make_config()))

        # Non-symlink file and template symlink ignored -> None
        (self.h.wants_dir / "llm-chat@regular.service").write_text("", encoding="utf-8")
        os.symlink("/etc/systemd/system/llm-chat@.service", self.h.wants_dir / "llm-chat@.service")
        self.assertIsNone(gs_update.select_llm_chat_unit(self.h.make_config()))

        # Single concrete symlink (matching live AMDServer: llm-chat@hauhau.service) -> selected
        os.symlink(
            "/etc/systemd/system/llm-chat@.service",
            self.h.wants_dir / "llm-chat@hauhau.service",
        )
        self.assertEqual(
            gs_update.select_llm_chat_unit(self.h.make_config()),
            "llm-chat@hauhau.service",
        )

        # Running instance wins over a different enabled symlink in .wants/
        self.h.llm_chat_list_units = "llm-chat@alt.service loaded active running Alt\n"
        self.assertEqual(
            gs_update.select_llm_chat_unit(self.h.make_config()),
            "llm-chat@alt.service",
        )

        # Loaded but inactive instance falls back to the single .wants/ symlink
        self.h.llm_chat_list_units = "llm-chat@alt.service loaded inactive dead Alt\n"
        self.assertEqual(
            gs_update.select_llm_chat_unit(self.h.make_config()),
            "llm-chat@hauhau.service",
        )
        self.h.llm_chat_list_units = ""

        # systemctl list-units failure (rc=1 or exception) -> returns None immediately
        self.h.llm_chat_list_units_rc = 1
        self.assertIsNone(gs_update.select_llm_chat_unit(self.h.make_config()))
        self.h.llm_chat_list_units_rc = 0

        self.h.llm_chat_list_units_exc = subprocess.TimeoutExpired(["systemctl"], 15)
        self.assertIsNone(gs_update.select_llm_chat_unit(self.h.make_config()))
        self.h.llm_chat_list_units_exc = None

        # 2 concrete symlinks -> returns None (refuse, never guess)
        os.symlink(
            "/etc/systemd/system/llm-chat@.service",
            self.h.wants_dir / "llm-chat@other.service",
        )
        self.assertIsNone(gs_update.select_llm_chat_unit(self.h.make_config()))

        # Verify systemctl list-unit-files is never invoked
        self.assertFalse(
            any(
                Path(c[0]).name == "systemctl" and len(c) > 1 and c[1] == "list-unit-files"
                for c in self.h.commands
            )
        )

        # Missing wants_dir -> returns None cleanly
        missing_cfg = gs_update.Config(
            lock_path=self.h.lock_path,
            running_path=self.h.running_path,
            update_dir=self.h.update_dir,
            wants_dir=self.h.root / "nonexistent-wants",
            run_cmd=self.h.run_cmd,
        )
        self.assertIsNone(gs_update.select_llm_chat_unit(missing_cfg))

    def test_offline_dnf_and_download_security_flags_enforced(self) -> None:
        gs_update.run_gs_update(["gs-update"], self.h.make_config())
        dl_cmds = [c for c in self.h.commands if Path(c[0]).name == "systemd-run"]
        self.assertEqual(len(dl_cmds), 1)
        dl = dl_cmds[0]
        for flag in (
            "--wait",
            "--collect",
            "--quiet",
            "gs-update-dl.service",
            "RuntimeMaxSec=3000",
            "TimeoutStopSec=10s",
            "KillMode=control-group",
            "StandardOutput=journal",
            "StandardError=journal",
            "NFTSet=cgroup:inet:egress:update_cg",
            "--downloadonly",
            "--repo=fedora",
            "--repo=updates",
            "--setopt=pkg_gpgcheck=1",
            "--setopt=install_weak_deps=False",
        ):
            self.assertIn(flag, dl)

        dnf_cmds = [c for c in self.h.commands if Path(c[0]).name == "dnf"]
        inst_cmds = [c for c in dnf_cmds if "upgrade" in c]
        self.assertEqual(len(inst_cmds), 1)
        for flag in (
            "upgrade",
            "-y",
            "--cacheonly",
            "--repo=fedora",
            "--repo=updates",
            "--setopt=pkg_gpgcheck=1",
            "--setopt=install_weak_deps=False",
        ):
            self.assertIn(flag, inst_cmds[0])

        nr_cmds = [c for c in dnf_cmds if "needs-restarting" in c]
        self.assertEqual(len(nr_cmds), 2)
        for c in nr_cmds:
            self.assertIn("-C", c)
            self.assertIn("--repo=fedora", c)
            self.assertIn("--repo=updates", c)

    def test_lock_fifo_refused_without_hanging(self) -> None:
        os.mkfifo(self.h.lock_path)
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 75)
        self.assertEqual(self.h.stdout_buf.getvalue(), "REFUSED_LOCKED\n")

    def test_install_timeout_sends_sigterm_and_preserves_installing_mark(self) -> None:
        terminated_seen = False

        def hook(proc: FakePopen, calls: int, _timeout: float | None) -> str:
            nonlocal terminated_seen
            if calls == 1:
                return "timeout"
            terminated_seen = proc.terminated
            return "done"

        self.h.install_wait_hook = hook
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 80)
        self.assertTrue(terminated_seen)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_INSTALL\n")
        self.assertTrue(os.path.lexists(self.h.update_dir / "unreviewed"))
        # installing mark MUST remain on disk so Interface 3 warns of interrupted transaction
        self.assertTrue(os.path.lexists(self.h.update_dir / "installing"))
        self.assertFalse(os.path.lexists(self.h.running_path))

    def test_needs_restarting_timeout_fails_conservative_without_aborting(self) -> None:
        self.h.before_rpms = "bash.x86_64\tbash-5.2-1.fc45.x86_64\n"
        self.h.after_rpms = "bash.x86_64\tbash-5.2-2.fc45.x86_64\n"
        self.h.needs_reboot_exc = subprocess.TimeoutExpired(["dnf"], 60)
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 0)
        self.assertEqual(self.h.stdout_buf.getvalue(), "OK_INSTALLED\n")
        lr = json.loads((self.h.update_dir / "last-run.json").read_text(encoding="utf-8"))
        self.assertEqual(lr["result"], "ok_installed")
        self.assertTrue(lr["needs_reboot"])
        self.assertTrue(lr["reboot_or_restart_waiting"])

    def test_install_killed_by_signal_preserves_installing_mark(self) -> None:
        self.h.install_rc = -9  # e.g. OOM killer
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 80)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_INSTALL\n")
        self.assertTrue(os.path.lexists(self.h.update_dir / "unreviewed"))
        self.assertTrue(os.path.lexists(self.h.update_dir / "installing"))

    def test_failed_second_rpm_snapshot_preserves_installing_and_writes_unreviewed(self) -> None:
        self.h.after_rpm_rc = 1
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 80)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_INSTALL\n")
        self.assertTrue(os.path.lexists(self.h.update_dir / "unreviewed"))
        self.assertTrue(os.path.lexists(self.h.update_dir / "installing"))
        lr = json.loads((self.h.update_dir / "last-run.json").read_text(encoding="utf-8"))
        self.assertEqual(lr["result"], "failed_install")

    def test_mark_placed_during_download_refused_before_install(self) -> None:
        def hook(_proc: FakePopen, _calls: int, _timeout: float | None) -> str:
            (self.h.update_dir / "unreviewed").write_text('{"owner":true}\n', encoding="utf-8")
            return "done"

        self.h.dl_wait_hook = hook
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 76)
        self.assertEqual(self.h.stdout_buf.getvalue(), "REFUSED_UNREVIEWED\n")
        self.assertEqual(
            (self.h.update_dir / "unreviewed").read_text(encoding="utf-8"),
            '{"owner":true}\n',
        )
        self.assertFalse(os.path.lexists(self.h.update_dir / "installing"))
        self.assertFalse(os.path.lexists(self.h.update_dir / "last-run.json"))

    def test_umask_restored_before_install(self) -> None:
        seen_umask: list[int] = []

        def hook(_proc: FakePopen, _calls: int, _timeout: float | None) -> str:
            cur = os.umask(0o022)
            os.umask(cur)
            seen_umask.append(cur)
            return "done"

        old = os.umask(0o022)
        try:
            self.h.install_wait_hook = hook
            rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
            self.assertEqual(rc, 0)
            self.assertEqual(seen_umask, [0o022])
        finally:
            os.umask(old)

    def test_signal_before_download_does_not_kill_dl_unit(self) -> None:
        # Simulate SIGTERM arriving before download starts (e.g. while checking egress)
        orig_run = self.h.run_cmd

        def run_with_sig(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            if Path(cmd[0]).name == "systemctl" and cmd[1:3] == ["is-active", "--quiet"]:
                os.kill(os.getpid(), signal.SIGTERM)
                return subprocess.CompletedProcess(cmd, 3, "", "")
            return orig_run(cmd, **kwargs)

        self.h.run_cmd = run_with_sig  # type: ignore[method-assign]
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 77)
        self.assertFalse(self.h.dl_killed)

    def test_signal_during_download_kills_dl_unit_and_aborts(self) -> None:
        def hook(_proc: FakePopen, calls: int, _timeout: float | None) -> str:
            if calls == 1:
                os.kill(os.getpid(), signal.SIGTERM)
                return "timeout"
            return "done"

        self.h.dl_wait_hook = hook
        rc = gs_update.run_gs_update(["gs-update"], self.h.make_config())
        self.assertEqual(rc, 78)
        self.assertEqual(self.h.stdout_buf.getvalue(), "FAILED_DOWNLOAD\n")
        self.assertTrue(self.h.dl_killed)
        self.assertFalse(any(e.startswith("install:") for e in self.h.events))


class TestS1DeployScript(unittest.TestCase):
    def test_apply_check_and_rollback_safety(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            dst = root / "usr" / "local" / "sbin" / "gs-update"
            bk = root / "root" / "s1-backup"
            upd = root / "var" / "lib" / "gs-update"
            sudoers = root / "etc" / "sudoers.d" / "gsstew"

            dst.parent.mkdir(parents=True)
            dst.write_text("#!/usr/bin/env bash\necho pre-s1\n", encoding="utf-8")
            os.chmod(dst, 0o755)
            pre_s1_text = dst.read_text(encoding="utf-8")

            env = {
                **os.environ,
                "S1_SRC_SCRIPT": str(GS_UPDATE_PATH),
                "S1_DST_SCRIPT": str(dst),
                "S1_BACKUP_DIR": str(bk),
                "S1_UPDATE_DIR": str(upd),
                "S1_SUDOERS_GSSTEW": str(sudoers),
                "S1_SKIP_ROOT_CHECK": "1",
            }

            r_apply = subprocess.run(
                ["bash", str(S1_DEPLOY_PATH), "apply"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_apply.returncode, 0, r_apply.stderr)
            self.assertEqual(stat.S_IMODE(os.stat(dst).st_mode), 0o755)
            self.assertEqual(stat.S_IMODE(os.stat(upd).st_mode), 0o755)
            self.assertTrue((bk / "gs-update.pre-s1").is_file())

            r_check = subprocess.run(
                ["bash", str(S1_DEPLOY_PATH), "check"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_check.returncode, 0, r_check.stderr)

            # check MUST fail when source script is missing for SHA-256 verification
            r_check_nosrc = subprocess.run(
                ["bash", str(S1_DEPLOY_PATH), "check"],
                env={**env, "S1_SRC_SCRIPT": str(root / "missing-gs-update")},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(r_check_nosrc.returncode, 0)
            self.assertIn("source script missing", r_check_nosrc.stderr)

            # Place real unreviewed/installing marks + gsstew sudoers
            (upd / "unreviewed").write_text('{"real":1}\n', encoding="utf-8")
            (upd / "installing").write_text('{"real":2}\n', encoding="utf-8")
            sudoers.parent.mkdir(parents=True)
            sudoers.write_text("# gsstew\n", encoding="utf-8")

            # Rollback MUST refuse when gsstew sudoers exists
            r_rb_refused = subprocess.run(
                ["bash", str(S1_DEPLOY_PATH), "rollback"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(r_rb_refused.returncode, 0)
            self.assertIn("refusing rollback", r_rb_refused.stderr)

            # Remove gsstew sudoers -> rollback succeeds, preserves real marks, and warns
            sudoers.unlink()
            r_rb = subprocess.run(
                ["bash", str(S1_DEPLOY_PATH), "rollback"],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_rb.returncode, 0, r_rb.stderr)
            self.assertIn("WARNING: preserved unreviewed/installing", r_rb.stderr)
            self.assertEqual(dst.read_text(encoding="utf-8"), pre_s1_text)
            self.assertEqual((upd / "unreviewed").read_text(encoding="utf-8"), '{"real":1}\n')
            self.assertEqual((upd / "installing").read_text(encoding="utf-8"), '{"real":2}\n')


if __name__ == "__main__":
    unittest.main()
