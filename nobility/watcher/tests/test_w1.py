"""Offline pytest suite for Watcher Increment W1.1 (gsmon-dump, gsmon-status, w1_build.sh).

Run with:
  /home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest nobility/watcher/tests/test_w1.py

Uses synthetic inputs only: never reads real chats, logs, or journal lines.
"""

from __future__ import annotations

import hashlib
import importlib.machinery
import importlib.util
import io
import json
import os
import pwd
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

W1_DIR = Path(__file__).resolve().parent.parent / "w1"
GSMON_DUMP_PATH = W1_DIR / "gsmon-dump"
GSMON_STATUS_PATH = W1_DIR / "gsmon-status"
W1_BUILD_SH = W1_DIR / "w1_build.sh"


def _load_script(name: str, path: Path) -> ModuleType:
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


dump_mod = _load_script("gsmon_dump", GSMON_DUMP_PATH)
status_mod = _load_script("gsmon_status", GSMON_STATUS_PATH)


def _sample_nft_json(
    *,
    packets: int = 0,
    handle_offset: int = 0,
    tailscaled_elems: list[str] | None = None,
    include_forward_hook: bool = True,
    with_named_counters: bool = False,
) -> str:
    nftables: list[dict] = [
        {"metainfo": {"version": "1.1.1", "json_schema_version": 1}},
        {"table": {"family": "inet", "name": "egress", "handle": 1 + handle_offset}},
        {
            "set": {
                "family": "inet",
                "name": "tailscaled_cg",
                "table": "egress",
                "type": "cgroupsv2",
                "handle": 2 + handle_offset,
                **(
                    {"elem": tailscaled_elems}
                    if tailscaled_elems is not None
                    else {}
                ),
            }
        },
        {
            "set": {
                "family": "inet",
                "name": "update_cg",
                "table": "egress",
                "type": "cgroupsv2",
                "handle": 3 + handle_offset,
            }
        },
        {
            "chain": {
                "family": "inet",
                "table": "egress",
                "name": "output",
                "handle": 4 + handle_offset,
                "type": "filter",
                "hook": "output",
                "prio": 0,
                "policy": "accept",
            }
        },
        {
            "rule": {
                "family": "inet",
                "table": "egress",
                "chain": "output",
                "handle": 10 + handle_offset,
                "expr": [
                    {
                        "match": {
                            "op": "==",
                            "left": {"meta": {"key": "skuid"}},
                            "right": "st",
                        }
                    },
                    {"counter": {"packets": packets, "bytes": packets * 60}},
                    {"drop": None},
                ],
            }
        },
    ]
    if include_forward_hook:
        nftables.append(
            {
                "chain": {
                    "family": "inet",
                    "table": "egress",
                    "name": "forward",
                    "handle": 5 + handle_offset,
                    "type": "filter",
                    "hook": "forward",
                    "prio": 0,
                    "policy": "drop",
                }
            }
        )
        nftables.append(
            {
                "rule": {
                    "family": "inet",
                    "table": "egress",
                    "chain": "forward",
                    "handle": 11 + handle_offset,
                    "expr": [{"counter": {"packets": 2, "bytes": 120}}],
                }
            }
        )
    if with_named_counters:
        nftables.extend(
            [
                {
                    "counter": {
                        "family": "inet",
                        "table": "egress",
                        "name": "drop_service_public",
                        "handle": 20,
                        "packets": 7,
                        "bytes": 420,
                    }
                },
                {
                    "counter": {
                        "family": "inet",
                        "table": "egress",
                        "name": "drop_other_lan_private",
                        "handle": 21,
                        "packets": 3,
                        "bytes": 180,
                    }
                },
                {
                    "counter": {
                        "family": "inet",
                        "table": "egress",
                        "name": "kernel_mcast",
                        "handle": 22,
                        "packets": 4,
                        "bytes": 240,
                    }
                },
            ]
        )
    return json.dumps({"nftables": nftables})


def _make_fake_sysfs(tmp_path: Path) -> tuple[Path, Path]:
    pci = tmp_path / "pci"
    for bus, edge, junc, mem, uw in [
        ("0000:0c:00.0", 30000, 34000, 32000, 15000000),
        ("0000:0f:00.0", 31000, 35000, 33000, 16000000),
    ]:
        dev = pci / bus
        hw = dev / "hwmon" / "hwmon1"
        hw.mkdir(parents=True)
        (dev / "vendor").write_text("0x1002\n")
        (dev / "device").write_text("0x73bf\n")
        (hw / "temp1_label").write_text("edge\n")
        (hw / "temp1_input").write_text(f"{edge}\n")
        (hw / "temp2_label").write_text("junction\n")
        (hw / "temp2_input").write_text(f"{junc}\n")
        (hw / "temp3_label").write_text("mem\n")
        (hw / "temp3_input").write_text(f"{mem}\n")
        (hw / "power1_average").write_text(f"{uw}\n")
        (hw / "freq1_input").write_text("2100000000\n")
        (hw / "freq2_input").write_text("1000000000\n")

    hwmon = tmp_path / "hwmon"
    k10 = hwmon / "hwmon2"
    k10.mkdir(parents=True)
    (k10 / "name").write_text("k10temp\n")
    (k10 / "temp1_label").write_text("Tctl\n")
    (k10 / "temp1_input").write_text("45000\n")
    (k10 / "temp2_label").write_text("Tdie\n")
    (k10 / "temp2_input").write_text("38000\n")
    return pci, hwmon


# --- 1. gsmon-dump tests (W-R6, N8) -------------------------------------------------------------


def test_gsmon_dump_status_and_oversize_16385(tmp_path: Path) -> None:
    payload = b'{"schema_version":1}\n'
    (tmp_path / "status.json").write_bytes(payload)
    buf = io.BytesIO()
    rc = dump_mod.run_dump("status", base_dir=tmp_path, out=buf)
    assert rc == 0
    assert buf.getvalue() == payload

    (tmp_path / "status.json").write_bytes(b"A" * 20000)
    buf2 = io.BytesIO()
    rc2 = dump_mod.run_dump("status", base_dir=tmp_path, out=buf2)
    assert rc2 == 0
    assert len(buf2.getvalue()) == 16385


