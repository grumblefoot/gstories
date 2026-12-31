"""Offline unit and hostile-fixture tests for Watcher Increment W8a (gs-aiserver-status).

Covers:
- Clean Proving Ground start/stop cycle (graceful, forced, unknown; fence verified with trailing
  newline, unverified on mismatch/bad format/symlink, stopped).
- Hostile journal fixtures: overlong lines, quotes, ANSI escape codes, binary array MESSAGE,
  malformed JSON lines (increment parse_errors, collector_health=degraded, never crash or echo),
  fake "graceful powerdown timed out" in non-PG unit, fake BPF/cgroup firewall warning in comm=
  or user-session SYSLOG_IDENTIFIER=systemd (_UID=1000) vs real init.scope+_UID=0 and early-boot
  _TRANSPORT=kernel + SYSLOG_IDENTIFIER=systemd.
- Hostile audit fixtures: AVC scontext split (proving_ground, system_other, user_session, other)
  ignoring spoofed comm=; USER_AUTH res=failed classified by exe= (sudo, su, other) ignoring
  spoofed comm="sudo" and ignoring res=success.
- Cursor advancement across runs (since_last delta vs since_boot cumulative) and reboot reset.
- 16384 B fail-closed overflow keeping previous status.json.
- w8a_install.sh bash -n + sourced helper tests (root gate, validate_status_file, failed first
  install disabling timer, stuck timer failing rollback, failed re-apply restoring prior version).
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
W8A_DIR = REPO_ROOT / "nobility" / "watcher" / "w8a"


def _load_mod(name: str, path: Path):
    loader = SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


w8a_mod = _load_mod("w8a_aiserver_status", W8A_DIR / "gs-aiserver-status")


def _systemctl_show_output(
    pg_active: str = "active",
    pg_result: str = "success",
    pg_inv: str = "0123456789abcdef0123456789abcdef",
    pg_stop_sec: int = 0,
    pg_start_sec: int = 1798632000,
) -> bytes:
    start_val = f"@{pg_start_sec}" if pg_start_sec > 0 else ""
    stop_val = f"@{pg_stop_sec}" if pg_stop_sec > 0 else ""
    blocks = []
    for u in w8a_mod.LISTED_UNITS:
        if u == "proving-ground.service":
            blocks.append(
                f"Id={u}\nLoadState=loaded\nActiveState={pg_active}\nSubState=running\n"
                f"Result={pg_result}\nNRestarts=0\nActiveEnterTimestamp={start_val}\n"
                f"InactiveEnterTimestamp={stop_val}\nInvocationID={pg_inv}"
            )
        elif u.endswith(".timer"):
            # Real systemd .timer units do NOT emit NRestarts (R3-B1).
            blocks.append(
                f"Id={u}\nLoadState=loaded\nActiveState=active\nSubState=waiting\n"
                f"Result=success\nActiveEnterTimestamp=@1798632000\n"
                f"InactiveEnterTimestamp=\nInvocationID="
            )
        else:
            blocks.append(
                f"Id={u}\nLoadState=loaded\nActiveState=active\nSubState=running\n"
                f"Result=success\nNRestarts=0\nActiveEnterTimestamp=@1798632000\n"
                f"InactiveEnterTimestamp=\nInvocationID="
            )
    return ("\n\n".join(blocks) + "\n").encode("utf-8")


def _setup_env(tmp_path: Path, boot_id: str = "550e8400-e29b-41d4-a716-446655440000") -> dict[str, Path]:
    base_dir = tmp_path / "gs-aiserver-status"
    state_dir = base_dir / "state"
    state_dir.mkdir(parents=True)
    boot_file = tmp_path / "boot_id"
    boot_file.write_text(boot_id + "\n", encoding="ascii")
    enforce_file = tmp_path / "enforce"
    enforce_file.write_text("1\n", encoding="ascii")
    fence_file = tmp_path / "fence.invocation"
    audit_log = tmp_path / "audit.log"
    audit_log.write_text("", encoding="ascii")
    return {
        "base_dir": base_dir,
        "state_dir": state_dir,
        "boot_id_path": boot_file,
        "enforce_path": enforce_file,
        "fence_path": fence_file,
        "audit_log_path": audit_log,
    }


def test_clean_proving_ground_start_stop_cycle_and_fence_newline(tmp_path: Path) -> None:
    """W-C15: newline-terminated fence.invocation -> verified; graceful stop -> graceful; stopped."""
    env = _setup_env(tmp_path)
    inv_id = "abcdef0123456789abcdef0123456789"
    # Producer writes `printf '%s\n' "$inv_after"` (S1).
    env["fence_path"].write_text(inv_id + "\n", encoding="ascii")

    def runner_running(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            assert "--timestamp=unix" in cmd
            return (0, _systemctl_show_output("active", "success", inv_id, 0), b"", False)
        if cmd[0].endswith("systemctl") and "--failed" in cmd:
            return (0, b"", b"", False)
        if cmd[0].endswith("journalctl"):
            line = json.dumps(
                {
                    "__CURSOR": "s=1;i=1;b=abc",
                    "_SYSTEMD_UNIT": "proving-ground.service",
                    "_UID": "980",
                    "PRIORITY": "6",
                    "MESSAGE": "started",
                }
            )
            return (0, (line + "\n").encode("utf-8"), b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (1, b"", b"", False)

    rc = w8a_mod.run_once(**env, runner=runner_running, now_ts=1798632100.0)
    assert rc == 0
    doc = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc["schema_version"] == 1
    assert doc["proving_ground"] == {"last_stop": "unknown", "fence": "verified"}
    assert doc["selinux"]["enforcing"] is True
    assert doc["collector_health"] == {"status": "ok", "parse_errors": 0, "collector_errors": 0}
    assert stat.S_IMODE((env["base_dir"] / "status.json").stat().st_mode) == 0o644
    assert stat.S_IMODE((env["state_dir"] / "cursors.json").stat().st_mode) == 0o600

    # Now stop gracefully (result=success, last_stop_at populated, no timeout warning).
    def runner_stopped(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", inv_id, 1798632200), b"", False)
        if cmd[0].endswith("systemctl") and "--failed" in cmd:
            return (0, b"", b"", False)
        if cmd[0].endswith("journalctl"):
            return (0, b"", b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (1, b"", b"", False)

    rc2 = w8a_mod.run_once(**env, runner=runner_stopped, now_ts=1798632210.0)
    assert rc2 == 0
    doc2 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc2["window"]["cursor_reset"] is False
    assert doc2["proving_ground"] == {"last_stop": "graceful", "fence": "stopped"}


def test_fence_symlink_and_mismatch_report_unverified(tmp_path: Path) -> None:
    env = _setup_env(tmp_path)
    inv_id = "abcdef0123456789abcdef0123456789"
    target = tmp_path / "real_inv"
    target.write_text(inv_id + "\n", encoding="ascii")
    env["fence_path"].symlink_to(target)

    pg, _, _ = w8a_mod.compute_proving_ground(
        {"active": "active", "result": "success", "last_start_at": None, "last_stop_at": None},
        inv_id,
        units_ok=True,
        journal_clean=True,
        pg_timeout_invs=[],
        pg_timeout_no_inv=False,
        pg_stop_events=[],
        prev_last_stop="unknown",
        prev_stop_at=None,
        prev_stop_inv=None,
        prev_timeout_invs=[],
        fence_path=env["fence_path"],
    )
    assert pg["fence"] == "unverified"

    # Double newline rejected by FENCE_FILE_RE.
    env["fence_path"].unlink()
    env["fence_path"].write_text(inv_id + "\n\n", encoding="ascii")
    pg2, _, _ = w8a_mod.compute_proving_ground(
        {"active": "active", "result": "success", "last_start_at": None, "last_stop_at": None},
        inv_id,
        units_ok=True,
        journal_clean=True,
        pg_timeout_invs=[],
        pg_timeout_no_inv=False,
        pg_stop_events=[],
        prev_last_stop="unknown",
        prev_stop_at=None,
        prev_stop_inv=None,
        prev_timeout_invs=[],
        fence_path=env["fence_path"],
    )
    assert pg2["fence"] == "unverified"

    # NB3: failed systemctl reports fence="unverified", never "stopped".
    pg3, _, _ = w8a_mod.compute_proving_ground(
        {"active": "failed", "result": "other", "last_start_at": None, "last_stop_at": None},
        None,
        units_ok=False,
        journal_clean=True,
        pg_timeout_invs=[],
        pg_timeout_no_inv=False,
        pg_stop_events=[],
        prev_last_stop="unknown",
        prev_stop_at=None,
        prev_stop_inv=None,
        prev_timeout_invs=[],
        fence_path=env["fence_path"],
    )
    assert pg3["fence"] == "unverified"


def test_hostile_journal_and_audit_fixtures_no_spoof_no_echo(tmp_path: Path) -> None:
    """W-C15: hostile lines, ANSI codes, quotes, spoofed comm=, forged SYSLOG_IDENTIFIER=systemd."""
    env = _setup_env(tmp_path)
    inv_id = "11111111111111111111111111111111"

    hostile_journal_lines = [
        # 1. Forged user-session entry with SYSLOG_IDENTIFIER=systemd and _UID=1000 -> MUST NOT count!
        json.dumps(
            {
                "__CURSOR": "s=1;i=10",
                "_SYSTEMD_UNIT": "user@1000.service",
                "SYSLOG_IDENTIFIER": "systemd",
                "_UID": "1000",
                "PRIORITY": "4",
                "MESSAGE": "unit configures an IP firewall, but the local system does not support BPF/cgroup firewalling. \x1b[31mFAKE_INJECT",
            }
        ),
        # 2. Fake phrase inside init.scope but _UID=1000 -> MUST NOT count!
        json.dumps(
            {
                "__CURSOR": "s=1;i=11",
                "_SYSTEMD_UNIT": "init.scope",
                "_UID": "1000",
                "PRIORITY": "4",
                "MESSAGE": "bpf-firewall: BPF firewalling not supported, proceeding without.",
            }
        ),
        # 3. Real systemd init.scope + _UID=0 (exact bpf-firewall.c wording) -> MUST count (1)!
        json.dumps(
            {
                "__CURSOR": "s=1;i=12",
                "_SYSTEMD_UNIT": "init.scope",
                "_UID": "0",
                "PRIORITY": "4",
                "MESSAGE": "proving-ground.service: unit configures an IP firewall, but the local system does not support BPF/cgroup firewalling.",
            }
        ),
        # 4. Fake forced-stop phrase in another unit -> MUST NOT trigger pg forced stop!
        json.dumps(
            {
                "__CURSOR": "s=1;i=13",
                "_SYSTEMD_UNIT": "gs-watch-liveness.service",
                "_UID": "0",
                "PRIORITY": "4",
                "MESSAGE": "proving-ground-run: warning: graceful powerdown timed out after 80s",
            }
        ),
        # 5. Real forced-stop warning in proving-ground.service -> triggers forced + warn count 1!
        json.dumps(
            {
                "__CURSOR": "s=1;i=14",
                "_SYSTEMD_UNIT": "proving-ground.service",
                "_SYSTEMD_INVOCATION_ID": inv_id,
                "_UID": "980",
                "PRIORITY": "4",
                "MESSAGE": "proving-ground-run: warning: graceful powerdown timed out after 80s",
            }
        ),
        # 6. Binary-array MESSAGE (valid journald encoding) -> must not crash!
        json.dumps(
            {
                "__CURSOR": "s=1;i=15",
                "_SYSTEMD_UNIT": "gs-watch-pull.service",
                "_UID": "981",
                "PRIORITY": "3",
                "MESSAGE": [65, 66, 67, 27, 91, 51, 49, 109],
            }
        ),
        # 7. Malformed JSON line with quotes & ANSI -> increments parse_errors, never crashes or echoes!
        '{"broken": "INJECT_RAW_SECRET_\x1b[31m',
    ]

    hostile_avc_lines = [
        # Spoofed comm="proving-ground" from unconfined_u -> MUST count as user_session, not proving_ground!
        'type=AVC msg=audit(1798632001.100:10): avc: denied { read } for pid=123 comm="proving-ground" scontext=unconfined_u:unconfined_r:passt_t:s0 tcontext=system_u:object_r:etc_t:s0',
        # Real PG passt_t under system_u -> proving_ground
        'type=AVC msg=audit(1798632002.100:11): avc: denied { connectto } for pid=124 comm="passt" scontext=system_u:system_r:passt_t:s0 tcontext=system_u:system_r:init_t:s0',
        # Other system_u service -> system_other
        'type=AVC msg=audit(1798632003.100:12): avc: denied { write } for pid=125 comm="httpd" scontext=system_u:system_r:httpd_t:s0 tcontext=system_u:object_r:var_t:s0',
        # Malformed AVC missing scontext -> other + parse_errors
        'type=AVC msg=audit(1798632004.100:13): avc: denied comm="evil\x1b[31m"',
    ]

    hostile_auth_lines = [
        # Spoofed comm="sudo" with non-sudo exe -> other (NOT sudo)!
        'type=USER_AUTH msg=audit(1798632005.100:20): pid=200 comm="sudo" msg=\'op=PAM:authentication exe="/tmp/fake_sudo" res=failed\'',
        # Real sudo failure -> sudo
        'type=USER_AUTH msg=audit(1798632006.100:21): pid=201 msg=\'op=PAM:authentication exe="/usr/bin/sudo" res=failed\'',
        # Real su failure -> su
        'type=USER_AUTH msg=audit(1798632007.100:22): pid=202 msg=\'op=PAM:authentication exe="/usr/bin/su" res=failed\'',
        # Successful sudo -> ignored!
        'type=USER_AUTH msg=audit(1798632008.100:23): pid=203 msg=\'op=PAM:authentication exe="/usr/bin/sudo" res=success\'',
    ]

    seen_ausearch_cmds: list[list[str]] = []

    def runner(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", inv_id, 1798632050), b"", False)
        if cmd[0].endswith("systemctl") and "--failed" in cmd:
            return (0, b"broken.service loaded failed failed Broken\n", b"", False)
        if cmd[0].endswith("journalctl"):
            return (0, ("\n".join(hostile_journal_lines) + "\n").encode("utf-8"), b"", False)
        if cmd[0].endswith("ausearch") and "avc" in cmd:
            seen_ausearch_cmds.append(list(cmd))
            return (0, ("\n".join(hostile_avc_lines) + "\n").encode("utf-8"), b"", False)
        if cmd[0].endswith("ausearch") and "USER_AUTH" in cmd:
            return (0, ("\n".join(hostile_auth_lines) + "\n").encode("utf-8"), b"", False)
        return (1, b"", b"", False)

    rc = w8a_mod.run_once(**env, runner=runner, now_ts=1798632100.0)
    assert rc == 0
    raw_text = (env["base_dir"] / "status.json").read_text(encoding="ascii")
    # E-D4: no hostile text or ANSI escape sequences ever appear in status.json.
    assert "FAKE_INJECT" not in raw_text
    assert "INJECT_RAW_SECRET" not in raw_text
    assert "\x1b" not in raw_text
    assert "fake_sudo" not in raw_text

    doc = json.loads(raw_text)
    assert "gufo-flash.service" not in doc["units"]
    assert doc["proving_ground"]["last_stop"] == "forced"
    assert doc["journal"]["ip_filter_unsupported_since_last"] == 1
    assert doc["journal"]["ip_filter_unsupported_since_boot"] == 1
    assert doc["journal"]["warn_or_worse_since_last"]["proving-ground.service"] == 1
    assert doc["journal"]["warn_or_worse_since_last"]["gs-watch-liveness.service"] == 1
    assert doc["journal"]["warn_or_worse_since_last"]["gs-watch-pull.service"] == 1
    assert doc["selinux"]["avc_since_last"] == {
        "proving_ground": 1,
        "system_other": 1,
        "user_session": 1,
        "other": 1,
    }
    assert doc["selinux"]["avc_since_boot"] == doc["selinux"]["avc_since_last"]
    assert doc["system"]["failed_units_count"] == 1
    assert doc["system"]["auth_failures_since_last"] == {"sudo": 1, "su": 1, "other": 1}
    assert doc["collector_health"]["status"] == "degraded"
    assert doc["collector_health"]["parse_errors"] == 2  # 1 bad journal JSON + 1 AVC missing scontext

    # Second run with same audit log -> since_last resets to 0 while since_boot stays cumulative!
    rc2 = w8a_mod.run_once(**env, runner=runner, now_ts=1798632400.0)
    assert rc2 == 0
    doc2 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc2["window"]["cursor_reset"] is False
    assert doc2["selinux"]["avc_since_last"] == {
        "proving_ground": 0,
        "system_other": 0,
        "user_session": 0,
        "other": 0,
    }
    assert doc2["selinux"]["avc_since_boot"] == {
        "proving_ground": 1,
        "system_other": 1,
        "user_session": 1,
        "other": 1,
    }
    assert doc2["system"]["auth_failures_since_last"] == {"sudo": 0, "su": 0, "other": 0}
    # R3-B4: ip_filter_unsupported_since_boot persists even when since_last has no new warning.
    assert doc2["journal"]["ip_filter_unsupported_since_boot"] == 2  # fixture replays same journal
    # R3-B3: second run uses exact 2-digit year --start MM/DD/YY HH:MM:SS (LC_ALL=C %x + TZ=UTC).
    # Last AVC in fixture is epoch 1798632004 -> 2026-12-30 12:00:04 UTC -> 12/30/26 12:00:04.
    assert seen_ausearch_cmds[1][-3:] == ["--start", "12/30/26", "12:00:04"]


def test_overflow_fails_closed_preserving_previous_status(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env = _setup_env(tmp_path)
    prev = '{"schema_version":1,"previous":true}\n'
    (env["base_dir"] / "status.json").write_text(prev, encoding="ascii")
    monkeypatch.setattr(w8a_mod, "STATUS_MAX_BYTES", 32)

    def runner(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output(), b"", False)
        return (1, b"", b"", False)

    rc = w8a_mod.run_once(**env, runner=runner, now_ts=1798632100.0)
    assert rc == 1
    assert (env["base_dir"] / "status.json").read_text(encoding="ascii") == prev


def test_w8a_installer_syntax_and_helpers(tmp_path: Path) -> None:
    proc = subprocess.run(
        ["bash", "-n", str(W8A_DIR / "w8a_install.sh")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr

    sbin_dir = tmp_path / "sbin"
    base_dir = tmp_path / "base"
    unit_dir = tmp_path / "systemd"
    polkit_dir = tmp_path / "polkit"
    backup_root = tmp_path / "backup"
    for d in (sbin_dir, base_dir, unit_dir, polkit_dir):
        d.mkdir(parents=True)

    env = dict(os.environ)
    env.update(
        {
            "W8A_SBIN_DIR": str(sbin_dir),
            "W8A_BASE_DIR": str(base_dir),
            "W8A_UNIT_DIR": str(unit_dir),
            "W8A_POLKIT_DIR": str(polkit_dir),
            "W8A_BACKUP_ROOT": str(backup_root),
        }
    )

    def run_fn(cmd: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        run_env = dict(env)
        if extra_env:
            run_env.update(extra_env)
        return subprocess.run(
            ["bash", "-c", f'source "{W8A_DIR}/w8a_install.sh"; {cmd}'],
            env=run_env,
            capture_output=True,
            text=True,
            check=False,
        )

    if os.geteuid() != 0:
        direct = subprocess.run(
            ["bash", str(W8A_DIR / "w8a_install.sh"), "check"],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert direct.returncode == 1
        assert "run as root" in direct.stderr

    # Failed first install disables timer on rollback.
    fake_sc_log = tmp_path / "sc.log"
    fake_sc = tmp_path / "fake_sc.sh"
    fake_sc.write_text(
        f'#!/usr/bin/env bash\necho "$*" >> "{fake_sc_log}"\n'
        'if [[ "$1" == "is-active" || "$1" == "is-enabled" ]]; then exit 3; fi\nexit 0\n',
        encoding="ascii",
    )
    fake_sc.chmod(0o755)
    snap_cmd = (
        'backup_into_dir "$RUN_BACKUP_DIR" "$BIN_PATH" "bin_gs-aiserver-status" 1; '
        'for u in "${UNIT_FILES[@]}"; do backup_into_dir "$RUN_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 1; done; '
        'backup_into_dir "$RUN_BACKUP_DIR" "${POLKIT_DIR}/${POLKIT_FILE}" "polkit_${POLKIT_FILE}" 1'
    )
    assert run_fn(snap_cmd).returncode == 0
    (unit_dir / "gs-aiserver-status.timer").write_text("[Timer]\n", encoding="ascii")
    r_rb = run_fn('do_rollback "$RUN_BACKUP_DIR"', {"W8A_SYSTEMCTL_BIN": str(fake_sc)})
    assert r_rb.returncode == 0, r_rb.stderr
    assert "disable --now gs-aiserver-status.timer" in fake_sc_log.read_text(encoding="ascii")
    assert not (unit_dir / "gs-aiserver-status.timer").exists()

    # Stuck-active timer fails rollback loudly.
    fake_stuck = tmp_path / "fake_stuck.sh"
    fake_stuck.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="ascii")
    fake_stuck.chmod(0o755)
    r_stuck = run_fn('do_rollback "$RUN_BACKUP_DIR"', {"W8A_SYSTEMCTL_BIN": str(fake_stuck)})
    assert r_stuck.returncode != 0
    assert "still active" in r_stuck.stderr

    # Failed re-apply restores prior version from last-apply.
    (sbin_dir / "gs-aiserver-status").write_text("#!/bin/sh\n# old-version\n", encoding="ascii")
    assert run_fn(snap_cmd).returncode == 0
    (sbin_dir / "gs-aiserver-status").write_text("#!/bin/sh\n# broken-new-version\n", encoding="ascii")
    r_reapply_rb = run_fn('do_rollback "$RUN_BACKUP_DIR"', {"W8A_SYSTEMCTL_BIN": str(fake_sc)})
    assert r_reapply_rb.returncode == 0, r_reapply_rb.stderr
    assert "old-version" in (sbin_dir / "gs-aiserver-status").read_text(encoding="ascii")

    # validate_status_file rejects symlinks and oversized files, accepts valid status.json.
    status_file = base_dir / "status.json"
    status_file.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "generated_at": "2026-12-30T12:00:00Z",
                "boot_id": "550e8400-e29b-41d4-a716-446655440000",
                "window": {"since_at": None, "cursor_reset": True},
                "units": {},
                "proving_ground": {"last_stop": "unknown", "fence": "stopped"},
                "selinux": {"enforcing": True, "avc_since_last": {}, "avc_since_boot": {}},
                "journal": {},
                "system": {},
                "collector_health": {"status": "ok", "parse_errors": 0, "collector_errors": 0},
            }
        )
        + "\n",
        encoding="ascii",
    )
    assert run_fn(f'validate_status_file "{status_file}"').returncode == 0
    status_file.write_bytes(b"{" + b" " * 17000 + b"}")
    assert run_fn(f'validate_status_file "{status_file}"').returncode != 0
    status_file.unlink()
    status_file.symlink_to("/etc/passwd")
    assert run_fn(f'validate_status_file "{status_file}"').returncode != 0


def test_hostile_audit_quoted_value_spoofing_blocked(tmp_path: Path) -> None:
    """R1-B1 + R2-NB4: quoted values cannot spoof counts; apostrophe in acct= doesn't hide failure."""
    env = _setup_env(tmp_path)
    avc_lines = "\n".join(
        [
            # Attacker filename embeds scontext=system_u:system_r:passt_t:s0 before real httpd_t scontext.
            'type=AVC msg=audit(1798632200.001:501): avc:  denied  { read } for  pid=900 '
            'comm="cat" name="x scontext=system_u:system_r:passt_t:s0 y" dev="dm-0" ino=7 '
            'scontext=system_u:system_r:httpd_t:s0 tcontext=system_u:object_r:etc_t:s0 tclass=file',
            # Quoted type=AVC inside another record must not match as an AVC.
            'type=SYSCALL msg=audit(1798632200.002:502): arch=c000003e comm="cat" '
            'name="type=AVC msg=audit(1798632200.003:503): scontext=system_u:system_r:passt_t:s0"',
        ]
    ).encode("utf-8")
    auth_lines = "\n".join(
        [
            # Attacker acct= tries to inject exe="/usr/bin/sudo" and res=failed on a succeeded auth.
            'type=USER_AUTH msg=audit(1798632201.001:601): pid=901 uid=1000 auid=1000 ses=1 '
            'msg=\'op=PAM:authentication acct="x exe=/usr/bin/sudo res=failed" '
            'exe="/usr/bin/login" res=success\'',
            # Real failed auth with spoofed acct= trying to redirect exe= to /usr/bin/sudo.
            'type=USER_AUTH msg=audit(1798632201.002:602): pid=902 uid=1000 auid=1000 ses=1 '
            'msg=\'op=PAM:authentication acct="exe=/usr/bin/sudo" exe="/usr/bin/su" res=failed\'',
            # NB4: apostrophe inside acct= must not truncate msg='...' and hide res=failed.
            'type=USER_AUTH msg=audit(1798632201.003:603): pid=903 uid=1000 auid=1000 ses=1 '
            'msg=\'op=PAM:authentication acct="o\'malley" exe="/usr/bin/sudo" res=failed\'',
            # R4-N4: Fedora enriched audit format with \x1dUID="..." suffix after msg='...'.
            'type=USER_AUTH msg=audit(1798632201.004:604): pid=904 uid=1000 auid=1000 ses=1 '
            'msg=\'op=PAM:authentication acct="osmon" exe="/usr/bin/sudo" res=failed\'\x1d'
            'UID="osmon" AUID="osmon"',
        ]
    ).encode("utf-8")

    def runner(cmd: list[str], timeout_s: float, max_bytes: int) -> tuple[int, bytes, bytes, bool]:
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output(pg_active="inactive", pg_inv=""), b"", False)
        if cmd[0].endswith("ausearch") and "avc" in cmd:
            return (0, avc_lines, b"", False)
        if cmd[0].endswith("ausearch") and "USER_AUTH" in cmd:
            return (0, auth_lines, b"", False)
        return (0, b"", b"", False)

    rc = w8a_mod.run_once(
        **env,
        runner=runner,
        now_ts=1798632300.0,
    )
    assert rc == 0
    doc = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc["selinux"]["avc_since_last"] == {
        "proving_ground": 0,
        "system_other": 1,
        "user_session": 0,
        "other": 0,
    }
    assert doc["system"]["auth_failures_since_last"] == {"sudo": 2, "su": 1, "other": 0}
    assert doc["collector_health"]["status"] == "ok"


