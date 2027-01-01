"""Offline unit and integration tests for Watcher Increment W2.

Validates W2 schema parsing, freshness bounds, streaming 16 KB cap, 20 s in-process SSH timeout,
30-day history atomic writes & pruning, pull_missed detection in both gs-watch-pull and
gs-watch-liveness, compatibility with W1.1 gsmon-status/gsmon-dump output, and w2_install.sh
syntax. Touches nothing outside pytest tmp_path.
"""

from __future__ import annotations

import copy
import datetime
import importlib.util
import json
import os
import shlex
import stat
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
W1_DIR = REPO_ROOT / "nobility" / "watcher" / "w1"
W2_DIR = REPO_ROOT / "nobility" / "watcher" / "w2"


def _load_mod(name: str, path: Path):
    loader = SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


if str(W2_DIR) not in sys.path:
    sys.path.insert(0, str(W2_DIR))
import schema as schema_mod  # noqa: E402

pull_mod = _load_mod("w2_pull", W2_DIR / "gs-watch-pull")
liveness_mod = _load_mod("w2_liveness", W2_DIR / "gs-watch-liveness")
w1_status_mod = _load_mod("w1_gsmon_status_for_w2", W1_DIR / "gsmon-status")


def _sample_status(generated_at: str = "2026-12-30T12:00:00Z", *, w4: bool = False) -> dict[str, Any]:
    units = {
        k: {"active": "active", "sub": "running", "restarts": 0}
        for k in schema_mod.EXPECTED_UNIT_KEYS
    }
    for gh in ("gatehouse-home", "gatehouse-front", "gatehouse-watcher"):
        units[gh] = {"active": "not-found", "sub": "dead", "restarts": 0}
    digest = "a" * 64
    cats = (
        {k: digest for k in schema_mod.ALLOWED_HASH_CATEGORIES}
        if w4
        else {"p_egress_live": digest}
    )
    return {
        "schema_version": 1,
        "generated_at": generated_at,
        "boot_id": "550e8400-e29b-41d4-a716-446655440000",
        "uptime_s": 3600,
        "units": units,
        "gpus": [
            {
                "slot": "0c",
                "edge_c": 42,
                "junction_c": 48,
                "mem_c": 44,
                "power_w": 35,
                "sclk_mhz": 500,
                "mclk_mhz": 1000,
                "sensors_ok": True,
            },
            {
                "slot": "0f",
                "edge_c": 40,
                "junction_c": 45,
                "mem_c": 42,
                "power_w": 30,
                "sclk_mhz": 500,
                "mclk_mhz": 1000,
                "sensors_ok": True,
            },
        ],
        "cpu": {"temp_c": 45, "sensors_ok": True},
        "resources": {
            "root_used_pct": 25,
            "root_avail_mib": 120000,
            "models_used_pct": 50,
            "mem_used_pct": 30,
            "mem_avail_mib": 64000,
            "journal_mib": 120,
        },
        "drops": {
            "egress_rules_active": True,
            "egress_last_bad_at": None,
            "split_enabled": False,
            "per_account": {k: 0 for k in schema_mod.PER_ACCOUNT_KEYS},
            "drop_service": {k: 0 for k in schema_mod.DEST_CLASS_KEYS},
            "drop_other": {k: 0 for k in schema_mod.DEST_CLASS_KEYS},
            "kernel_ts_rs": 0,
            "kernel_mcast": 0,
            "forward": 0,
        },
        "kernel_errors": {"mce": 0, "aer": 0, "gpu_ring_timeout": 0, "gpu_reset": 0},
        "time_sync": {"synced": True, "offset_ms": 2},
        "tailscale": {"online": True, "key_expiry_disabled": True},
        "update": {
            "unreviewed": False,
            "active_run_started_at": None,
            "installing_since": None,
            "run_started_at": None,
            "run_finished_at": None,
            "installed_at": None,
            "last_result": None,
            "packages_count": 0,
            "reboot_or_restart_waiting": False,
            "needs_reboot": False,
            "services_waiting_count": 0,
        },
        "front_closed": False,
        "heat_guard": {
            "tripped": False,
            "trip_reason": None,
            "trip_slot": None,
            "trip_peak_c": None,
            "trip_at": None,
            "cpu_high_60s_at": None,
            "last_sample_at": None,
        },
        "hashes": {
            "generated_at": generated_at if w4 else None,
            "categories": cats,
            "perm_checks_ok": True,
        },
    }


def _to_bytes(obj: dict[str, Any]) -> bytes:
    return (json.dumps(obj, separators=(",", ":")) + "\n").encode("ascii")


def _write_config(tmp_path: Path, *, timeout_s: int = 2, threshold_s: int = 3600, w4: bool = False) -> Path:
    cfg_path = tmp_path / "config.json"
    cfg = {
        "amdserver_host": "192.0.2.10",
        "ssh_user": "gsmon",
        "ssh_port": 22,
        "ssh_key_path": str(tmp_path / "id_ed25519"),
        "known_hosts_path": str(tmp_path / "known_hosts"),
        "ssh_timeout_s": timeout_s,
        "pull_missed_threshold_s": threshold_s,
        "history_retention_days": 30,
        "w4_enabled": w4,
        "required_units": ["egress-rules", "stfront"],
    }
    cfg_path.write_text(json.dumps(cfg), encoding="ascii")
    return cfg_path


def _make_fake_ssh(tmp_path: Path, body: str) -> str:
    script = tmp_path / "fake_ssh.sh"
    script.write_text("#!/usr/bin/env bash\nset -euo pipefail\n" + body + "\n", encoding="ascii")
    script.chmod(0o755)
    return str(script)


# --- 1. Schema & W1.1 compatibility tests --------------------------------------------------------