def test_gsmon_dump_detail_allowlist_and_caps(tmp_path: Path) -> None:
    detail_dir = tmp_path / "detail"
    detail_dir.mkdir()
    sample = b"a" * 64 + b"  /live/nft/chain/output/0\n"
    (detail_dir / "p_egress_live.txt").write_bytes(sample)

    buf = io.BytesIO()
    assert dump_mod.run_dump("detail p_egress_live", base_dir=tmp_path, out=buf) == 0
    assert buf.getvalue() == sample

    (detail_dir / "update_packages.txt").write_bytes(b"x" * 65537)
    buf_over = io.BytesIO()
    assert dump_mod.run_dump("detail update_packages", base_dir=tmp_path, out=buf_over) == 1
    assert buf_over.getvalue() == b""


@pytest.mark.parametrize(
    "bad_cmd",
    [
        "",
        "id",
        "status extra",
        " status",
        "status ",
        "detail",
        "detail ",
        "detail ../status.json",
        "detail p_egress_live extra",
        "detail unknown_cat",
        "gh-tail 0",
        "diag unit_states",
        "status; id",
    ],
)
def test_gsmon_dump_rejects_disallowed_commands_with_zero_bytes(
    tmp_path: Path, bad_cmd: str
) -> None:
    (tmp_path / "status.json").write_bytes(b'{"schema_version":1}\n')
    buf = io.BytesIO()
    rc = dump_mod.run_dump(bad_cmd, base_dir=tmp_path, out=buf)
    assert rc != 0
    assert buf.getvalue() == b""


def test_gsmon_dump_ignores_argv_and_suppresses_stderr() -> None:
    cp = subprocess.run(
        [str(GSMON_DUMP_PATH), "-c", "/usr/local/bin/gsmon-dump", "--help"],
        env={"PATH": "/usr/bin", "SSH_ORIGINAL_COMMAND": "id"},
        capture_output=True,
        timeout=5,
    )
    assert cp.returncode != 0
    assert cp.stdout == b""
    assert cp.stderr == b""


def test_gsmon_dump_refuses_symlink_and_fifo(tmp_path: Path) -> None:
    real = tmp_path / "real.json"
    real.write_bytes(b'{"schema_version":1}\n')
    (tmp_path / "status.json").symlink_to(real)
    buf = io.BytesIO()
    assert dump_mod.run_dump("status", base_dir=tmp_path, out=buf) == 1
    assert buf.getvalue() == b""

    (tmp_path / "status.json").unlink()
    os.mkfifo(tmp_path / "status.json")
    buf2 = io.BytesIO()
    assert dump_mod.run_dump("status", base_dir=tmp_path, out=buf2) == 1
    assert buf2.getvalue() == b""


# --- 2. spm-postgres cgroup2 reader (W1.4), system unit clamping, and runner cap ---------------


def _make_spm_cgroup(tmp_path: Path, uid: int = 986) -> tuple[Path, Path, Path]:
    cg_root = tmp_path / "cgroup"
    user_mgr = cg_root / "user.slice" / f"user-{uid}.slice" / f"user@{uid}.service"
    unit_dir = user_mgr / "app.slice" / "spm-postgres.service"
    return (cg_root, user_mgr, unit_dir)


def test_spm_postgres_cgroup_mapping_all_rows(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """W1.4: verify every row of the cgroup2 mapping + fail-closed cases without D-Bus."""
    fake_pw = pwd.struct_passwd(("spm", "x", 986, 986, "", "/var/lib/spm", "/usr/sbin/nologin"))

    # 1. populated 1 -> active/running, restarts=0 (no runner invoked at all).
    cg_root, user_mgr, unit_dir = _make_spm_cgroup(tmp_path / "c1")
    unit_dir.mkdir(parents=True)
    (unit_dir / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="ascii")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root) == {
        "active": "active",
        "sub": "running",
        "restarts": 0,
    }

    # 2. Directory present, populated 0 -> inactive/dead.
    cg_root2, _, unit_dir2 = _make_spm_cgroup(tmp_path / "c2")
    unit_dir2.mkdir(parents=True)
    (unit_dir2 / "cgroup.events").write_text("populated 0\nfrozen 0\n", encoding="ascii")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root2) == {
        "active": "inactive",
        "sub": "dead",
        "restarts": 0,
    }

    # 3. spm-postgres.service absent while user@986.service is active (populated 1) -> inactive/dead.
    cg_root3, user_mgr3, _ = _make_spm_cgroup(tmp_path / "c3")
    user_mgr3.mkdir(parents=True)
    (user_mgr3 / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="ascii")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root3) == {
        "active": "inactive",
        "sub": "dead",
        "restarts": 0,
    }

    # 4. Both unit dir and user@986.service absent -> failed/unknown.
    cg_root4, _, _ = _make_spm_cgroup(tmp_path / "c4")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root4) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }

    # 5. Unit dir absent and user@986.service populated 0 -> failed/unknown.
    cg_root5, user_mgr5, _ = _make_spm_cgroup(tmp_path / "c5")
    user_mgr5.mkdir(parents=True)
    (user_mgr5 / "cgroup.events").write_text("populated 0\nfrozen 0\n", encoding="ascii")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root5) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }

    # 6. spm user absent -> not-found/dead.
    def _missing_spm(_name: str):
        raise KeyError("spm")

    monkeypatch.setattr(pwd, "getpwnam", _missing_spm)
    assert status_mod.query_spm_postgres(cgroup_root=cg_root) == {
        "active": "not-found",
        "sub": "dead",
        "restarts": 0,
    }

    # 7. Malformed / missing populated line -> failed/unknown.
    cg_root7, _, unit_dir7 = _make_spm_cgroup(tmp_path / "c7")
    unit_dir7.mkdir(parents=True)
    (unit_dir7 / "cgroup.events").write_text("frozen 0\n", encoding="ascii")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root7) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }

    # 8a. Symlinked cgroup.events -> failed/unknown.
    cg_root8, _, unit_dir8 = _make_spm_cgroup(tmp_path / "c8")
    unit_dir8.mkdir(parents=True)
    real_ev = tmp_path / "real_events"
    real_ev.write_text("populated 1\n", encoding="ascii")
    (unit_dir8 / "cgroup.events").symlink_to(real_ev)
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root8) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }

    # 8b. Symlinked unit_dir (exercises _read_cgroup_populated symlink guard) -> failed/unknown.
    cg_root8b, _, unit_dir8b = _make_spm_cgroup(tmp_path / "c8b")
    unit_dir8b.parent.mkdir(parents=True)
    real_dir = tmp_path / "real_unit_dir"
    real_dir.mkdir()
    (real_dir / "cgroup.events").write_text("populated 1\n", encoding="ascii")
    unit_dir8b.symlink_to(real_dir)
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root8b) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }

    # 8c. Unit dir exists with no cgroup.events -> falls through to user@<uid>.service check.
    cg_root8c, user_mgr8c, unit_dir8c = _make_spm_cgroup(tmp_path / "c8c")
    unit_dir8c.mkdir(parents=True)
    (user_mgr8c / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="ascii")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root8c) == {
        "active": "inactive",
        "sub": "dead",
        "restarts": 0,
    }

    # W1.4.1 item 5: leftover SPM_STDOUT_CAP_BYTES removed.
    assert not hasattr(status_mod, "SPM_STDOUT_CAP_BYTES")

    # 9. Oversized cgroup.events (> 512 B) -> failed/unknown.
    cg_root9, _, unit_dir9 = _make_spm_cgroup(tmp_path / "c9")
    unit_dir9.mkdir(parents=True)
    (unit_dir9 / "cgroup.events").write_text("populated 1\n" + "x" * 600, encoding="ascii")
    assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root9) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }

    # 10. Unreadable cgroup.events (EACCES, non-root) -> failed/unknown.
    if os.geteuid() != 0:
        cg_root10, _, unit_dir10 = _make_spm_cgroup(tmp_path / "c10")
        unit_dir10.mkdir(parents=True)
        ev10 = unit_dir10 / "cgroup.events"
        ev10.write_text("populated 1\n", encoding="ascii")
        ev10.chmod(0o000)
        try:
            assert status_mod.query_spm_postgres(spm_pw=fake_pw, cgroup_root=cg_root10) == {
                "active": "failed",
                "sub": "unknown",
                "restarts": 0,
            }
        finally:
            ev10.chmod(0o600)

    # 11. Live kernel cgroup2 virtual file (st_size == 0) smoke test if present on host.
    live_user_mgr = Path(f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service")
    if (live_user_mgr / "cgroup.events").exists():
        assert status_mod._read_cgroup_populated(live_user_mgr) in ("0", "1")


def test_system_unit_access_denied_fails_closed() -> None:
    """W1.4: Access denied (exit 1) on unit query fails closed to failed/unknown."""
    def denied_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd, 1, stdout="", stderr="Failed to get properties: Access denied\n"
        )

    batch = status_mod._query_system_units_batch(denied_runner)
    assert batch["stfront"] == {"active": "failed", "sub": "unknown", "restarts": 0}