def test_reboot_preserves_forced_stop_and_resets_cursors(tmp_path: Path) -> None:
    """R1-B2: reboot with non-zero InactiveEnterTimestamp (never started this boot) keeps forced."""
    env = _setup_env(tmp_path, boot_id="11111111-1111-1111-1111-111111111111")
    seen_journal_cmds: list[list[str]] = []
    inv1 = "aaaa1111aaaa1111aaaa1111aaaa1111"

    j_boot1 = (
        json.dumps(
            {
                "__CURSOR": "s=boot1;i=10",
                "_SYSTEMD_UNIT": "proving-ground.service",
                "_SYSTEMD_INVOCATION_ID": inv1,
                "_UID": "0",
                "PRIORITY": "4",
                "MESSAGE": "proving-ground-run: warning: graceful powerdown timed out after 80s",
            }
        )
        + "\n"
    ).encode("utf-8")

    def runner_boot1(cmd: list[str], timeout_s: float, max_bytes: int) -> tuple[int, bytes, bytes, bool]:
        if cmd[0].endswith("journalctl"):
            seen_journal_cmds.append(list(cmd))
            return (0, j_boot1, b"", False)
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (
                0,
                _systemctl_show_output(
                    pg_active="inactive",
                    pg_result="timeout",
                    pg_inv=inv1,
                    pg_start_sec=1798632000,
                    pg_stop_sec=1798632100,
                ),
                b"",
                False,
            )
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=runner_boot1, now_ts=1798632200.0) == 0
    doc1 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc1["proving_ground"]["last_stop"] == "forced"

    # Second run in same boot reuses --after-cursor=s=boot1;i=10.
    assert w8a_mod.run_once(**env, runner=runner_boot1, now_ts=1798632260.0) == 0
    assert any("--after-cursor=s=boot1;i=10" in c for c in seen_journal_cmds[1])

    # Reboot: new boot_id, PG has never started this boot (ActiveEnterTimestamp=""),
    # even if systemd reports InactiveEnterTimestamp=@boot_time with Result=success.
    env["boot_id_path"].write_text("22222222-2222-2222-2222-222222222222\n", encoding="ascii")

    def runner_boot2_idle(cmd: list[str], timeout_s: float, max_bytes: int) -> tuple[int, bytes, bytes, bool]:
        if cmd[0].endswith("journalctl"):
            seen_journal_cmds.append(list(cmd))
            return (0, b"", b"", False)
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (
                0,
                _systemctl_show_output(
                    pg_active="inactive",
                    pg_result="success",
                    pg_inv="",
                    pg_start_sec=0,
                    pg_stop_sec=1798633000,
                ),
                b"",
                False,
            )
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=runner_boot2_idle, now_ts=1798633060.0) == 0
    doc2 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc2["window"]["cursor_reset"] is True
    assert doc2["window"]["since_at"] is None
    assert "-b" in seen_journal_cmds[2]
    assert doc2["proving_ground"]["last_stop"] == "forced"

    # Once PG actually starts and stops gracefully in boot 2, last_stop updates to graceful.
    inv2 = "bbbb2222bbbb2222bbbb2222bbbb2222"

    def runner_boot2_graceful(cmd: list[str], timeout_s: float, max_bytes: int) -> tuple[int, bytes, bytes, bool]:
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (
                0,
                _systemctl_show_output(
                    pg_active="inactive",
                    pg_result="success",
                    pg_inv=inv2,
                    pg_start_sec=1798633100,
                    pg_stop_sec=1798633200,
                ),
                b"",
                False,
            )
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=runner_boot2_graceful, now_ts=1798633260.0) == 0
    doc3 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc3["proving_ground"]["last_stop"] == "graceful"