def test_w1_gsmon_status_output_accepted_by_w2_validator(tmp_path: Path) -> None:
    """Capture realistic W1.1 gsmon-status output and verify W2 validator accepts it."""
    def fake_runner(cmd: list[str], **_kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd[0].endswith("systemctl") and "show" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "ActiveState=active\nSubState=running\nNRestarts=0\n", "")
        if cmd[0].endswith("nft"):
            nft_doc = {
                "nftables": [
                    {"metainfo": {"version": "1.0"}},
                    {"table": {"family": "inet", "name": "egress", "handle": 1}},
                    {"chain": {"family": "inet", "table": "egress", "name": "output", "hook": "output", "prio": 0}},
                    {"chain": {"family": "inet", "table": "egress", "name": "forward", "hook": "forward", "prio": 0}},
                ]
            }
            return subprocess.CompletedProcess(cmd, 0, json.dumps(nft_doc), "")
        if cmd[0].endswith("journalctl"):
            return subprocess.CompletedProcess(cmd, 0, "", "")
        if cmd[0].endswith("chronyc"):
            return subprocess.CompletedProcess(cmd, 0, "Leap status : Normal\nLast offset : +0.000123 seconds\n", "")
        if cmd[0].endswith("tailscale"):
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"BackendState": "Running", "Self": {"KeyExpiry": "0001-01-01T00:00:00Z"}}), "")
        return subprocess.CompletedProcess(cmd, 0, "", "")

    base_dir = tmp_path / "gsmon"
    (base_dir / "detail").mkdir(parents=True)
    status = w1_status_mod.build_status(
        base_dir=base_dir,
        update_dir=tmp_path / "gs-update",
        running_path=tmp_path / "gs-update.running",
        front_closed_path=tmp_path / "front-closed",
        sys_pci=tmp_path / "pci",
        sys_hwmon=tmp_path / "hwmon",
        runner=fake_runner,
        now_ts=1798632000.0,
        retry_delay_s=0.0,
    )
    raw = _to_bytes(status)
    validated = schema_mod.validate_status_bytes(raw, w4_enabled=False)
    assert validated["schema_version"] == 1
    assert set(validated["units"].keys()) == schema_mod.EXPECTED_UNIT_KEYS


def test_schema_valid_minimal_and_w4() -> None:
    s0 = _sample_status(w4=False)
    assert schema_mod.validate_status_bytes(_to_bytes(s0), w4_enabled=False)["schema_version"] == 1
    with pytest.raises(schema_mod.ValidationError) as exc:
        schema_mod.validate_status_bytes(_to_bytes(s0), w4_enabled=True)
    assert exc.value.code == "status_schema_invalid"
    assert exc.value.reason == "hashes_missing_w4_category"

    s4 = _sample_status(w4=True)
    assert schema_mod.validate_status_bytes(_to_bytes(s4), w4_enabled=True)["schema_version"] == 1


def test_schema_oversize_exact_boundary() -> None:
    # Exact 16384-byte valid JSON is accepted; 16385 bytes is rejected as status_oversize.
    base_bytes = _to_bytes(_sample_status(w4=False))
    pad_len = schema_mod.STATUS_MAX_BYTES - len(base_bytes)
    assert pad_len > 0
    exact_16384 = base_bytes[:-1] + (b" " * pad_len) + b"\n"
    assert len(exact_16384) == schema_mod.STATUS_MAX_BYTES
    assert schema_mod.validate_status_bytes(exact_16384)["schema_version"] == 1

    raw_over = exact_16384 + b" "
    assert len(raw_over) == schema_mod.STATUS_MAX_BYTES + 1
    with pytest.raises(schema_mod.ValidationError) as exc:
        schema_mod.validate_status_bytes(raw_over)
    assert exc.value.code == "status_oversize"


@pytest.mark.parametrize(
    "raw,expected_reason",
    [
        (b"", "empty_payload"),
        (b"\xff\xfe", "non_utf8"),
        (b"[]", "root_not_object"),
        (b'{"a":1,"a":2}', "duplicate_key"),
        (b'{"a":NaN}', "non_finite_number"),
        (b'{"a":Infinity}', "non_finite_number"),
        (b'{"a":1} trailing', "malformed_json"),
    ],
)
def test_strict_json_rejections(raw: bytes, expected_reason: str) -> None:
    with pytest.raises(schema_mod.ValidationError) as exc:
        schema_mod.validate_status_bytes(raw)
    assert exc.value.code == "status_schema_invalid"
    assert exc.value.reason == expected_reason


def test_schema_rejects_booleans_as_ints_and_bad_fields() -> None:
    bad_cases: list[tuple[str, Any]] = []

    s = _sample_status()
    s["schema_version"] = True
    bad_cases.append(("schema_version", s))

    s = _sample_status()
    s["uptime_s"] = True
    bad_cases.append(("uptime_s", s))

    s = _sample_status()
    s["generated_at"] = "2026-02-31T00:00:00Z"  # invalid calendar date
    bad_cases.append(("generated_at", s))

    s = _sample_status()
    s["units"]["stfront"]["restarts"] = True
    bad_cases.append(("unit_restarts_range", s))

    s = _sample_status()
    s["units"]["stfront"]["restarts"] = schema_mod.MAX_NRESTARTS + 1
    bad_cases.append(("unit_restarts_range", s))

    s = _sample_status()
    del s["units"]["gatehouse-watcher"]
    bad_cases.append(("units_keys", s))

    s = _sample_status()
    s["gpus"] = list(reversed(s["gpus"]))  # unsorted slots
    bad_cases.append(("gpu_slots_order", s))

    s = _sample_status()
    s["extra_key"] = 1
    bad_cases.append(("top_level_keys", s))

    s = _sample_status()
    s["hashes"]["categories"]["p_egress_live"] = "Z" * 64
    bad_cases.append(("hashes_digest_format", s))

    s = _sample_status()
    s["gpus"] = [dict(s["gpus"][0], slot=f"0{i}") for i in range(5)]
    bad_cases.append(("gpus_list", s))

    s = _sample_status()
    s["hashes"]["categories"]["p_unknown_cat"] = "a" * 64
    bad_cases.append(("hashes_unknown_category", s))

    s = _sample_status()
    s["hashes"]["categories"]["p_units"] = "a" * 64  # extra cat before W4
    bad_cases.append(("hashes_unexpected_pre_w4_category", s))

    # N1: bounded integers reject huge values
    s = _sample_status()
    s["uptime_s"] = 10**20
    bad_cases.append(("uptime_s", s))

    s = _sample_status()
    s["cpu"]["temp_c"] = 999999
    bad_cases.append(("cpu_fields", s))

    s = _sample_status()
    s["drops"]["forward"] = 1 << 64
    bad_cases.append(("drops_counter_val", s))

    for expected_reason, payload in bad_cases:
        with pytest.raises(schema_mod.ValidationError) as exc:
            schema_mod.validate_status_bytes(_to_bytes(payload))
        assert exc.value.code == "status_schema_invalid"
        assert exc.value.reason == expected_reason


