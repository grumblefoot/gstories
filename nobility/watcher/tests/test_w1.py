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


# --- 2. spm-postgres 3 s timeout, 4096 B cap, and adversarial NRestarts (W-R4, B2) --------------


def test_spm_postgres_timeout_and_garbage_clamping() -> None:
    fake_pw = pwd.struct_passwd(("spm", "x", 986, 986, "", "/var/lib/spm", "/usr/sbin/nologin"))
    seen_timeouts: list[float] = []
    seen_caps: list[int | None] = []

    def timeout_runner(cmd, *, timeout=5.0, max_stdout_bytes=None, **kwargs):
        seen_timeouts.append(timeout)
        seen_caps.append(max_stdout_bytes)
        raise subprocess.TimeoutExpired(cmd=cmd, timeout=timeout)

    res = status_mod.query_spm_postgres(timeout_runner, spm_pw=fake_pw)
    assert seen_timeouts == [3.0]
    assert seen_caps == [4096]
    assert res == {"active": "failed", "sub": "unknown", "restarts": 0}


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
def test_spm_postgres_rejects_adversarial_nrestarts(bad_nrestarts: str) -> None:
    fake_pw = pwd.struct_passwd(("spm", "x", 986, 986, "", "/var/lib/spm", "/usr/sbin/nologin"))

    def hostile_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout=f"LoadState=loaded\nActiveState=active\nSubState=running\nNRestarts={bad_nrestarts}\n",
            stderr="",
        )

    assert status_mod.query_spm_postgres(hostile_runner, spm_pw=fake_pw) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }
    # System unit parser must also clamp cleanly without crashing.
    sys_res = status_mod._query_system_unit("stfront.service", hostile_runner)
    assert sys_res["restarts"] == 0


def test_spm_postgres_valid_max_uint32_and_oversized_stdout() -> None:
    fake_pw = pwd.struct_passwd(("spm", "x", 986, 986, "", "/var/lib/spm", "/usr/sbin/nologin"))

    def max_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd,
            0,
            stdout="LoadState=loaded\nActiveState=active\nSubState=running\nNRestarts=4294967295\n",
            stderr="",
        )

    assert status_mod.query_spm_postgres(max_runner, spm_pw=fake_pw) == {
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

    # Oversized stdout returned by a mock runner also fails closed.
    def huge_runner(cmd, **kwargs):
        return subprocess.CompletedProcess(
            cmd, 0, stdout="LoadState=loaded\nActiveState=active\nSubState=running\n" + "X" * 5000, stderr=""
        )

    assert status_mod.query_spm_postgres(huge_runner, spm_pw=fake_pw) == {
        "active": "failed",
        "sub": "unknown",
        "restarts": 0,
    }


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


# --- 4. Anchored kernel error counts & spoof resistance (W-R4, S2, N1) --------------------------


def test_kernel_errors_anchored_and_spoof_resistant() -> None:
    seen_cmd: list[str] = []

    def fake_journal(cmd, **kwargs):
        seen_cmd.extend(cmd)
        # Note: `journalctl -o cat` never prints a `kernel: ` prefix.
        stdout = "\n".join(
            [
                # Real kernel error lines (must match)
                "mce: [Hardware Error]: Machine check events logged",
                "pcieport 0000:00:03.1: AER: Corrected error received",
                "amdgpu 0000:0c:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=1",
                "amdgpu 0000:0c:00.0: amdgpu: GPU reset begin!",
                # Spoofed user-space process names in kernel segfault lines (MUST NOT match)
                "mce[1234]: segfault at 0 ip 00007f sp 00007f error 4 in mce [Hardware Error]",
                "aer:[5678]: segfault at 0 ip 00007f error 4",
                "amdgpugpu reset[99]: segfault at 0 in amdgpu: GPU reset",
                "amdgpu ring timeout[77]: segfault at 0",
                "harmless kernel boot line: pcieport 0000:00:03.1: enabled",
            ]
        )
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    counts = status_mod.collect_kernel_errors(fake_journal)
    assert seen_cmd[0] == "/usr/bin/journalctl"
    assert "_TRANSPORT=kernel" in seen_cmd
    assert counts == {"mce": 1, "aer": 1, "gpu_ring_timeout": 1, "gpu_reset": 1}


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
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="LoadState=loaded\nActiveState=active\nSubState=running\nNRestarts=0\n",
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
        if cmd[0] == "/usr/bin/chronyc":
            return subprocess.CompletedProcess(
                cmd, 0, stdout="12345678,ntp.example,2,1798620000,0.001234,0,0,0,0,0,0,0,0,Normal\n", stderr=""
            )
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
        now_ts=1798620000.0,
        retry_delay_s=0.0,
    )
    assert st["gpus"] == []
    assert st["drops"]["egress_rules_active"] is False
    assert st["time_sync"] == {"synced": False, "offset_ms": None}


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


def test_w1_build_sh_second_apply_preserves_absent_marker(tmp_path: Path) -> None:
    bk = tmp_path / "bk"
    bk.mkdir()
    target = tmp_path / "20-gsmon.conf"
    script = f"""
set -euo pipefail
W1_BK="{bk}" W1_BUILD_LIB_ONLY=1 source "{W1_BUILD_SH}"
save_if_exists "{target}" "20-gsmon.conf"
echo "first-apply" > "{target}"
save_if_exists "{target}" "20-gsmon.conf"
echo "second-apply" > "{target}"
restore_or_remove "{target}" "20-gsmon.conf"
"""
    cp = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert cp.returncode == 0, cp.stderr
    assert (bk / "20-gsmon.conf.absent").exists()
    assert not (bk / "20-gsmon.conf").exists()
    assert not target.exists()