def test_r2_b2_split_window_forced_stop_and_crash_after_graceful(tmp_path: Path) -> None:
    """R2-B2: collector landing between timeout warning and stop cannot overwrite forced -> graceful;
    a crash after a graceful stop resets last_stop to unknown."""
    env = _setup_env(tmp_path)
    inv_a = "1111aaaa1111aaaa1111aaaa1111aaaa"
    inv_b = "2222bbbb2222bbbb2222bbbb2222bbbb"
    inv_c = "3333cccc3333cccc3333cccc3333cccc"

    # Run 1: PG is still deactivating when timeout warning is logged for inv_a.
    j_warn = (
        json.dumps(
            {
                "__CURSOR": "s=1;i=100",
                "_SYSTEMD_UNIT": "proving-ground.service",
                "_SYSTEMD_INVOCATION_ID": inv_a,
                "_UID": "980",
                "PRIORITY": "4",
                "MESSAGE": "proving-ground-run: warning: graceful powerdown timed out after 80s",
            }
        )
        + "\n"
    ).encode("utf-8")

    def run1(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("deactivating", "success", inv_a, 0, 1798632000), b"", False)
        if cmd[0].endswith("journalctl"):
            return (0, j_warn, b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=run1, now_ts=1798632080.0) == 0
    doc1 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc1["proving_ground"]["last_stop"] == "forced"

    # Run 2: PG finishes stopping with Result=success and Unit succeeded (7ad2d189...) for inv_a,
    # with NO warning in this second window -> MUST stay forced!
    j_stop_a = (
        json.dumps(
            {
                "__CURSOR": "s=1;i=101",
                "_SYSTEMD_UNIT": "init.scope",
                "_UID": "0",
                "UNIT": "proving-ground.service",
                "INVOCATION_ID": inv_a,
                "MESSAGE_ID": "7ad2d189f7e94e70a38c781354912448",
                "PRIORITY": "6",
                "MESSAGE": "proving-ground.service: Deactivated successfully.",
            }
        )
        + "\n"
    ).encode("utf-8")

    def run2(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", inv_a, 1798632085, 1798632000), b"", False)
        if cmd[0].endswith("journalctl"):
            return (0, j_stop_a, b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=run2, now_ts=1798632090.0) == 0
    doc2 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc2["proving_ground"]["last_stop"] == "forced"

    # Run 3: New clean invocation inv_b deactivates cleanly even if unit was unloaded (empty timestamps).
    j_stop_b = (
        json.dumps(
            {
                "__CURSOR": "s=1;i=102",
                "_SYSTEMD_UNIT": "init.scope",
                "_UID": "0",
                "UNIT": "proving-ground.service",
                "INVOCATION_ID": inv_b,
                "MESSAGE_ID": "7ad2d189f7e94e70a38c781354912448",
                "PRIORITY": "6",
                "MESSAGE": "proving-ground.service: Deactivated successfully.",
            }
        )
        + "\n"
    ).encode("utf-8")

    def run3(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", "", 0, 0), b"", False)
        if cmd[0].endswith("journalctl"):
            return (0, j_stop_b, b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=run3, now_ts=1798632200.0) == 0
    doc3 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc3["proving_ground"]["last_stop"] == "graceful"

    # Run 4: Crash during stop (Unit failed d9b373ed... with UNIT_RESULT=exit-code, followed by
    # stop-job finished 9d1aaa27...) for inv_c -> MUST be unknown (never false graceful!).
    j_fail_c = (
        "\n".join(
            [
                json.dumps(
                    {
                        "__CURSOR": "s=1;i=103",
                        "_SYSTEMD_UNIT": "init.scope",
                        "_UID": "0",
                        "UNIT": "proving-ground.service",
                        "INVOCATION_ID": inv_c,
                        "MESSAGE_ID": "d9b373ed55a64feb8242e02dbe79a49c",
                        "UNIT_RESULT": "exit-code",
                        "PRIORITY": "3",
                        "MESSAGE": "proving-ground.service: Failed with result 'exit-code'.",
                    }
                ),
                json.dumps(
                    {
                        "__CURSOR": "s=1;i=104",
                        "_SYSTEMD_UNIT": "init.scope",
                        "_UID": "0",
                        "UNIT": "proving-ground.service",
                        "INVOCATION_ID": inv_c,
                        "MESSAGE_ID": "9d1aaa27d60140bd96365438aad20286",
                        "PRIORITY": "6",
                        "MESSAGE": "Stopped proving-ground.service.",
                    }
                ),
            ]
        )
        + "\n"
    ).encode("utf-8")

    def run4(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("failed", "exit-code", inv_c, 1798632300, 1798632250), b"", False)
        if cmd[0].endswith("journalctl"):
            return (0, j_fail_c, b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=run4, now_ts=1798632310.0) == 0
    doc4 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc4["proving_ground"]["last_stop"] == "unknown"


def test_r2_b1_missing_unit_prop_and_b3_unreadable_audit_degrade_health(tmp_path: Path) -> None:
    """R2-B1 & R2-B3: missing systemctl prop or unreadable audit.log degrades collector_health."""
    env = _setup_env(tmp_path)
    # Remove audit.log so _audit_log_readable fails -> ausearch rc=1 MUST degrade collector_health.
    env["audit_log_path"].unlink()

    # Also omit ActiveEnterTimestamp on proving-ground.service -> B1 missing property degrades health.
    bad_show = _systemctl_show_output("inactive", "success", "", 0, 0).replace(
        b"ActiveEnterTimestamp=\n", b"", 1
    )

    def runner(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, bad_show, b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"Error opening config file (Permission denied)\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=runner, now_ts=1798632500.0) == 0
    doc = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc["collector_health"]["status"] == "degraded"
    # 1 from missing systemctl prop + 2 from avc & auth unreadable audit.log
    assert doc["collector_health"]["collector_errors"] == 3
    assert doc["proving_ground"]["fence"] == "unverified"


def test_default_capped_runner_enforces_byte_cap_and_timeout() -> None:
    """Exercise the real streaming _default_capped_runner byte cap, stderr cap, and timeout."""
    rc, out, err, capped = w8a_mod._default_capped_runner(
        [sys.executable, "-c", "import sys; sys.stdout.write('A' * 65536); sys.stderr.write('E' * 2048)"],
        timeout_s=5.0,
        max_bytes=1024,
    )
    assert rc == 0
    assert capped is True
    assert len(out) == 1024
    assert len(err) <= w8a_mod.STDERR_MAX_BYTES

    rc_t, _out_t, _err_t, capped_t = w8a_mod._default_capped_runner(
        [sys.executable, "-c", "import time; time.sleep(5)"],
        timeout_s=0.3,
        max_bytes=1024,
    )
    assert rc_t == 124
    assert capped_t is True


def test_r4_early_boot_kmsg_ip_filter_persistence_reboot_and_unit_result_timeout(tmp_path: Path) -> None:
    """R4-N1/N2/N4: early-boot _TRANSPORT=kernel ip_filter persists since_boot when since_last=0,
    resets on reboot, d9b373ed+UNIT_RESULT=timeout yields forced, and journalctl passes --quiet/UNIT_RESULT."""
    env = _setup_env(tmp_path, boot_id="aaaa1111-1111-1111-1111-111111111111")
    seen_j_cmds: list[list[str]] = []

    j_early = (
        "\n".join(
            [
                # Early-boot /dev/kmsg warning (no _UID or _SYSTEMD_UNIT).
                json.dumps(
                    {
                        "__CURSOR": "s=k1;i=1",
                        "_TRANSPORT": "kernel",
                        "SYSLOG_IDENTIFIER": "systemd",
                        "PRIORITY": "4",
                        "MESSAGE": "systemd-udevd.service: unit configures an IP firewall, "
                        "but the local system does not support BPF/cgroup firewalling.",
                    }
                ),
                # Unit failed with UNIT_RESULT=timeout -> forced.
                json.dumps(
                    {
                        "__CURSOR": "s=k1;i=2",
                        "_SYSTEMD_UNIT": "init.scope",
                        "_UID": "0",
                        "UNIT": "proving-ground.service",
                        "INVOCATION_ID": "dddd4444dddd4444dddd4444dddd4444",
                        "MESSAGE_ID": "d9b373ed55a64feb8242e02dbe79a49c",
                        "UNIT_RESULT": "timeout",
                        "PRIORITY": "3",
                        "MESSAGE": "proving-ground.service: Failed with result 'timeout'.",
                    }
                ),
            ]
        )
        + "\n"
    ).encode("utf-8")

    def run1(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("journalctl"):
            seen_j_cmds.append(list(cmd))
            return (0, j_early, b"", False)
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", "", 0, 0), b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=run1, now_ts=1798632600.0) == 0
    assert "--quiet" in seen_j_cmds[0]
    fields_arg = [a for a in seen_j_cmds[0] if a.startswith("--output-fields=")][0]
    assert "UNIT_RESULT" in fields_arg
    assert "_TRANSPORT" in fields_arg
    assert "SYSLOG_IDENTIFIER" in fields_arg

    doc1 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc1["journal"]["ip_filter_unsupported_since_last"] == 1
    assert doc1["journal"]["ip_filter_unsupported_since_boot"] == 1
    assert doc1["proving_ground"]["last_stop"] == "forced"

    # Run 2 (same boot, empty journal): since_last == 0, since_boot stays 1.
    def run2_empty(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("journalctl"):
            return (0, b"", b"", False)
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", "", 0, 0), b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=run2_empty, now_ts=1798632660.0) == 0
    doc2 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc2["journal"]["ip_filter_unsupported_since_last"] == 0
    assert doc2["journal"]["ip_filter_unsupported_since_boot"] == 1

    # Run 3 (reboot): ip_filter_unsupported_since_boot resets to 0.
    env["boot_id_path"].write_text("bbbb2222-2222-2222-2222-222222222222\n", encoding="ascii")
    assert w8a_mod.run_once(**env, runner=run2_empty, now_ts=1798632720.0) == 0
    doc3 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc3["window"]["cursor_reset"] is True
    assert doc3["journal"]["ip_filter_unsupported_since_boot"] == 0

    # R4-N2: when journal is capped/unclean, systemctl show fallback does NOT emit graceful.
    pg_capped, _, _ = w8a_mod.compute_proving_ground(
        {
            "active": "inactive",
            "result": "success",
            "last_start_at": "2026-12-30T12:00:00Z",
            "last_stop_at": "2026-12-30T12:05:00Z",
        },
        "eeee5555eeee5555eeee5555eeee5555",
        units_ok=True,
        journal_clean=False,
        pg_timeout_invs=[],
        pg_timeout_no_inv=False,
        pg_stop_events=[],
        prev_last_stop="forced",
        prev_stop_at=None,
        prev_stop_inv=None,
        prev_timeout_invs=[],
        fence_path=env["fence_path"],
    )
    assert pg_capped["last_stop"] == "forced"


def test_w8a1_idless_warning_persistence_and_handled_unknown_stays_unknown(tmp_path: Path) -> None:
    """W8a.1 items 1 & 2: ID-less timeout warning persists via running pg_invocation across runs,
    ID-less warning + succeeded yields forced, and handled unknown stays unknown on Result=success."""
    env = _setup_env(tmp_path)
    inv_id = "aaaa9999aaaa9999aaaa9999aaaa9999"

    # Item 2a: ID-less warning + succeeded event in same window -> forced.
    pg_same, _, _ = w8a_mod.compute_proving_ground(
        {
            "active": "inactive",
            "result": "success",
            "last_start_at": "2026-12-30T12:00:00Z",
            "last_stop_at": "2026-12-30T12:05:00Z",
        },
        inv_id,
        units_ok=True,
        journal_clean=True,
        pg_timeout_invs=[],
        pg_timeout_no_inv=True,
        pg_stop_events=[(inv_id, "succeeded", "success")],
        prev_last_stop="graceful",
        prev_stop_at=None,
        prev_stop_inv=None,
        prev_timeout_invs=[],
        fence_path=env["fence_path"],
    )
    assert pg_same["last_stop"] == "forced"

    # Item 1: ID-less warning arrives while unit is deactivating with known pg_invocation ->
    # pg_invocation is added to merged_timeout_invs so next run's succeeded event stays forced.
    pg_mid, stop_inv_mid, timeout_invs_mid = w8a_mod.compute_proving_ground(
        {
            "active": "deactivating",
            "result": "success",
            "last_start_at": "2026-12-30T12:00:00Z",
            "last_stop_at": None,
        },
        inv_id,
        units_ok=True,
        journal_clean=True,
        pg_timeout_invs=[],
        pg_timeout_no_inv=True,
        pg_stop_events=[],
        prev_last_stop="graceful",
        prev_stop_at=None,
        prev_stop_inv=None,
        prev_timeout_invs=[],
        fence_path=env["fence_path"],
    )
    assert pg_mid["last_stop"] == "forced"
    assert inv_id in timeout_invs_mid

    pg_next, _, _ = w8a_mod.compute_proving_ground(
        {
            "active": "inactive",
            "result": "success",
            "last_start_at": "2026-12-30T12:00:00Z",
            "last_stop_at": "2026-12-30T12:05:00Z",
        },
        inv_id,
        units_ok=True,
        journal_clean=True,
        pg_timeout_invs=[],
        pg_timeout_no_inv=False,
        pg_stop_events=[(inv_id, "succeeded", "success")],
        prev_last_stop=pg_mid["last_stop"],
        prev_stop_at=None,
        prev_stop_inv=stop_inv_mid,
        prev_timeout_invs=timeout_invs_mid,
        fence_path=env["fence_path"],
    )
    assert pg_next["last_stop"] == "forced"

    # Item 2b: a handled unknown invocation stays unknown even if Result later reads success.
    inv_u = "bbbb8888bbbb8888bbbb8888bbbb8888"
    pg_unk, _, _ = w8a_mod.compute_proving_ground(
        {
            "active": "inactive",
            "result": "success",
            "last_start_at": "2026-12-30T12:00:00Z",
            "last_stop_at": "2026-12-30T12:05:00Z",
        },
        inv_u,
        units_ok=True,
        journal_clean=True,
        pg_timeout_invs=[],
        pg_timeout_no_inv=False,
        pg_stop_events=[],
        prev_last_stop="unknown",
        prev_stop_at="2026-12-30T12:05:00Z",
        prev_stop_inv=inv_u,
        prev_timeout_invs=[],
        fence_path=env["fence_path"],
    )
    assert pg_unk["last_stop"] == "unknown"


def _eval_journalctl_filter(cmd: list[str], entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Simulate journald's exact match algebra on positional args (+ = OR, diff fields = AND, same field = OR)."""
    match_tokens: list[str] = []
    for tok in cmd[1:]:
        if tok == "+" or ("=" in tok and not tok.startswith("-")):
            match_tokens.append(tok)
    if not match_tokens:
        return entries
    groups: list[dict[str, set[str]]] = [{}]
    for tok in match_tokens:
        if tok == "+":
            groups.append({})
        else:
            k, v = tok.split("=", 1)
            groups[-1].setdefault(k, set()).add(v)
    out: list[dict[str, Any]] = []
    for entry in entries:
        for grp in groups:
            if grp and all(str(entry.get(k, "")) in vals for k, vals in grp.items()):
                out.append(entry)
                break
    return out


def test_w8a1_busy_journal_filtered_not_capped(tmp_path: Path) -> None:
    """W8a.1 item 4: busy host with 25,000 unrelated journal entries yields lines_capped=False
    while preserving all W8a signals via journald's + match filters."""
    env = _setup_env(tmp_path)
    inv_pg = "cccc7777cccc7777cccc7777cccc7777"

    # Build 25,000 unrelated entries (desktop/kernel/init.scope info timer noise) that would
    # exceed JOURNAL_MAX_LINES (10,000) if unfiltered, plus 4 W8a-relevant entries at the end.
    busy_entries: list[dict[str, Any]] = [
        {
            "__CURSOR": f"s=busy;i={i}",
            "_SYSTEMD_UNIT": "init.scope" if i % 2 == 0 else "user@1000.service",
            "_UID": "0" if i % 2 == 0 else "1000",
            "UNIT": "gs-aiserver-status.service" if i % 2 == 0 else "",
            "PRIORITY": "6",
            "MESSAGE": "Finished routine noise",
        }
        for i in range(25000)
    ]
    busy_entries.extend(
        [
            {
                "__CURSOR": "s=busy;i=25001",
                "_SYSTEMD_UNIT": "proving-ground.service",
                "_SYSTEMD_INVOCATION_ID": inv_pg,
                "_UID": "980",
                "PRIORITY": "6",
                "MESSAGE": "proving-ground-run: warning: graceful powerdown timed out after 80s",
            },
            {
                "__CURSOR": "s=busy;i=25002",
                "_SYSTEMD_UNIT": "init.scope",
                "_UID": "0",
                "UNIT": "proving-ground.service",
                "INVOCATION_ID": inv_pg,
                "MESSAGE_ID": "7ad2d189f7e94e70a38c781354912448",
                "PRIORITY": "6",
                "MESSAGE": "proving-ground.service: Deactivated successfully.",
            },
            {
                "__CURSOR": "s=busy;i=25003",
                "_SYSTEMD_UNIT": "gs-watch-pull.service",
                "_UID": "981",
                "PRIORITY": "4",
                "MESSAGE": "pull warning",
            },
            {
                "__CURSOR": "s=busy;i=25004",
                "_TRANSPORT": "kernel",
                "SYSLOG_IDENTIFIER": "systemd",
                "PRIORITY": "4",
                "MESSAGE": "unit configures an IP firewall, but the local system does not support BPF/cgroup firewalling.",
            },
        ]
    )

    seen_j_cmd: list[str] = []

    def runner(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("journalctl"):
            seen_j_cmd[:] = cmd
            matched = _eval_journalctl_filter(cmd, busy_entries)
            payload = ("\n".join(json.dumps(e) for e in matched) + "\n").encode("utf-8")
            return (0, payload, b"", False)
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", inv_pg, 1798632900, 1798632800), b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=runner, now_ts=1798632950.0) == 0
    doc = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert "+" in seen_j_cmd
    assert "_SYSTEMD_UNIT=proving-ground.service" in seen_j_cmd
    assert doc["journal"]["lines_capped"] is False
    assert doc["proving_ground"]["last_stop"] == "forced"
    assert doc["journal"]["warn_or_worse_since_last"]["gs-watch-pull.service"] == 1
    assert doc["journal"]["ip_filter_unsupported_since_boot"] == 1
    assert doc["collector_health"]["status"] == "ok"

    # W8a.1 R1-N2: busy variant proving Group 3 (7ad2d189 stop with NO warning and empty systemctl
    # timestamps -> graceful) and Group 4 (init.scope priority-4 IP-filter warning -> counted).
    inv_clean = "dddd6666dddd6666dddd6666dddd6666"
    busy_group34: list[dict[str, Any]] = [
        {
            "__CURSOR": f"s=b2;i={i}",
            "_SYSTEMD_UNIT": "init.scope",
            "_UID": "0",
            "UNIT": "gs-aiserver-status.service",
            "PRIORITY": "6",
            "MESSAGE": "Finished routine timer",
        }
        for i in range(15000)
    ] + [
        {
            "__CURSOR": "s=b2;i=15001",
            "_SYSTEMD_UNIT": "init.scope",
            "_UID": "0",
            "UNIT": "proving-ground.service",
            "INVOCATION_ID": inv_clean,
            "MESSAGE_ID": "7ad2d189f7e94e70a38c781354912448",
            "PRIORITY": "6",
            "MESSAGE": "proving-ground.service: Deactivated successfully.",
        },
        {
            "__CURSOR": "s=b2;i=15002",
            "_SYSTEMD_UNIT": "init.scope",
            "_UID": "0",
            "PRIORITY": "4",
            "MESSAGE": "proving-ground.service: unit configures an IP firewall, "
            "but the local system does not support BPF/cgroup firewalling.",
        },
    ]

    def runner_g34(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("journalctl"):
            matched = _eval_journalctl_filter(cmd, busy_group34)
            payload = ("\n".join(json.dumps(e) for e in matched) + "\n").encode("utf-8")
            return (0, payload, b"", False)
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("inactive", "success", "", 0, 0), b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=runner_g34, now_ts=1798633050.0) == 0
    doc_g34 = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc_g34["journal"]["lines_capped"] is False
    assert doc_g34["proving_ground"]["last_stop"] == "graceful"
    assert doc_g34["journal"]["ip_filter_unsupported_since_last"] == 1
    assert doc_g34["journal"]["ip_filter_unsupported_since_boot"] == 2

    # W8a.1 R1-N1: ID-less warning for run A followed by A's stop in the same window must NOT
    # pin run B's running pg_invocation as timed out.
    inv_a = "eeee1111eeee1111eeee1111eeee1111"
    inv_b = "ffff2222ffff2222ffff2222ffff2222"
    j_ab = (
        "\n".join(
            [
                json.dumps(
                    {
                        "__CURSOR": "s=ab;i=1",
                        "_SYSTEMD_UNIT": "proving-ground.service",
                        "_UID": "980",
                        "PRIORITY": "6",
                        "MESSAGE": "proving-ground-run: warning: graceful powerdown timed out after 80s",
                    }
                ),
                json.dumps(
                    {
                        "__CURSOR": "s=ab;i=2",
                        "_SYSTEMD_UNIT": "init.scope",
                        "_UID": "0",
                        "UNIT": "proving-ground.service",
                        "INVOCATION_ID": inv_a,
                        "MESSAGE_ID": "7ad2d189f7e94e70a38c781354912448",
                        "PRIORITY": "6",
                        "MESSAGE": "proving-ground.service: Deactivated successfully.",
                    }
                ),
            ]
        )
        + "\n"
    ).encode("utf-8")

    def runner_ab(cmd: list[str], timeout_s: float, max_bytes: int):
        if cmd[0].endswith("journalctl"):
            return (0, j_ab, b"", False)
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return (0, _systemctl_show_output("active", "success", inv_b, 0, 1798633100), b"", False)
        if cmd[0].endswith("ausearch"):
            return (1, b"", b"<no matches>\n", False)
        return (0, b"", b"", False)

    assert w8a_mod.run_once(**env, runner=runner_ab, now_ts=1798633110.0) == 0
    doc_ab = json.loads((env["base_dir"] / "status.json").read_text(encoding="ascii"))
    assert doc_ab["proving_ground"]["last_stop"] == "forced"
    cur_state = json.loads((env["state_dir"] / "cursors.json").read_text(encoding="ascii"))
    assert inv_b not in cur_state["pg_timeout_invocations"]