def test_freshness_boundaries() -> None:
    gen = "2026-12-30T12:00:00Z"
    s = _sample_status(generated_at=gen)
    base = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.UTC)

    assert schema_mod.check_freshness(s, now=base + datetime.timedelta(seconds=900)) == 900
    assert schema_mod.check_freshness(s, now=base - datetime.timedelta(seconds=60)) == -60

    with pytest.raises(schema_mod.ValidationError) as exc_old:
        schema_mod.check_freshness(s, now=base + datetime.timedelta(seconds=900, microseconds=500000))
    assert exc_old.value.code == "status_stale"
    assert exc_old.value.reason == "too_old"

    with pytest.raises(schema_mod.ValidationError) as exc_fut:
        schema_mod.check_freshness(s, now=base - datetime.timedelta(seconds=60, microseconds=500000))
    assert exc_fut.value.code == "status_stale"
    assert exc_fut.value.reason == "future_skew"


# --- 2. Pull execution, streaming cap, timeout, history, liveness tests --------------------------


def test_pull_cycle_ok_history_and_30d_pruning(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    now = datetime.datetime(2026, 12, 30, 12, 5, 0, tzinfo=datetime.UTC)
    payload_file = tmp_path / "payload.json"
    payload_file.write_bytes(_to_bytes(_sample_status("2026-12-30T12:00:00Z")))
    fake_ssh = _make_fake_ssh(tmp_path, f"cat {payload_file}")
    cfg_path = _write_config(tmp_path)
    data_dir = tmp_path / "data"
    hist_dir = data_dir / "history"
    hist_dir.mkdir(parents=True)

    # Plant one 31-day-old file (should prune), one 5-day-old file (keep), and one unrelated file (keep).
    old_snap = hist_dir / "20261128T000000Z.json"
    recent_snap = hist_dir / "20261225T000000Z.json"
    other_file = hist_dir / "keep_me.txt"
    old_snap.write_text("{}\n", encoding="ascii")
    recent_snap.write_text("{}\n", encoding="ascii")
    other_file.write_text("x\n", encoding="ascii")

    # Plant a leftover temp file to verify random-suffix atomic writes never fail on it.
    (data_dir / ".pull_state.json.tmp").write_text("stale", encoding="ascii")

    rc = pull_mod.run_pull_cycle(
        config_path=cfg_path,
        data_dir=data_dir,
        ssh_bin=fake_ssh,
        now=now,
        require_root_config=False,
    )
    assert rc == 0
    err = capsys.readouterr().err
    assert "EVENT=pull_ok" in err
    assert "status_age_s=300" in err
    assert "history_pruned=1" in err

    assert not old_snap.exists()
    assert recent_snap.exists()
    assert other_file.exists()

    new_snap = hist_dir / "20261230T120500Z.json"
    assert new_snap.exists()
    assert stat.S_IMODE(new_snap.stat().st_mode) == 0o600

    state = json.loads((data_dir / "pull_state.json").read_text(encoding="ascii"))
    assert state["last_accepted_pull_at"] == "2026-12-30T12:05:00Z"
    assert state["last_result"] == "ok"
    assert state["pull_missed_open"] is False


def test_pull_cycle_streaming_oversize_aborts_without_leaking_stderr(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_ssh = _make_fake_ssh(
        tmp_path,
        "echo 'SECRET_INJECTION_PROMPT_FROM_REMOTE' >&2\n"
        "python3 -c 'import sys; sys.stdout.buffer.write(b\"A\" * 100000)'",
    )
    cfg_path = _write_config(tmp_path)
    data_dir = tmp_path / "data"
    now = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.UTC)

    rc = pull_mod.run_pull_cycle(
        config_path=cfg_path,
        data_dir=data_dir,
        ssh_bin=fake_ssh,
        now=now,
        require_root_config=False,
    )
    assert rc == 1
    err = capsys.readouterr().err
    assert "ALERT: status_oversize reason=stream_exceeded_cap" in err
    assert "SECRET_INJECTION_PROMPT_FROM_REMOTE" not in err
    state = json.loads((data_dir / "pull_state.json").read_text(encoding="ascii"))
    assert state["last_result"] == "status_oversize"


def test_build_ssh_argv_hardening_and_fixed_command(tmp_path: Path) -> None:
    cfg = pull_mod.load_config(_write_config(tmp_path, timeout_s=20), require_root_owner=False)
    argv = pull_mod.build_ssh_argv(cfg)
    assert argv[0] == "/usr/bin/ssh"
    assert argv[1:3] == ["-F", "/dev/null"]
    assert "BatchMode=yes" in argv
    assert "IdentitiesOnly=yes" in argv
    assert "ConnectTimeout=10" in argv
    assert "StrictHostKeyChecking=yes" in argv
    assert f"UserKnownHostsFile={cfg['known_hosts_path']}" in argv
    assert "GlobalKnownHostsFile=/dev/null" in argv
    assert "ControlMaster=no" in argv
    assert "ControlPath=none" in argv
    assert "ForwardAgent=no" in argv
    assert "ForwardX11=no" in argv
    assert "RequestTTY=no" in argv
    assert "ClearAllForwardings=yes" in argv
    assert argv[-3:] == ["--", "gsmon@192.0.2.10", "status"]


def test_pull_cycle_ssh_nonzero_and_empty_output(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg_path = _write_config(tmp_path)
    data_dir = tmp_path / "data"
    now = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.UTC)

    fake_fail = _make_fake_ssh(tmp_path, "exit 255")
    assert pull_mod.run_pull_cycle(
        config_path=cfg_path, data_dir=data_dir, ssh_bin=fake_fail, now=now, require_root_config=False
    ) == 1
    assert "ALERT: ssh_failed reason=nonzero_exit" in capsys.readouterr().err

    fake_empty = _make_fake_ssh(tmp_path, "true")
    assert pull_mod.run_pull_cycle(
        config_path=cfg_path, data_dir=data_dir, ssh_bin=fake_empty, now=now, require_root_config=False
    ) == 1
    assert "ALERT: status_schema_invalid reason=empty_payload" in capsys.readouterr().err


def test_load_config_negative_cases(tmp_path: Path) -> None:
    base = json.loads(_write_config(tmp_path, timeout_s=20).read_text(encoding="ascii"))

    # NaN in config returns config_invalid (N1)
    bad_nan = tmp_path / "nan.json"
    bad_nan.write_text('{"a": NaN}', encoding="ascii")
    with pytest.raises(schema_mod.ValidationError) as exc:
        pull_mod.load_config(bad_nan, require_root_owner=False)
    assert exc.value.code == "config_invalid"

    for key, val, expected_reason in [
        ("amdserver_host", "-oProxyCommand=id", "amdserver_host"),
        ("ssh_user", "root", "ssh_user"),
        ("ssh_timeout_s", 21, "ssh_timeout_s"),
        ("required_units", ["nonexistent-unit"], "required_units"),
    ]:
        mut = copy.deepcopy(base)
        mut[key] = val
        p = tmp_path / f"cfg_{key}.json"
        p.write_text(json.dumps(mut), encoding="ascii")
        with pytest.raises(schema_mod.ValidationError) as exc:
            pull_mod.load_config(p, require_root_owner=False)
        assert exc.value.code == "config_invalid"
        assert exc.value.reason == expected_reason


def test_liveness_alerts_when_pull_state_missing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg_path = _write_config(tmp_path)
    data_dir = tmp_path / "empty_data"
    data_dir.mkdir()
    rc = liveness_mod.run_liveness_check(
        config_path=cfg_path,
        data_dir=data_dir,
        now=datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.UTC),
        require_root_config=False,
    )
    assert rc == 1
    assert "ALERT: pull_state_missing" in capsys.readouterr().err