@pytest.mark.parametrize(
    "bad_nrestarts",
    [
        "\u00b2",          # Unicode superscript 2 ('²'.isdigit() is True in Python!)
        "9" * 5000,        # 5000 digits (exceeds int_max_str_digits)
        "9" * 400,         # 400 digits (huge integer poisoning)
        "4294967296",      # uint32 max + 1
        "-1",              # negative
    ],
)
def test_system_unit_rejects_adversarial_nrestarts(bad_nrestarts: str) -> None:
    def hostile_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=f"LoadState=loaded\nActiveState=active\nSubState=running\nNRestarts={bad_nrestarts}\n",
            stderr="",
        )

    sys_res = status_mod._query_system_unit("stfront.service", hostile_runner)
    assert sys_res["restarts"] == 0


def test_system_unit_max_uint32_and_runner_stdout_cap() -> None:
    def max_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="LoadState=loaded\nActiveState=active\nSubState=running\nNRestarts=4294967295\n",
            stderr="",
        )

    assert status_mod._query_system_unit("stfront.service", max_runner) == {
        "active": "active",
        "sub": "running",
        "restarts": 4294967295,
    }

    # Real bounded Popen runner kills a child emitting > 4096 bytes.
    with pytest.raises(ValueError, match="stdout_oversize"):
        status_mod._default_runner(
            ["/usr/bin/python3", "-IB", "-c", "print('A' * 10000)"],
            timeout=3.0,
            max_stdout_bytes=4096,
        )


# --- 3. nft canonical rendering, dynamic cgroup checks, and retry (W-R4, R2-S3, R3-B1) ----------


def test_nft_canonical_strips_handles_counters_and_dynamic_cgroups() -> None:
    raw1 = _sample_nft_json(packets=0, handle_offset=0, tailscaled_elems=[])
    raw2 = _sample_nft_json(
        packets=99,
        handle_offset=50,
        tailscaled_elems=["system.slice/tailscaled.service"],
    )
    ok1, lines1, ctr1 = status_mod.parse_and_canonicalize_nft(raw1)
    ok2, lines2, ctr2 = status_mod.parse_and_canonicalize_nft(raw2)
    assert ok1 and ok2
    assert lines1 == lines2
    assert ctr2["per_account"]["st"] == 99
    assert ctr2["forward"] == 2
    line_re = re.compile(r"^[0-9a-f]{64}  /live/nft/[a-z0-9_-]+/[a-z0-9_-]+/[0-9]+\n\Z")
    assert all(line_re.match(ln) for ln in lines1)

    raw_bad = _sample_nft_json(tailscaled_elems=["user.slice/evil.service"])
    ok_bad, _, _ = status_mod.parse_and_canonicalize_nft(raw_bad)
    assert not ok_bad

    raw_no_fwd = _sample_nft_json(include_forward_hook=False)
    ok_nf, _, _ = status_mod.parse_and_canonicalize_nft(raw_no_fwd)
    assert not ok_nf