def test_pull_cycle_in_process_ssh_timeout(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """W-C3: A pull that hangs after SSH login times out in-process and still writes pull_state."""
    fake_ssh = _make_fake_ssh(tmp_path, "sleep 10")
    cfg_path = _write_config(tmp_path, timeout_s=1)
    data_dir = tmp_path / "data"
    now = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.UTC)

    rc = pull_mod.run_pull_cycle(
        config_path=cfg_path,
        data_dir=data_dir,
        ssh_bin=fake_ssh,
        now=now,
        require_root_config=False,
    )
    assert rc == 1
    err = capsys.readouterr().err
    assert "ALERT: ssh_timeout" in err
    state = json.loads((data_dir / "pull_state.json").read_text(encoding="ascii"))
    assert state["last_result"] == "ssh_timeout"


def test_pull_missed_via_liveness_when_pull_stopped(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """W-C3: gs-watch-liveness detects pull_missed >= 60 min even when pull job is stopped."""
    cfg_path = _write_config(tmp_path, threshold_s=3600)
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    (data_dir / "pull_state.json").write_text(
        json.dumps(
            {
                "first_started_at": "2026-12-30T10:00:00Z",
                "last_accepted_pull_at": "2026-12-30T10:30:00Z",
                "last_pull_attempt_at": "2026-12-30T10:30:00Z",
                "last_result": "ok",
                "pull_missed_open": False,
            }
        ),
        encoding="ascii",
    )

    # 59 min later -> still OK
    rc_ok = liveness_mod.run_liveness_check(
        config_path=cfg_path,
        data_dir=data_dir,
        now=datetime.datetime(2026, 12, 30, 11, 29, 0, tzinfo=datetime.UTC),
        require_root_config=False,
    )
    assert rc_ok == 0
    assert "EVENT=liveness_ok" in capsys.readouterr().err

    # 65 min later -> ALERT: pull_missed
    rc_miss = liveness_mod.run_liveness_check(
        config_path=cfg_path,
        data_dir=data_dir,
        now=datetime.datetime(2026, 12, 30, 11, 35, 0, tzinfo=datetime.UTC),
        require_root_config=False,
    )
    assert rc_miss == 1
    assert "ALERT: pull_missed age_min=65" in capsys.readouterr().err
    # Liveness must never create latches.json or state.json.
    assert not (data_dir / "latches.json").exists()
    assert not (data_dir / "state.json").exists()


def test_w2_install_script_bash_syntax() -> None:
    proc = subprocess.run(
        ["bash", "-n", str(W2_DIR / "w2_install.sh")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr


def test_pull_spawn_oserror_and_future_skew_and_tmp_prune(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """S5 (spawn OSError), N2 (future pull_state skew), N6 (stale .tmp pruning)."""
    cfg_path = _write_config(tmp_path)
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    now = datetime.datetime(2026, 12, 30, 12, 0, 0, tzinfo=datetime.UTC)

    # S5: missing ssh binary maps OSError -> ssh_failed reason=spawn_error and updates pull_state.json
    rc = pull_mod.run_pull_cycle(
        config_path=cfg_path,
        data_dir=data_dir,
        ssh_bin=str(tmp_path / "nonexistent_ssh"),
        now=now,
        require_root_config=False,
    )
    assert rc == 1
    assert "ALERT: ssh_failed reason=spawn_error" in capsys.readouterr().err
    state = json.loads((data_dir / "pull_state.json").read_text(encoding="ascii"))
    assert state["last_result"] == "ssh_failed"
    assert state["last_reason"] == "spawn_error"

    # N2: reference timestamp > 60s in future alerts pull_state_future_skew in liveness
    (data_dir / "pull_state.json").write_text(
        json.dumps({"last_accepted_pull_at": "2026-12-30T12:05:00Z"}),
        encoding="ascii",
    )
    rc_skew = liveness_mod.run_liveness_check(
        config_path=cfg_path, data_dir=data_dir, now=now, require_root_config=False
    )
    assert rc_skew == 1
    assert "ALERT: pull_state_future_skew" in capsys.readouterr().err

    # N6: prune_stale_tmps removes old random-suffix .tmp files only
    old_tmp = data_dir / ".pull_state.json.0123456789abcdef.tmp"
    fresh_tmp = data_dir / ".pull_state.json.fedcba9876543210.tmp"
    old_tmp.write_text("x", encoding="ascii")
    fresh_tmp.write_text("x", encoding="ascii")
    old_mtime = now.timestamp() - 7200
    os.utime(old_tmp, (old_mtime, old_mtime))
    os.utime(fresh_tmp, (now.timestamp(), now.timestamp()))
    assert pull_mod.prune_stale_tmps(data_dir, now_ts=now.timestamp()) == 1
    assert not old_tmp.exists()
    assert fresh_tmp.exists()


def test_w2_installer_symlink_guard_hostkey_config_preserve_and_rollback(tmp_path: Path) -> None:
    """B1 (planted symlinks), S2 (hostkey pre-check & per-run rollback), S3 (preserve config)."""
    state_root = tmp_path / "var_lib_gs_watch"
    ssh_dir = state_root / "ssh"
    data_dir = state_root / "data"
    etc_dir = tmp_path / "etc_gs_watch"
    sbin_dir = tmp_path / "sbin"
    lib_dir = tmp_path / "lib_gs_watch"
    unit_dir = tmp_path / "systemd"
    backup_root = tmp_path / "backup"
    for d in (ssh_dir, data_dir, etc_dir, sbin_dir, lib_dir, unit_dir):
        d.mkdir(parents=True)

    env = dict(os.environ)
    env.update(
        {
            "W2_STATE_ROOT": str(state_root),
            "W2_ETC_DIR": str(etc_dir),
            "W2_SBIN_DIR": str(sbin_dir),
            "W2_LIB_DIR": str(lib_dir),
            "W2_UNIT_DIR": str(unit_dir),
            "W2_BACKUP_ROOT": str(backup_root),
        }
    )

    def run_fn(cmd: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        run_env = dict(env)
        if extra_env:
            run_env.update(extra_env)
        return subprocess.run(
            ["bash", "-c", f'source "{W2_DIR}/w2_install.sh"; {cmd}'],
            env=run_env,
            capture_output=True,
            text=True,
            check=False,
        )

    # S5: executing w2_install.sh directly ignores W2_TEST_LIB and requires root (skip if pytest runs as root)
    if os.geteuid() != 0:
        direct = subprocess.run(
            ["bash", str(W2_DIR / "w2_install.sh"), "check"],
            env={**env, "W2_TEST_LIB": "1"},
            capture_output=True,
            text=True,
            check=False,
        )
        assert direct.returncode == 1
        assert "run as root" in direct.stderr

    # N2: scoped IPv6 rejected by validate_ip
    assert run_fn('validate_ip "fe80::1%eth0"').returncode != 0
    assert run_fn('validate_ip "192.0.2.10"').returncode == 0

    # B1: planted symlink at data/history is rejected
    (data_dir / "history").symlink_to("/etc")
    r1 = run_fn("check_no_symlinks")
    assert r1.returncode != 0
    assert "symlink detected" in r1.stderr
    (data_dir / "history").unlink()

    # B1: planted symlink at ssh/id_ed25519.pub is rejected
    (ssh_dir / "id_ed25519.pub").symlink_to("/etc/shadow")
    r2 = run_fn("check_no_symlinks")
    assert r2.returncode != 0
    assert "symlink detected" in r2.stderr
    (ssh_dir / "id_ed25519.pub").unlink()

    assert run_fn("check_no_symlinks").returncode == 0

    # S1 (R4): read_and_validate_pubkey (shared helper) rejects symlink, multi-line & ANSI escapes
    pub = ssh_dir / "id_ed25519.pub"
    pub.write_text("ssh-ed25519 " + ("A" * 68) + " gs-watch@aiserver\n", encoding="ascii")
    r_pub_ok = run_fn(f'read_and_validate_pubkey "{pub}" 0')
    assert r_pub_ok.returncode == 0
    assert r_pub_ok.stdout.strip().startswith("ssh-ed25519 ")

    pub.write_text("ssh-ed25519 " + ("A" * 68) + " \x1b[31mpwn\n", encoding="ascii")
    assert run_fn(f'read_and_validate_pubkey "{pub}" 0').returncode != 0

    pub.write_text(
        "ssh-ed25519 " + ("A" * 68) + " one\nssh-ed25519 " + ("B" * 68) + " two\n",
        encoding="ascii",
    )
    assert run_fn(f'read_and_validate_pubkey "{pub}" 0').returncode != 0
    pub.unlink()
    pub.symlink_to("/etc/passwd")
    assert run_fn(f'read_and_validate_pubkey "{pub}" 0').returncode != 0
    pub.unlink()

    # S1 (R3) & N5 (R4): check_journal_lines rejects spawn_error, pull_state_missing, config_invalid, write errors
    assert run_fn('check_journal_lines pull "EVENT=pull_ok bytes=100 status_age_s=5 history_pruned=0"').returncode == 0
    assert run_fn('check_journal_lines pull "ALERT: ssh_failed reason=nonzero_exit"').returncode == 0
    assert run_fn('check_journal_lines pull "ALERT: ssh_timeout reason=in_process_timeout"').returncode == 0
    assert run_fn('check_journal_lines pull "ALERT: ssh_failed reason=spawn_error"').returncode != 0
    assert run_fn('check_journal_lines pull "ALERT: config_invalid reason=config_keys"').returncode != 0
    assert run_fn('check_journal_lines pull "ALERT: pull_state_write_failed\nALERT: ssh_failed reason=nonzero_exit"').returncode != 0
    assert run_fn('check_journal_lines pull "ALERT: history_write_failed\nEVENT=pull_ok bytes=100"').returncode != 0
    assert run_fn('check_journal_lines pull "ALERT: history_dir_error\nALERT: ssh_failed reason=nonzero_exit"').returncode != 0
    assert run_fn('check_journal_lines liveness "EVENT=liveness_ok"').returncode == 0
    assert run_fn('check_journal_lines liveness "ALERT: pull_missed age_min=65"').returncode == 0
    assert run_fn('check_journal_lines liveness "ALERT: pull_state_missing"').returncode != 0
    assert run_fn('check_journal_lines liveness "ALERT: config_invalid reason=io_error"').returncode != 0

    # S2: invalid hostkey file rejected before any mutation; valid returns normalized line (N1)
    bad_hk = tmp_path / "bad_hk.pub"
    bad_hk.write_text("192.0.2.99 ssh-ed25519 AAAA\n", encoding="ascii")
    assert run_fn(f'validate_hostkey_file 192.0.2.10 "{bad_hk}"').returncode != 0

    good_hk = tmp_path / "good_hk.pub"
    good_hk.write_text("192.0.2.10 ssh-ed25519 " + ("A" * 64) + " comment\n", encoding="ascii")
    r_hk = run_fn(f'validate_hostkey_file 192.0.2.10 "{good_hk}"')
    assert r_hk.returncode == 0
    assert r_hk.stdout.strip() == "192.0.2.10 ssh-ed25519 " + ("A" * 64)

    # S4 (R3) & N3/N5 (R4): failed first install (unit_*.absent in last-apply) disables timers during do_rollback
    fake_sc_log = tmp_path / "systemctl.log"
    fake_sc = tmp_path / "fake_systemctl.sh"
    fake_sc.write_text(
        f"#!/usr/bin/env bash\n"
        f"echo \"$*\" >> \"{fake_sc_log}\"\n"
        f"if [[ \"$1\" == \"is-active\" || \"$1\" == \"is-enabled\" ]]; then exit 3; fi\n"
        f"exit 0\n",
        encoding="ascii",
    )
    fake_sc.chmod(0o755)
    # Snapshot empty pre-install state into RUN_BACKUP_DIR (creates .absent markers)
    snap_absent = (
        'for s in "${LIB_FILES[@]}"; do f="${s%%:*}"; backup_into_dir "$RUN_BACKUP_DIR" "${LIB_DIR}/${f}" "lib_${f}" 1; done; '
        'for s in "${SBIN_FILES[@]}"; do f="${s%%:*}"; backup_into_dir "$RUN_BACKUP_DIR" "${SBIN_DIR}/${f}" "sbin_${f}" 1; done; '
        'for f in "${LEGACY_LIB_PROGS[@]}"; do backup_into_dir "$RUN_BACKUP_DIR" "${LIB_DIR}/${f}" "legacy_${f}" 1; done; '
        'for u in "${UNIT_FILES[@]}"; do backup_into_dir "$RUN_BACKUP_DIR" "${UNIT_DIR}/${u}" "unit_${u}" 1; done; '
        'backup_into_dir "$RUN_BACKUP_DIR" "${ETC_DIR}/config.json" "etc_config.json" 1; '
        'backup_into_dir "$RUN_BACKUP_DIR" "${ETC_DIR}/known_hosts" "etc_known_hosts" 1'
    )
    assert run_fn(snap_absent).returncode == 0
    (unit_dir / "gs-watch-pull.timer").write_text("[Timer]\n", encoding="ascii")
    (sbin_dir / "gs-watch-pull").write_text("# new\n", encoding="ascii")
    r_rb = run_fn('do_rollback "$RUN_BACKUP_DIR"', {"W2_SYSTEMCTL_BIN": str(fake_sc)})
    assert r_rb.returncode == 0, r_rb.stderr
    sc_calls = fake_sc_log.read_text(encoding="ascii")
    assert "disable --now gs-watch-pull.timer" in sc_calls
    assert "disable --now gs-watch-liveness.timer" in sc_calls
    assert not (unit_dir / "gs-watch-pull.timer").exists()
    assert not (sbin_dir / "gs-watch-pull").exists()

    # N5 (R4): do_rollback fails loudly if a timer remains active after disable --now
    fake_sc_stuck = tmp_path / "fake_systemctl_stuck.sh"
    fake_sc_stuck.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="ascii")
    fake_sc_stuck.chmod(0o755)
    r_rb_stuck = run_fn('do_rollback "$RUN_BACKUP_DIR"', {"W2_SYSTEMCTL_BIN": str(fake_sc_stuck)})
    assert r_rb_stuck.returncode != 0
    assert "still active" in r_rb_stuck.stderr

    # S3: write_config_file preserves existing w4_enabled=true and custom required_units on re-apply
    cfg_file = etc_dir / "config.json"
    cfg_file.write_text(
        json.dumps({"amdserver_host": "192.0.2.1", "w4_enabled": True, "required_units": ["stfront"]}),
        encoding="ascii",
    )
    r_cfg = run_fn(f'write_config_file 192.0.2.20 "{cfg_file}" gs-watch 0 0')
    assert r_cfg.returncode == 0, r_cfg.stderr
    updated = json.loads(cfg_file.read_text(encoding="ascii"))
    assert updated["amdserver_host"] == "192.0.2.20"
    assert updated["w4_enabled"] is True
    assert updated["required_units"] == ["stfront"]

    # S2 & W2.1: per-run backup/restore restores previous working version (including legacy LIB_DIR migration)
    lib_dir.mkdir(exist_ok=True)
    (lib_dir / "schema.py").write_text("# v1\n", encoding="ascii")
    (lib_dir / "gs-watch-pull").write_text("# legacy v1\n", encoding="ascii")
    (lib_dir / "gs-watch-liveness").write_text("# legacy v1\n", encoding="ascii")
    (etc_dir / "known_hosts").write_text("192.0.2.10 ssh-ed25519 " + ("A" * 64) + "\n", encoding="ascii")
    for u in ("gs-watch-pull.service", "gs-watch-pull.timer", "gs-watch-liveness.service", "gs-watch-liveness.timer"):
        (unit_dir / u).write_text("[Unit]\n", encoding="ascii")

    assert run_fn(snap_absent).returncode == 0
    # Simulate W2.1 apply: install to sbin_dir, update schema.py, remove legacy lib_dir binaries
    (lib_dir / "schema.py").write_text("# broken v2\n", encoding="ascii")
    (sbin_dir / "gs-watch-pull").write_text("# v2\n", encoding="ascii")
    (sbin_dir / "gs-watch-liveness").write_text("# v2\n", encoding="ascii")
    (lib_dir / "gs-watch-pull").unlink()
    (lib_dir / "gs-watch-liveness").unlink()

    # N5 (R4): failed re-apply (no .absent markers for timers) restores previous files & leaves timers alone
    fake_sc_log.write_text("", encoding="ascii")
    r_rb_reapply = run_fn('do_rollback "$RUN_BACKUP_DIR"', {"W2_SYSTEMCTL_BIN": str(fake_sc)})
    assert r_rb_reapply.returncode == 0, r_rb_reapply.stderr
    assert "disable --now" not in fake_sc_log.read_text(encoding="ascii")
    assert (lib_dir / "schema.py").read_text(encoding="ascii") == "# v1\n"
    assert (lib_dir / "gs-watch-pull").read_text(encoding="ascii") == "# legacy v1\n"
    assert (lib_dir / "gs-watch-liveness").read_text(encoding="ascii") == "# legacy v1\n"
    assert not (sbin_dir / "gs-watch-pull").exists()
    assert not (sbin_dir / "gs-watch-liveness").exists()

    # W2.1: rollback against a pre-W2.1 initial/ backup (code_*.absent only, no sbin_*/lib_*/legacy_*)
    init_dir = backup_root / "initial"
    init_dir.mkdir(parents=True, exist_ok=True)
    for tag in (
        "code_schema.py",
        "code_gs-watch-pull",
        "code_gs-watch-liveness",
        "unit_gs-watch-pull.service",
        "unit_gs-watch-pull.timer",
        "unit_gs-watch-liveness.service",
        "unit_gs-watch-liveness.timer",
        "etc_config.json",
        "etc_known_hosts",
    ):
        (init_dir / f"{tag}.absent").write_text("", encoding="ascii")
    # W2.1 (R2/R3 Note 3): mixed state — pre-W2.1 initial/ has code_*.absent while legacy files exist on disk;
    # snapshot_w2_files runs BEFORE installing to sbin_dir and must NOT override code_*.absent with legacy_*/lib_*.
    (lib_dir / "gs-watch-pull").write_text("# leftover legacy\n", encoding="ascii")
    (lib_dir / "schema.py").write_text("# leftover schema\n", encoding="ascii")
    assert run_fn("snapshot_w2_files").returncode == 0
    assert not (init_dir / "legacy_gs-watch-pull").exists()
    assert not (init_dir / "lib_schema.py").exists()
    assert (init_dir / "sbin_gs-watch-pull.absent").exists()
    (sbin_dir / "gs-watch-pull").write_text("# v2.1\n", encoding="ascii")
    (sbin_dir / "gs-watch-liveness").write_text("# v2.1\n", encoding="ascii")
    r_rb_init = run_fn('do_rollback "$INITIAL_BACKUP_DIR"', {"W2_SYSTEMCTL_BIN": str(fake_sc)})
    assert r_rb_init.returncode == 0, r_rb_init.stderr
    assert not (sbin_dir / "gs-watch-pull").exists()
    assert not (sbin_dir / "gs-watch-liveness").exists()
    assert not (lib_dir / "schema.py").exists()
    assert not (lib_dir / "gs-watch-pull").exists()
    assert not (lib_dir / "gs-watch-liveness").exists()


# --- 3. W2.1 SELinux layout, fixed import path, and check helper tests ---------------------------


def test_w2_1_fixed_schema_import_path_and_unit_paths(tmp_path: Path) -> None:
    """W2.1 (B1): executables in /usr/local/sbin (incl. Fedora sbin->bin symlink) import from /usr/local/lib/gs-watch."""
    assert pull_mod._resolve_schema_dir(Path("/usr/local/sbin")) == Path("/usr/local/lib/gs-watch")
    assert pull_mod._resolve_schema_dir(W2_DIR) == W2_DIR
    assert liveness_mod._resolve_schema_dir(Path("/usr/local/sbin")) == Path("/usr/local/lib/gs-watch")
    assert liveness_mod._resolve_schema_dir(W2_DIR) == W2_DIR

    # B1: Fedora 42+ /usr/local/sbin -> bin symlink: Path(__file__).resolve().parent is .../bin
    fake_bin = tmp_path / "local" / "bin"
    fake_bin.mkdir(parents=True)
    fake_sbin = tmp_path / "local" / "sbin"
    fake_sbin.symlink_to("bin")
    fake_prog = fake_sbin / "gs-watch-pull"
    fake_prog.write_text("#!/usr/bin/python3 -IB\n", encoding="ascii")
    resolved_parent = fake_prog.resolve().parent
    assert resolved_parent == fake_bin.resolve()
    assert pull_mod._resolve_schema_dir(resolved_parent, fake_sbin) == Path("/usr/local/lib/gs-watch")
    assert liveness_mod._resolve_schema_dir(resolved_parent, fake_sbin) == Path("/usr/local/lib/gs-watch")

    # S1: read_selinux_domain parses /proc/self/attr/current (with trailing NUL) and fails closed
    attr_ok = tmp_path / "attr_ok"
    attr_ok.write_bytes(b"system_u:system_r:unconfined_service_t:s0\x00")
    assert pull_mod.read_selinux_domain(attr_ok) == "unconfined_service_t"
    attr_init = tmp_path / "attr_init"
    attr_init.write_bytes(b"system_u:system_r:init_t:s0\x00")
    assert pull_mod.read_selinux_domain(attr_init) == "init_t"
    assert pull_mod.read_selinux_domain(tmp_path / "missing_attr") == "unknown"


def test_w2_1_main_emits_selinux_domain(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """R3 Note 3: both gs-watch-pull.main() and gs-watch-liveness.main() emit SELINUX_DOMAIN=."""
    monkeypatch.setattr(pull_mod, "read_selinux_domain", lambda: "unconfined_service_t")
    monkeypatch.setattr(pull_mod, "run_pull_cycle", lambda: 0)
    assert pull_mod.main([]) == 0
    assert "SELINUX_DOMAIN=unconfined_service_t" in capsys.readouterr().err

    monkeypatch.setattr(liveness_mod, "_load_pull_module", lambda: pull_mod)
    monkeypatch.setattr(liveness_mod, "run_liveness_check", lambda: 0)
    monkeypatch.setattr(sys, "argv", ["gs-watch-liveness"])
    assert liveness_mod.main() == 0
    assert "SELINUX_DOMAIN=unconfined_service_t" in capsys.readouterr().err


def test_w2_1_unit_paths() -> None:
    """W2.1: systemd unit files point ExecStart and ReadOnlyPaths to /usr/local/sbin and /usr/local/lib/gs-watch."""

    pull_unit = (W2_DIR / "gs-watch-pull.service").read_text(encoding="ascii")
    assert "ExecStart=/usr/local/sbin/gs-watch-pull\n" in pull_unit
    assert "/usr/local/lib/gs-watch" in pull_unit
    assert "/usr/local/sbin/gs-watch-pull" in pull_unit

    live_unit = (W2_DIR / "gs-watch-liveness.service").read_text(encoding="ascii")
    assert "ExecStart=/usr/local/sbin/gs-watch-liveness\n" in live_unit
    assert "/usr/local/lib/gs-watch" in live_unit
    assert "/usr/local/sbin/gs-watch-liveness" in live_unit
    assert "/usr/local/sbin/gs-watch-pull" in live_unit


def test_w2_1_selinux_label_domain_and_avc_check_helpers(tmp_path: Path) -> None:
    """W2.1: check_bin_label, check_selinux_domain (init_t fails), count_avc_lines, format_avc_summary."""
    prog = tmp_path / "gs-watch-pull"
    prog.write_text("#!/usr/bin/python3 -IB\n", encoding="ascii")
    sym = tmp_path / "gs-watch-sym"
    sym.symlink_to(prog)

    def run_fn(cmd: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", "-c", f'source "{W2_DIR}/w2_install.sh"; {cmd}'],
            capture_output=True,
            text=True,
            check=False,
        )

    # check_bin_label
    r_ok = run_fn(f'check_bin_label "{prog}" "system_u:object_r:bin_t:s0"')
    assert r_ok.returncode == 0, r_ok.stderr
    assert "OK:" in r_ok.stdout

    r_lib = run_fn(f'check_bin_label "{prog}" "system_u:object_r:lib_t:s0"')
    assert r_lib.returncode != 0
    assert "expected bin_t" in r_lib.stderr

    r_usr = run_fn(f'check_bin_label "{prog}" "system_u:object_r:usr_t:s0"')
    assert r_usr.returncode != 0

    r_sym = run_fn(f'check_bin_label "{sym}" "system_u:object_r:bin_t:s0"')
    assert r_sym.returncode != 0

    # check_selinux_domain (S1): post-exec SELINUX_DOMAIN=<type> line in unit journal
    good_jout = "SELINUX_DOMAIN=unconfined_service_t\nEVENT=pull_ok bytes=100 status_age_s=5 history_pruned=0\n"
    r_dom_ok = run_fn(f"check_selinux_domain gs-watch-pull.service {shlex.quote(good_jout)}")
    assert r_dom_ok.returncode == 0, r_dom_ok.stderr
    assert "domain=unconfined_service_t" in r_dom_ok.stdout

    # check_selinux_domain: unit ran in init_t -> MUST FAIL
    init_t_jout = "SELINUX_DOMAIN=init_t\nALERT: ssh_failed reason=spawn_error\n"
    r_dom_init = run_fn(f"check_selinux_domain gs-watch-pull.service {shlex.quote(init_t_jout)}")
    assert r_dom_init.returncode != 0
    assert "init_t" in r_dom_init.stderr

    # check_selinux_domain: unexpected domain or unknown -> FAIL
    other_dom_jout = "SELINUX_DOMAIN=unconfined_t\nEVENT=liveness_ok\n"
    r_dom_other = run_fn(f"check_selinux_domain gs-watch-liveness.service {shlex.quote(other_dom_jout)}")
    assert r_dom_other.returncode != 0
    assert "expected unconfined_service_t" in r_dom_other.stderr
    assert run_fn('check_selinux_domain gs-watch-liveness.service "SELINUX_DOMAIN=unknown"').returncode != 0

    # check_selinux_domain: missing SELINUX_DOMAIN line -> FAIL
    assert run_fn('check_selinux_domain gs-watch-liveness.service "EVENT=liveness_ok"').returncode != 0
    assert run_fn('check_selinux_domain gs-watch-liveness.service ""').returncode != 0

    # count_avc_lines & format_avc_summary
    r_zero = run_fn('count_avc_lines "<no matches>"')
    assert r_zero.returncode == 0 and r_zero.stdout.strip() == "0"

    sample_avc = (
        "----\n"
        "type=PROCTITLE msg=audit(1:1): proctitle=foo\n"
        "type=AVC msg=audit(1:1): avc:  denied  { execute } for  pid=1 comm=\"gs-watch-pull\" "
        "scontext=system_u:system_r:init_t:s0 tcontext=system_u:object_r:ssh_exec_t:s0\n"
        "----\n"
        "type=USER_AVC msg=audit(1:2): pid=1 uid=0 auid=4294967295\n"
    )
    r_two = run_fn(f"count_avc_lines {shlex.quote(sample_avc)}")
    assert r_two.returncode == 0 and r_two.stdout.strip() == "2"
    r_sum = run_fn(f"format_avc_summary {shlex.quote(sample_avc)}")
    assert r_sum.returncode == 0
    assert 'comm="gs-watch-pull"' in r_sum.stdout
    assert "scontext=system_u:system_r:init_t:s0" in r_sum.stdout
    assert "tcontext=system_u:object_r:ssh_exec_t:s0" in r_sum.stdout