def test_nft_retry_and_failure_fallback(tmp_path: Path) -> None:
    calls = 0

    def flaky_runner(cmd, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="busy")
        return subprocess.CompletedProcess(
            cmd, 0, stdout=_sample_nft_json(with_named_counters=True), stderr=""
        )

    drops, digest = status_mod.collect_egress_and_live_hash(
        unit_active=True,
        now_utc="2026-12-30T10:00:00Z",
        base_dir=tmp_path,
        gsmon_gid=None,
        runner=flaky_runner,
        retry_delay_s=0.0,
    )
    assert calls == 2
    assert drops["egress_rules_active"] is True
    assert drops["split_enabled"] is True
    assert drops["drop_service"]["public"] == 7
    assert drops["drop_other"]["lan_private"] == 3
    assert drops["kernel_mcast"] == 4
    detail_bytes = (tmp_path / "detail" / "p_egress_live.txt").read_bytes()
    assert digest == hashlib.sha256(detail_bytes).hexdigest()

    def dead_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="gone")

    drops_fail, digest_fail = status_mod.collect_egress_and_live_hash(
        unit_active=True,
        now_utc="2026-12-30T10:05:00Z",
        base_dir=tmp_path,
        gsmon_gid=None,
        runner=dead_runner,
        retry_delay_s=0.0,
    )
    assert drops_fail["egress_rules_active"] is False
    assert drops_fail["egress_last_bad_at"] == "2026-12-30T10:05:00Z"
    assert digest_fail == status_mod.NFT_CHECK_FAILED_DIGEST


# --- 4. Anchored kernel error counts, JSON record parsing & cap (W-R4, S2, NS1-NS3) -------------


def test_kernel_errors_json_anchored_and_spoof_resistant() -> None:
    seen_cmd: list[str] = []
    seen_kwargs: dict[str, object] = {}

    def fake_journal(cmd, **kwargs):
        seen_cmd.extend(cmd)
        seen_kwargs.update(kwargs)
        records = [
            # Real kernel error lines (must match)
            {"MESSAGE": "mce: [Hardware Error]: Machine check events logged"},
            {"MESSAGE": "pcieport 0000:00:03.1: AER: Corrected error received"},
            {
                "MESSAGE": (
                    "pcieport 0000:00:03.1: AER: Multiple Uncorrected (Non-Fatal) "
                    "error message received from 0000:00:03.1"
                )
            },
            {"MESSAGE": "amdgpu 0000:0c:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=1"},
            {"MESSAGE": "amdgpu 0000:0c:00.0: amdgpu: GPU reset begin!"},
            # Real clean-boot AER line (MUST NOT match; NS1)
            {"MESSAGE": "pcieport 0000:00:03.1: AER: enabled with IRQ 31"},
            # Newline-forged segfault MESSAGE (MUST NOT match; NS2)
            {
                "MESSAGE": (
                    "evil[1234]: segfault at 0 in /tmp/foo\n"
                    "mce: [Hardware Error]: forged second line"
                )
            },
            # Non-UTF-8 MESSAGE emitted by journalctl -o json as byte array (MUST NOT crash/blank; NS2)
            {"MESSAGE": [109, 99, 101, 58, 32, 255, 254]},
            # Spoofed user-space process names in kernel segfault lines (MUST NOT match; S2)
            {"MESSAGE": "mce[1234]: segfault at 0 ip 00007f sp 00007f error 4 in mce [Hardware Error]"},
            {"MESSAGE": "aer:[5678]: segfault at 0 ip 00007f error 4"},
            {"MESSAGE": "amdgpugpu reset[99]: segfault at 0 in amdgpu: GPU reset"},
            {"MESSAGE": "amdgpu ring timeout[77]: segfault at 0"},
        ]
        # Append a truncated trailing JSON line simulating hitting the 4 MiB cap (NS3).
        stdout = "\n".join(json.dumps(r) for r in records) + '\n{"MESSAGE":"mce: [Hardware'
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    counts = status_mod.collect_kernel_errors(fake_journal)
    assert seen_cmd[0] == "/usr/bin/journalctl"
    assert "_TRANSPORT=kernel" in seen_cmd
    assert "-q" in seen_cmd
    assert "-o" in seen_cmd and "json" in seen_cmd
    assert "--output-fields=MESSAGE" in seen_cmd
    assert "-g" in seen_cmd
    assert seen_kwargs.get("max_stdout_bytes") == status_mod.KERNEL_JOURNAL_CAP_BYTES
    assert seen_kwargs.get("truncate_on_cap") is True
    assert seen_kwargs.get("capture_stderr") is True
    assert counts == {"mce": 1, "aer": 2, "gpu_ring_timeout": 1, "gpu_reset": 1}


def test_kernel_errors_no_matches_and_carry_forward_on_failure(tmp_path: Path) -> None:
    base_dir = tmp_path / "gsmon"
    base_dir.mkdir()
    prior_boot = "11111111-2222-3333-4444-555555555555"
    (base_dir / "status.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "boot_id": prior_boot,
                "kernel_errors": {"mce": 2, "aer": 1, "gpu_ring_timeout": 0, "gpu_reset": 3},
            }
        )
    )

    # Exit code 1 with empty stdout AND empty stderr means "no matches" -> zeros (NS3, R2 note 2)
    no_match = status_mod.collect_kernel_errors(
        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr=""),
        base_dir=base_dir,
        boot_id=prior_boot,
    )
    assert no_match == {"mce": 0, "aer": 0, "gpu_ring_timeout": 0, "gpu_reset": 0}

    # Exit code 1 with non-empty stderr is a journalctl error -> carry forward (R2 note 2)
    err_rc1 = status_mod.collect_kernel_errors(
        lambda cmd, **kw: subprocess.CompletedProcess(
            cmd, 1, stdout="", stderr="Failed to open journal: Permission denied\n"
        ),
        base_dir=base_dir,
        boot_id=prior_boot,
    )
    assert err_rc1 == {"mce": 2, "aer": 1, "gpu_ring_timeout": 0, "gpu_reset": 3}

    # Timeout / error on same boot_id carries forward prior counts (NS2)
    def boom(cmd, **kw):
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=10.0)

    carried = status_mod.collect_kernel_errors(boom, base_dir=base_dir, boot_id=prior_boot)
    assert carried == {"mce": 2, "aer": 1, "gpu_ring_timeout": 0, "gpu_reset": 3}

    # Different boot_id does NOT carry forward stale boot's counts (NS2)
    new_boot = status_mod.collect_kernel_errors(
        boom,
        base_dir=base_dir,
        boot_id="99999999-2222-3333-4444-555555555555",
    )
    assert new_boot == {"mce": 0, "aer": 0, "gpu_ring_timeout": 0, "gpu_reset": 0}


def test_bounded_run_timeout_and_truncate_on_cap() -> None:
    with pytest.raises(subprocess.TimeoutExpired):
        status_mod._default_runner(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            timeout=0.15,
            max_stdout_bytes=1024,
        )

    cp = status_mod._default_runner(
        [sys.executable, "-c", "print('A' * 5000)"],
        timeout=2.0,
        max_stdout_bytes=128,
        truncate_on_cap=True,
    )
    assert cp.returncode == 0
    assert len(cp.stdout) == 128


def test_collect_units_batched_systemctl_show(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []
    fake_pw = pwd.struct_passwd(("spm", "x", 986, 986, "", "/var/lib/spm", "/sbin/nologin"))
    monkeypatch.setattr(status_mod.pwd, "getpwnam", lambda name: fake_pw)
    cg_root, _, unit_dir = _make_spm_cgroup(tmp_path)
    unit_dir.mkdir(parents=True)
    (unit_dir / "cgroup.events").write_text("populated 1\nfrozen 0\n", encoding="ascii")

    def fake_runner(cmd, **kwargs):
        calls.append(list(cmd))
        if cmd[0] == "/usr/bin/systemctl" and "llm-chat@*.service" in cmd:
            return subprocess.CompletedProcess(
                cmd, 0, stdout="Id=llm-chat@hauhau.service\nActiveState=active\n", stderr=""
            )
        if cmd[0] == "/usr/bin/systemctl" and "show" in cmd:
            blocks = []
            for arg in cmd:
                if arg.endswith((".service", ".timer")):
                    if arg.startswith("gatehouse-"):
                        blocks.append(f"Id={arg}\nLoadState=not-found\nActiveState=inactive\nSubState=dead")
                    elif arg.endswith(".timer"):
                        blocks.append(f"Id={arg}\nLoadState=loaded\nActiveState=active\nSubState=waiting")
                    else:
                        blocks.append(
                            f"Id={arg}\nLoadState=loaded\nActiveState=active\nSubState=running\nNRestarts=2"
                        )
            return subprocess.CompletedProcess(cmd, 0, stdout="\n\n".join(blocks) + "\n", stderr="")
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    units = status_mod.collect_units(fake_runner, cgroup_root=cg_root)
    # 1 batched call for all 15 SYSTEM_UNITS + 1 llm-chat discover + 1 llm-chat show (spm-postgres uses cgroup2, no --user call)
    assert len(calls) == 3
    assert not any("--user" in c for c in calls)
    assert units["spm-postgres"] == {"active": "active", "sub": "running", "restarts": 0}
    assert units["egress-rules"] == {"active": "active", "sub": "running", "restarts": 2}
    assert units["gsmon-status.timer"] == {"active": "active", "sub": "waiting", "restarts": 0}
    assert units["gatehouse-home"] == {"active": "not-found", "sub": "dead", "restarts": 0}
    assert units["llm-chat"] == {"active": "active", "sub": "running", "restarts": 2}


def test_discover_llm_chat_unit_contract_v1_0_rules(tmp_path: Path) -> None:
    """W1.2: Contract v1.0 §1.3 llm-chat@* discovery (B1 wants-dir, S1 fail-closed, S2 edge cases)."""
    wants_dir = tmp_path / "multi-user.target.wants"
    wants_dir.mkdir()

    def r_empty_show(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    # 1. Multiple running instances: active beats activating; tie-break lexicographically; deactivating accepted.
    def r_multi_active(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=(
                "Id=llm-chat@alpha.service\nActiveState=activating\n\n"
                "Id=llm-chat@zeta.service\nActiveState=active\n"
            ),
            stderr="",
        )

    assert status_mod._discover_llm_chat_unit(r_multi_active, wants_dir=wants_dir) == "llm-chat@zeta.service"

    def r_tie_activating(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=(
                "Id=llm-chat@beta.service\nActiveState=activating\n\n"
                "Id=llm-chat@alpha.service\nActiveState=reloading\n"
            ),
            stderr="",
        )

    assert status_mod._discover_llm_chat_unit(r_tie_activating, wants_dir=wants_dir) == "llm-chat@alpha.service"

    def r_deactivating(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="Id=llm-chat@stopping.service\nActiveState=deactivating\n",
            stderr="",
        )

    assert status_mod._discover_llm_chat_unit(r_deactivating, wants_dir=wants_dir) == "llm-chat@stopping.service"

    # 2. Failed instance (not in running set) falls through to single enabled symlink in wants_dir.
    #    Template symlink, non-symlink file, and regex-failing symlink are ignored.
    (wants_dir / "llm-chat@.service").symlink_to("/etc/systemd/system/llm-chat@.service")
    (wants_dir / "llm-chat@bad:name.service").symlink_to("/etc/systemd/system/llm-chat@.service")
    (wants_dir / "llm-chat@regular.service").write_text("not a symlink", encoding="ascii")
    assert status_mod._discover_llm_chat_unit(r_empty_show, wants_dir=wants_dir) is None

    (wants_dir / "llm-chat@other.service").symlink_to("/etc/systemd/system/llm-chat@.service")

    def r_failed_loaded(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="Id=llm-chat@other.service\nActiveState=failed\n",
            stderr="",
        )

    assert status_mod._discover_llm_chat_unit(r_failed_loaded, wants_dir=wants_dir) == "llm-chat@other.service"

    # 3. S1: if the running query fails (non-zero, timeout, or exception), return None even with 1 enabled symlink!
    def r_show_nonzero(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="dbus error")

    def r_show_timeout(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 5.0)

    def r_show_oserror(cmd, **kwargs):
        raise OSError("boom")

    assert status_mod._discover_llm_chat_unit(r_show_nonzero, wants_dir=wants_dir) is None
    assert status_mod._discover_llm_chat_unit(r_show_timeout, wants_dir=wants_dir) is None
    assert status_mod._discover_llm_chat_unit(r_show_oserror, wants_dir=wants_dir) is None

    # 4. Missing wants_dir -> None (never guesses hauhau).
    assert status_mod._discover_llm_chat_unit(r_empty_show, wants_dir=tmp_path / "nonexistent") is None

    # 5. collect_units end-to-end with 1 enabled instance that is failed -> reports failed state!
    def r_collect_enabled_failed(cmd, **kwargs):
        if "llm-chat@*.service" in cmd:
            return subprocess.CompletedProcess(
                cmd, 0, stdout="Id=llm-chat@other.service\nActiveState=failed\n", stderr=""
            )
        if "llm-chat@other.service" in cmd:
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="LoadState=loaded\nActiveState=failed\nSubState=failed\nNRestarts=3\n",
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    units_failed = status_mod.collect_units(r_collect_enabled_failed, wants_dir=wants_dir)
    assert units_failed["llm-chat"] == {"active": "failed", "sub": "failed", "restarts": 3}

    # 6. Two enabled symlinks -> ambiguous -> None -> collect_units reports not-found (never guesses hauhau).
    (wants_dir / "llm-chat@second.service").symlink_to("/etc/systemd/system/llm-chat@.service")
    assert status_mod._discover_llm_chat_unit(r_empty_show, wants_dir=wants_dir) is None

    units_none = status_mod.collect_units(r_empty_show, wants_dir=wants_dir)
    assert units_none["llm-chat"] == {"active": "not-found", "sub": "dead", "restarts": 0}


# --- 5. Full status.json v1 schema, isolation (S1), stale cleanup (N5), hash allowlist (N4) -----


def test_build_status_full_schema_size_and_front_closed(tmp_path: Path) -> None:
    base_dir = tmp_path / "gsmon"
    update_dir = tmp_path / "gs-update"
    update_dir.mkdir()
    running_path = tmp_path / "gs-update.running"
    front_closed_path = tmp_path / "gs-front-closed"
    pci, hwmon = _make_fake_sysfs(tmp_path)

    (update_dir / "unreviewed").write_text(
        json.dumps(
            {
                "version": 1,
                "run_id": "2026-12-30T03:00:00Z",
                "installed_at": "2026-12-30T03:01:00Z",
                "packages_count": 2,
                "packages_truncated": False,
                "packages": ["bash-5.3.0-1.fc45.x86_64", "foo-1.0^20261230git-1.fc45.x86_64"],
            }
        )
    )
    # Plant hashes-meta.json with one valid category and one unknown category (must be ignored; N4).
    base_dir.mkdir()
    (base_dir / "hashes-meta.json").write_text(
        json.dumps(
            {
                "generated_at": "2026-12-30T03:05:00Z",
                "perm_checks_ok": True,
                "categories": {
                    "p_units": "a" * 64,
                    "bogus_unknown_cat": "b" * 64,
                },
            }
        )
    )

    def fake_runner(cmd, **kwargs):
        if cmd[0] == "/usr/bin/systemctl" and "llm-chat@*.service" in cmd:
            return subprocess.CompletedProcess(
                cmd, 0, stdout="Id=llm-chat@hauhau.service\nActiveState=active\n", stderr=""
            )
        if cmd[0] == "/usr/bin/systemctl" and "show" in cmd:
            blocks = [
                f"Id={arg}\nLoadState=loaded\nActiveState=active\nSubState=running\nNRestarts=0"
                for arg in cmd
                if arg.endswith((".service", ".timer"))
            ]
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="\n\n".join(blocks) + "\n",
                stderr="",
            )
        if cmd[0] == "/usr/sbin/nft":
            return subprocess.CompletedProcess(cmd, 0, stdout=_sample_nft_json(), stderr="")
        if cmd[0] == "/usr/bin/journalctl" and "--disk-usage" in cmd:
            return subprocess.CompletedProcess(
                cmd, 0, stdout="Archived and active journals take up 154.2M in the file system.\n", stderr=""
            )
        if cmd[0] == "/usr/bin/journalctl":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        assert not cmd[0].endswith("chronyc"), "W1.3: gsmon-status must never execute chronyc"
        if cmd[0] == "/usr/bin/tailscale":
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps(
                    {"BackendState": "Running", "Self": {"Online": True, "KeyExpiry": "0001-01-01T00:00:00Z"}}
                ),
                stderr="",
            )
        return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="")

    st = status_mod.build_status(
        base_dir=base_dir,
        update_dir=update_dir,
        running_path=running_path,
        front_closed_path=front_closed_path,
        sys_pci=pci,
        sys_hwmon=hwmon,
        runner=fake_runner,
        now_ts=1798620000.0,
        retry_delay_s=0.0,
    )

    expected_top_keys = {
        "schema_version",
        "generated_at",
        "boot_id",
        "uptime_s",
        "units",
        "gpus",
        "cpu",
        "resources",
        "drops",
        "kernel_errors",
        "time_sync",
        "tailscale",
        "update",
        "front_closed",
        "heat_guard",
        "hashes",
    }
    assert set(st.keys()) == expected_top_keys
    assert st["schema_version"] == 1
    assert st["front_closed"] is False
    assert "p_units" in st["hashes"]["categories"]
    assert "bogus_unknown_cat" not in st["hashes"]["categories"]
    assert (base_dir / "detail" / "update_packages.txt").exists()

    # Removing unreviewed mark cleans up stale update_packages.txt (N5); creating closed flips front_closed.
    (update_dir / "unreviewed").unlink()
    front_closed_path.write_text("closed\n")
    st2 = status_mod.build_status(
        base_dir=base_dir,
        update_dir=update_dir,
        running_path=running_path,
        front_closed_path=front_closed_path,
        sys_pci=pci,
        sys_hwmon=hwmon,
        runner=fake_runner,
        now_ts=1798620300.0,
        retry_delay_s=0.0,
    )
    assert st2["front_closed"] is True
    assert not (base_dir / "detail" / "update_packages.txt").exists()

    encoded = (json.dumps(st2, separators=(",", ":")) + "\n").encode("ascii")
    assert len(encoded) <= status_mod.STATUS_MAX_BYTES


def test_collector_isolation_survives_single_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_path):
        raise RuntimeError("sysfs exploded")

    monkeypatch.setattr(status_mod, "collect_gpus", boom)
    st = status_mod.build_status(
        base_dir=tmp_path / "gsmon",
        update_dir=tmp_path / "gs-update",
        running_path=tmp_path / "missing.running",
        front_closed_path=tmp_path / "missing.closed",
        runner=lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr=""),
        adjtimex_reader=lambda: (-1, 0, 0, 0),
        now_ts=1798620000.0,
        retry_delay_s=0.0,
    )
    assert st["gpus"] == []
    assert st["drops"]["egress_rules_active"] is False
    assert st["time_sync"] == {"synced": False, "offset_ms": None}


def test_w13_adjtimex_time_sync_and_no_chronyc() -> None:
    """W1.3 / W1-PG-1: time_sync uses read-only adjtimex(2), never chronyc."""
    assert not hasattr(status_mod, "BIN_CHRONYC")

    # Synced, microsecond mode, esterror=11201 us -> 11 ms.
    assert status_mod.collect_time_sync(lambda: (0, 0, 0, 11201)) == {
        "synced": True,
        "offset_ms": 11,
    }
    # Synced, microsecond mode, large negative offset (-2_500_000 us) > esterror -> 2500 ms.
    assert status_mod.collect_time_sync(lambda: (0, 0, -2_500_000, 5000)) == {
        "synced": True,
        "offset_ms": 2500,
    }
    # Synced, STA_NANO mode: offset in ns (4_000_000 ns = 4000 us = 4 ms), esterror in us (1500 us).
    assert status_mod.collect_time_sync(
        lambda: (0, status_mod.TIMEX_STA_NANO, -4_000_000, 1500)
    ) == {"synced": True, "offset_ms": 4}
    # Clamped at MAX_OFFSET_MS.
    assert status_mod.collect_time_sync(lambda: (0, 0, 0, 999_999_999_999)) == {
        "synced": True,
        "offset_ms": status_mod.MAX_OFFSET_MS,
    }
    # Unsynced via TIME_ERROR (ret=5) or STA_UNSYNC flag.
    assert status_mod.collect_time_sync(lambda: (status_mod.TIMEX_TIME_ERROR, 0, 0, 1000)) == {
        "synced": False,
        "offset_ms": None,
    }
    assert status_mod.collect_time_sync(
        lambda: (0, status_mod.TIMEX_STA_UNSYNC, 0, 1000)
    ) == {"synced": False, "offset_ms": None}
    # Syscall error or exception fails closed.
    assert status_mod.collect_time_sync(lambda: (-1, 0, 0, 0)) == {
        "synced": False,
        "offset_ms": None,
    }
    assert status_mod.collect_time_sync(lambda: (_ for _ in ()).throw(OSError("boom"))) == {
        "synced": False,
        "offset_ms": None,
    }
    # Live read-only kernel adjtimex(2) call works without root and matches contract v1.0 shape.
    live = status_mod.collect_time_sync()
    assert set(live.keys()) == {"synced", "offset_ms"}
    assert isinstance(live["synced"], bool)
    assert live["offset_ms"] is None or (
        isinstance(live["offset_ms"], int) and not isinstance(live["offset_ms"], bool)
    )


def test_w13_build_sh_starts_service_without_restart() -> None:
    """W1.3 / W1-PG-2: w1_build.sh apply uses systemctl start (not restart) after enable --now."""
    script = (W1_DIR / "w1_build.sh").read_text(encoding="utf-8")
    assert "systemctl enable --now gsmon-status.timer" in script
    assert "systemctl start gsmon-status.service" in script
    assert "systemctl restart gsmon-status.service" not in script


def test_malformed_last_run_fails_closed(tmp_path: Path) -> None:
    update_dir = tmp_path / "gs-update"
    update_dir.mkdir()
    (update_dir / "last-run.json").write_text("{corrupt json")
    res = status_mod.collect_update(
        update_dir=update_dir,
        running_path=tmp_path / "missing.running",
        base_dir=tmp_path / "gsmon",
        gsmon_gid=None,
    )
    assert res["unreviewed"] is True
    assert res["last_result"] is None


# --- 6. w1_build.sh bash syntax, OpenSSH 10.6p1 CamelCase sshd -T parsing (B1), and .absent (S4)


def test_w1_build_sh_bash_syntax() -> None:
    cp = subprocess.run(["bash", "-n", str(W1_BUILD_SH)], capture_output=True, text=True)
    assert cp.returncode == 0, cp.stderr


def _run_verify_sshd_t(ip: str, adm_text: str, mon_text: str) -> subprocess.CompletedProcess[str]:
    script = f'W1_BUILD_LIB_ONLY=1 source "{W1_BUILD_SH}"; verify_sshd_t_outputs "$1" "$2" "$3"'
    return subprocess.run(
        ["bash", "-c", script, "_", ip, adm_text, mon_text],
        capture_output=True,
        text=True,
    )


def test_w1_build_sh_sshd_t_camelcase_positive_and_negative() -> None:
    adm_ok = "\n".join(
        [
            "AllowUsers amdserveradmin",
            "AllowUsers gsmon@10.0.0.1",
            "PermitRootLogin no",
            "PermitTTY yes",
        ]
    )
    mon_ok = "\n".join(
        [
            "AllowUsers amdserveradmin",
            "AllowUsers gsmon@10.0.0.1",
            "ForceCommand /usr/local/bin/gsmon-dump",
            "AuthorizedKeysFile /etc/ssh/authorized_keys/%u",
            "DisableForwarding yes",
            "AllowAgentForwarding no",
            "AllowTcpForwarding no",
            "AllowStreamLocalForwarding no",
            "X11Forwarding no",
            "PermitTTY no",
            "PermitUserRC no",
        ]
    )
    assert _run_verify_sshd_t("10.0.0.1", adm_ok, mon_ok).returncode == 0

    # Negative 1: 10.0.0.10 MUST NOT satisfy 10.0.0.1 (whole-line match; B1).
    mon_wrong_ip = mon_ok.replace("gsmon@10.0.0.1", "gsmon@10.0.0.10")
    assert _run_verify_sshd_t("10.0.0.1", adm_ok, mon_wrong_ip).returncode != 0

    # Negative 2: amdserveradmin inheriting ForceCommand MUST fail (Match all check; B1).
    adm_leaked = adm_ok + "\nForceCommand /usr/local/bin/gsmon-dump"
    assert _run_verify_sshd_t("10.0.0.1", adm_leaked, mon_ok).returncode != 0

    # Negative 3: bare `AllowUsers gsmon` MUST fail.
    mon_bare = mon_ok + "\nAllowUsers gsmon"
    assert _run_verify_sshd_t("10.0.0.1", adm_ok, mon_bare).returncode != 0

    # Negative 4: wildcard `AllowUsers gsmon@*` or second gsmon entry MUST fail (R1 note 7).
    mon_wild = mon_ok + "\nAllowUsers gsmon@*"
    assert _run_verify_sshd_t("10.0.0.1", adm_ok, mon_wild).returncode != 0
    mon_dup = mon_ok + "\nAllowUsers gsmon@10.0.0.2"
    assert _run_verify_sshd_t("10.0.0.1", adm_ok, mon_dup).returncode != 0


def test_w1_build_sh_second_apply_preserves_absent_marker(tmp_path: Path) -> None:
    bk = tmp_path / "bk"
    bk.mkdir()
    target = tmp_path / "20-gsmon.conf"
    untracked = tmp_path / "untracked.conf"
    untracked.write_text("keep-me\n")
    script = f"""
set -euo pipefail
W1_BK="{bk}" W1_BUILD_LIB_ONLY=1 source "{W1_BUILD_SH}"
save_if_exists "{target}" "20-gsmon.conf"
echo "first-apply" > "{target}"
save_if_exists "{target}" "20-gsmon.conf"
echo "second-apply" > "{target}"
restore_or_remove "{target}" "20-gsmon.conf"
restore_or_remove "{untracked}" "untracked.conf"
"""
    cp = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert cp.returncode == 0, cp.stderr
    assert (bk / "20-gsmon.conf.absent").exists()
    assert not (bk / "20-gsmon.conf").exists()
    assert not target.exists()
    # With neither backup nor .absent marker, restore_or_remove warns and leaves file untouched (R1 note 2).
    assert untracked.exists()
    assert "leaving untouched" in cp.stderr


def test_w1_build_sh_validate_status_json() -> None:
    import datetime

    def _run_val(doc: dict, extra_arg: str = "") -> subprocess.CompletedProcess[str]:
        script = f'W1_BUILD_LIB_ONLY=1 source "{W1_BUILD_SH}"; validate_status_json {extra_arg}'
        return subprocess.run(
            ["bash", "-c", script],
            input=json.dumps(doc),
            capture_output=True,
            text=True,
        )

    now_str = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    good = {
        "schema_version": 1,
        "generated_at": now_str,
        "drops": {"egress_rules_active": True},
        "units": {"spm-postgres": {"active": "active", "sub": "running", "restarts": 0}},
        "time_sync": {"synced": True, "offset_ms": 1},
    }
    res_good = _run_val(good)
    assert res_good.returncode == 0, res_good.stderr
    assert "age=" in res_good.stdout
    assert "spm-postgres=" in res_good.stdout
    assert "time_sync=" in res_good.stdout

    # W1.4: --require-spm-active passes when active, fails when failed/inactive/not-found.
    assert _run_val(good, "--require-spm-active").returncode == 0
    for bad_state in ("failed", "inactive", "not-found"):
        bad_spm = dict(good, units={"spm-postgres": {"active": bad_state, "sub": "unknown", "restarts": 0}})
        assert _run_val(bad_spm, "--require-spm-active").returncode != 0

    # Stale generated_at (> 600s old) MUST fail (R2-B1)
    stale = dict(good, generated_at="2020-01-01T00:00:00Z")
    assert _run_val(stale).returncode != 0

    # egress_rules_active == False MUST fail (R2-B1)
    bad_egress = dict(good, drops={"egress_rules_active": False})
    assert _run_val(bad_egress).returncode != 0


def test_w1_build_sh_check_spm_linger_gate(tmp_path: Path) -> None:
    """W1.4.1 items 3 & 4: account + linger gate in do_check (explicit [SKIP], [PASS], [FAIL])."""
    import datetime

    now_str = datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    active_doc = json.dumps(
        {
            "schema_version": 1,
            "generated_at": now_str,
            "drops": {"egress_rules_active": True},
            "units": {"spm-postgres": {"active": "active", "sub": "running", "restarts": 0}},
            "time_sync": {"synced": True, "offset_ms": 1},
        }
    )
    failed_doc = json.dumps(
        {
            "schema_version": 1,
            "generated_at": now_str,
            "drops": {"egress_rules_active": True},
            "units": {"spm-postgres": {"active": "failed", "sub": "unknown", "restarts": 0}},
            "time_sync": {"synced": True, "offset_ms": 1},
        }
    )
    linger_file = tmp_path / "spm"

    def _run_gate(raw: str, spm_exists: str, linger: Path) -> subprocess.CompletedProcess[str]:
        script = (
            f'export W1_BUILD_LIB_ONLY=1; source "{W1_BUILD_SH}"; '
            f'raw="$(cat)"; check_spm_linger_gate "$raw" "{spm_exists}" "{linger}"'
        )
        return subprocess.run(["bash", "-c", script], input=raw, capture_output=True, text=True)

    # 1. spm account absent -> explicit [SKIP], rc 0.
    r_absent = _run_gate(failed_doc, "0", linger_file)
    assert r_absent.returncode == 0
    assert "[SKIP]" in r_absent.stdout

    # 2. spm exists without linger file -> explicit [SKIP] (never silent), rc 0.
    r_no_linger = _run_gate(failed_doc, "1", linger_file)
    assert r_no_linger.returncode == 0
    assert "[SKIP]" in r_no_linger.stdout
    assert "without linger" in r_no_linger.stdout

    # 3. spm exists with linger file + spm-postgres active -> [PASS], rc 0.
    linger_file.write_text("", encoding="ascii")
    r_pass = _run_gate(active_doc, "1", linger_file)
    assert r_pass.returncode == 0
    assert "[PASS]" in r_pass.stdout

    # 4. spm exists with linger file + spm-postgres failed -> [FAIL], rc 1.
    r_fail = _run_gate(failed_doc, "1", linger_file)
    assert r_fail.returncode == 1
    assert "[FAIL]" in r_fail.stderr
