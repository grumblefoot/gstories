"""Comprehensive offline tests for Bailey B1 (inst, check-egress.sh, uds-relay.py, b1_build.sh).

Runs strictly against scratch paths (BAILEY_TEST_ROOT) with stubbed system tools:
never touches AMDServer, never runs useradd/systemctl/nft/podman against the real host.
Refuses to run as root (euid == 0) because inst/b1_build.sh ignore BAILEY_TEST_ROOT as root.
"""

from __future__ import annotations

import asyncio
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

if os.geteuid() == 0:
    raise SystemExit("refusing to run offline Bailey B1 tests as root (euid == 0)")

BAILEY_DIR = Path(__file__).resolve().parent.parent
B1_DIR = BAILEY_DIR / "b1"
REPO_ROOT = BAILEY_DIR.parent.parent


def _load_module(name: str, path: Path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    loader.exec_module(mod)
    return mod


INST_MOD = _load_module("bailey_inst", B1_DIR / "inst")
RELAY_MOD = _load_module("bailey_uds_relay", B1_DIR / "uds-relay.py")


class TestB1StaticAndTemplates(unittest.TestCase):
    def test_owner_constants_shebang_and_shell_syntax(self) -> None:
        self.assertEqual(INST_MOD.MAX_INSTANCES, 4)
        self.assertEqual(INST_MOD.SPM_MAX_TOKENS_CAP, 1024)
        first_line = (B1_DIR / "inst").read_text(encoding="utf-8").splitlines()[0]
        self.assertEqual(first_line, "#!/usr/bin/python3 -I")
        for script in ("check-egress.sh", "postgres-init-role.sh", "b1_build.sh"):
            res = subprocess.run(["bash", "-n", str(B1_DIR / script)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"{script}: {res.stderr}")
        self.assertEqual(stat.S_IMODE((B1_DIR / "postgres-init-role.sh").stat().st_mode), 0o755)

    def test_egress_patch_applies_cleanly_and_matches_b1_build_rules(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            h1_src = (REPO_ROOT / "amdserver/e8/h1/egress.nft").read_text(encoding="utf-8")
            # 1. Verify egress.nft.patch applies cleanly to amdserver/e8/h1/egress.nft via patch -p1
            target = td_p / "amdserver/e8/h1/egress.nft"
            target.parent.mkdir(parents=True)
            target.write_text(h1_src, encoding="utf-8")
            res = subprocess.run(
                ["patch", "-p1", "-i", str(B1_DIR / "egress.nft.patch")],
                cwd=td_p,
                capture_output=True,
                text=True,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            patched_by_diff = target.read_text(encoding="utf-8")

            # 2. Verify b1_build.sh produces the exact same active nftables rules/sets/include
            post_g1 = h1_src.replace(
                'meta skuid "gsmon" counter drop',
                'meta skuid "gsmon" counter drop\n        meta skuid "gh-front" counter drop',
                1,
            )
            src_post_g1 = td_p / "post_g1.nft"
            dst_post_g1 = td_p / "out_b1.nft"
            src_post_g1.write_text(post_g1, encoding="utf-8")
            run_patch = subprocess.run(
                [
                    "bash",
                    "-c",
                    f'source <(sed -n "/^patch_egress_candidate()/,/^}}/p" "{B1_DIR / "b1_build.sh"}") && '
                    f'patch_egress_candidate "{src_post_g1}" "{dst_post_g1}"',
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(run_patch.returncode, 0, run_patch.stderr)
            patched_by_build = dst_post_g1.read_text(encoding="utf-8")

            for expected_line in (
                "set bailey_uids { type uid; }",
                "set front_ports { type inet_service; }",
                'meta skuid "gh-front" ip daddr 127.0.0.1 tcp dport @front_ports accept',
                "meta skuid @bailey_uids ip daddr 127.0.0.1 tcp dport { 8081, 8082 } accept",
                "meta skuid @bailey_uids counter drop",
                'ip daddr 127.0.0.1 tcp dport { 18001-18099, 19001-19099 } meta skuid != "gh-front" counter drop',
                'include "/etc/nftables/egress.bailey.nft"',
            ):
                self.assertIn(expected_line, patched_by_diff)
                self.assertIn(expected_line, patched_by_build)

    def test_st_config_yaml_has_pinned_keys(self) -> None:
        text = (B1_DIR / "st-config.yaml").read_text(encoding="utf-8")
        for required in (
            "dataRoot: /var/lib/st/data",
            "listen: false",
            "ipv4: 127.0.0.1",
            "port: 8001",
            "whitelistMode: true",
            "enableUserAccounts: false",
            "disableCsrfProtection: false",
            "securityOverride: false",
            "enableCorsProxy: false",
            "allowKeysExposure: false",
            "skipContentCheck: true",
            "enableServerPlugins: false",
            "enableAccessLog: false",
            "allowFullDataBackup: false",
        ):
            self.assertIn(required, text)

    def test_quadlet_rendering_full_and_spm_only(self) -> None:
        full = INST_MOD.render_quadlets(p_st=18001, spm_only=False, event_hash_salt="deadbeef")
        self.assertEqual(
            set(full.keys()),
            {
                "bailey.pod",
                "bailey-postgres.container",
                "bailey-engine.container",
                "bailey-proxy.container",
                "bailey-relay.container",
                "bailey-st.container",
            },
        )
        # p_st published; p_sp NOT published in G2; pasta -T uses bare ports (verified on pasta)
        self.assertIn("PublishPort=127.0.0.1:18001:8001", full["bailey.pod"])
        self.assertNotIn("19001", full["bailey.pod"])
        self.assertIn("--no-map-gw", full["bailey.pod"])
        self.assertIn("-T,8081,-T,8082", full["bailey.pod"])
        self.assertNotIn("-T,127.0.0.1/", full["bailey.pod"])
        # Quoted POSTGRES_INITDB_ARGS (R4 Note 7)
        self.assertIn(
            'Environment="POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=reject"',
            full["bailey-postgres.container"],
        )
        # pg_admin ONLY in Postgres
        self.assertIn("pg_admin", full["bailey-postgres.container"])
        for other in ("bailey-engine.container", "bailey-proxy.container", "bailey-relay.container", "bailey-st.container"):
            self.assertNotIn("pg_admin", full[other])
        # Keep keys ONLY in proxy
        self.assertIn("backend_key", full["bailey-proxy.container"])
        self.assertIn("SPM_MAX_TOKENS_CAP=1024", full["bailey-proxy.container"])
        self.assertIn("SPM_UNIX_SOCKET=/run/bailey/proxy/proxy.sock", full["bailey-proxy.container"])
        self.assertIn("SPM_EVENT_LOG_NO_CREATE=1", full["bailey-proxy.container"])
        for other in ("bailey-postgres.container", "bailey-engine.container", "bailey-relay.container", "bailey-st.container"):
            self.assertNotIn("backend_key", full[other])
            self.assertNotIn("embedding_key", full[other])
        # Relay hardening
        self.assertIn("HealthCmd=none", full["bailey-relay.container"])
        self.assertIn("--memory=64m --memory-swap=64m", full["bailey-relay.container"])
        # ST mounts: all 20 curated library dirs + _uploads
        for sub in INST_MOD.CURATED_LIBRARY_MOUNTS:
            self.assertIn(f"/var/lib/bailey/library/{sub}:/var/lib/st/data/default-user/{sub}:ro", full["bailey-st.container"])
        self.assertIn("/var/lib/bailey/library/_uploads:/var/lib/st/data/_uploads:ro", full["bailey-st.container"])

        # --spm-only omits bailey-st.container and PublishPort
        spm_only = INST_MOD.render_quadlets(p_st=None, spm_only=True, event_hash_salt="deadbeef")
        self.assertNotIn("bailey-st.container", spm_only)
        self.assertNotIn("PublishPort=", spm_only["bailey.pod"])


class TestCheckEgressScript(unittest.TestCase):
    def _run_check(self, td: Path, uid_arg: str, present_uid: bool, drop_before_lo: bool) -> subprocess.CompletedProcess[str]:
        bin_dir = td / "bin"
        bin_dir.mkdir(exist_ok=True)
        nft_stub = bin_dir / "nft"
        if drop_before_lo:
            chain = (
                "table inet egress {\n"
                "  chain output {\n"
                "    meta skuid @bailey_uids counter packets 0 bytes 0 drop\n"
                '    oifname "lo" accept\n'
                "  }\n"
                "}\n"
            )
        else:
            chain = (
                "table inet egress {\n"
                "  chain output {\n"
                '    oifname "lo" accept\n'
                "    meta skuid @bailey_uids counter packets 0 bytes 0 drop\n"
                "  }\n"
                "}\n"
            )
        nft_stub.write_text(
            f"""#!/usr/bin/env python3
import sys
args = sys.argv[1:]
if args[:4] == ["get", "element", "inet", "egress"]:
    sys.exit(0 if {present_uid!r} else 1)
if args[:4] == ["-nn", "list", "chain", "inet"]:
    print({chain!r})
    sys.exit(0)
sys.exit(2)
""",
            encoding="utf-8",
        )
        os.chmod(nft_stub, 0o755)
        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"
        return subprocess.run(
            ["bash", str(B1_DIR / "check-egress.sh"), uid_arg],
            env=env,
            capture_output=True,
            text=True,
        )

    def test_check_egress_validates_membership_and_rule_order(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td)
            self.assertEqual(self._run_check(p, "2001", True, True).returncode, 0)
            self.assertNotEqual(self._run_check(p, "2001", False, True).returncode, 0)
            res = self._run_check(p, "2001", True, False)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("not before", res.stderr)
            self.assertNotEqual(self._run_check(p, "0", True, True).returncode, 0)
            self.assertNotEqual(self._run_check(p, "abc", True, True).returncode, 0)


class TestUdsRelay(unittest.TestCase):
    def test_relay_streams_flushes_eof_enforces_cap_and_aborts_on_client_disconnect(self) -> None:
        async def run_scenario() -> None:
            with tempfile.TemporaryDirectory() as td:
                uds_path = str(Path(td) / "proxy.sock")
                hold_event = asyncio.Event()
                proxy_saw_abort = asyncio.Event()

                async def echo_uds(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                    data = await reader.read(4096)
                    if data == b"ABORT_TEST":
                        # Wait for client disconnect to close our UDS connection
                        more = await reader.read(4096)
                        if more == b"":
                            proxy_saw_abort.set()
                        writer.close()
                        await writer.wait_closed()
                        return
                    if data == b"HOLD":
                        await hold_event.wait()
                    writer.write(b"ECHO:" + data)
                    await writer.drain()
                    writer.close()
                    await writer.wait_closed()

                uds_srv = await asyncio.start_unix_server(echo_uds, path=uds_path)
                relay = RELAY_MOD.UdsRelay(host="127.0.0.1", port=0, unix_path=uds_path, max_conns=2)
                port = await relay.start()
                try:
                    # 1. Normal request/response + clean proxy EOF flush
                    r, w = await asyncio.open_connection("127.0.0.1", port)
                    w.write(b"hello-bailey")
                    await w.drain()
                    resp = await r.read()
                    self.assertEqual(resp, b"ECHO:hello-bailey")
                    w.close()
                    await w.wait_closed()

                    # 2. Client disconnect immediately aborts proxy UDS connection (B1 R1-10)
                    ra, wa = await asyncio.open_connection("127.0.0.1", port)
                    wa.write(b"ABORT_TEST")
                    await wa.drain()
                    await asyncio.sleep(0.05)
                    wa.close()
                    await wa.wait_closed()
                    await asyncio.wait_for(proxy_saw_abort.wait(), timeout=2.0)

                    # 3. Enforce MAX_CONNS=2: hold 2 connections, 3rd closes immediately
                    r1, w1 = await asyncio.open_connection("127.0.0.1", port)
                    w1.write(b"HOLD")
                    await w1.drain()
                    r2, w2 = await asyncio.open_connection("127.0.0.1", port)
                    w2.write(b"HOLD")
                    await w2.drain()
                    await asyncio.sleep(0.05)

                    r3, w3 = await asyncio.open_connection("127.0.0.1", port)
                    data3 = await asyncio.wait_for(r3.read(16), timeout=2.0)
                    self.assertEqual(data3, b"")
                    w3.close()

                    hold_event.set()
                    self.assertEqual(await r1.read(), b"ECHO:HOLD")
                    self.assertEqual(await r2.read(), b"ECHO:HOLD")
                    w1.close()
                    w2.close()
                finally:
                    await relay.stop()
                    uds_srv.close()
                    await uds_srv.wait_closed()

        asyncio.run(run_scenario())


class TestInstLifecycleAndRound5(unittest.TestCase):
    """Exercises `inst` end-to-end against scratch BAILEY_TEST_ROOT with stubbed system commands."""

    def _make_env(self, td: Path) -> dict[str, Path]:
        root = td / "root"
        bin_dir = td / "bin"
        state_dir = td / "state"
        root.mkdir()
        bin_dir.mkdir()
        state_dir.mkdir()

        # Base host files inside BAILEY_TEST_ROOT
        (root / "etc/bailey").mkdir(parents=True)
        (root / "etc/bailey/instances.json").write_text('{"instances": []}\n', encoding="utf-8")
        (root / "etc/gatehouse").mkdir(parents=True)
        (root / "etc/gatehouse/front.json").write_text(
            json.dumps({"user_upstreams": {}, "spm_upstreams": {}}, indent=2) + "\n",
            encoding="utf-8",
        )
        (root / "etc/nftables").mkdir(parents=True)
        (root / "etc/nftables/egress.bailey.nft").write_text(
            "# Managed by /usr/local/sbin/inst (Plan E7b step G2, Bailey).\n"
            "# Valid when empty; included after table inet egress in /etc/nftables/egress.nft.\n",
            encoding="utf-8",
        )
        (root / "etc/nftables/egress.nft").write_text(
            'table inet egress {\n  set bailey_uids { type uid; }\n  set front_ports { type inet_service; }\n  chain output {\n    meta skuid "gh-front" counter drop\n    oifname "lo" accept\n  }\n}\ninclude "/etc/nftables/egress.bailey.nft"\n',
            encoding="utf-8",
        )
        (root / "etc/passwd").write_text("root:x:0:0:root:/root:/bin/bash\n", encoding="utf-8")
        (root / "etc/subuid").write_text("osmon:100000:65536\n", encoding="utf-8")
        (root / "etc/subgid").write_text("osmon:100000:65536\n", encoding="utf-8")
        # Real AMDServer keep secret paths (B1 R1-1)
        (root / "etc/gstories/secrets").mkdir(parents=True)
        (root / "etc/gstories/secrets/llm_chat.key").write_text("test-backend-key\n", encoding="utf-8")
        (root / "etc/gstories/secrets/llm_embed.key").write_text("test-embed-key\n", encoding="utf-8")
        (root / "var/lib/bailey/users").mkdir(parents=True)
        (root / "var/log/journal/machine1").mkdir(parents=True)
        (root / "usr/local/libexec/bailey").mkdir(parents=True)
        ce = root / "usr/local/libexec/bailey/check-egress.sh"
        ce.write_text((B1_DIR / "check-egress.sh").read_text(encoding="utf-8"), encoding="utf-8")
        os.chmod(ce, 0o755)

        stub_state = state_dir / "stub_state.json"
        stub_state.write_text(
            json.dumps(
                {
                    "next_uid": 2001,
                    "bailey_uids": [],
                    "front_ports": [],
                    "active_units": ["gatehouse-front.service"],
                    "user_active_services": {},
                    "front_state": "active",
                    "front_pid": 5000,
                    "front_restarts": 0,
                    "front_fail_mode": "none",  # none | immediate | delayed_exit78 | fail_once
                    "front_show_count_since_restart": 0,
                    "linger": [],
                    "nft_c_fail": "none",  # none | pre | post | all
                    "nft_c_calls": 0,
                    "nft_sets_removed": False,
                    "nft_table_fail": False,
                    "fail_systemd_run_match": "",
                    "sleep_systemd_run_match": "",
                    "refuse_stop_unit": "",
                    "show_fail_unit": "",
                    "show_state_override": {},
                    "slice_delay_polls": 0,
                    "slice_needs_sigkill": False,
                    "fail_enable_linger": False,
                    "hang_cmd": "",
                    "log": [],
                }
            ),
            encoding="utf-8",
        )

        self._write_stubs(bin_dir, root, stub_state)
        return {"root": root, "bin": bin_dir, "state": stub_state}

    def _write_stubs(self, bin_dir: Path, root: Path, stub_state: Path) -> None:
        helper = f"""
import json, os, sys, time
from pathlib import Path
ROOT = Path({str(root)!r})
STATE_P = Path({str(stub_state)!r})
def load_st(): return json.loads(STATE_P.read_text())
def save_st(s): STATE_P.write_text(json.dumps(s))
"""
        # useradd
        (bin_dir / "useradd").write_text(
            f"#!/usr/bin/env python3\n{helper}\n"
            "acct = sys.argv[-1]\n"
            "home = sys.argv[sys.argv.index('--home-dir') + 1]\n"
            "st = load_st()\n"
            "uid = st['next_uid']; st['next_uid'] += 1\n"
            "st['log'].append(['useradd', acct, uid])\n"
            "save_st(st)\n"
            "Path(home).mkdir(parents=True, exist_ok=True)\n"
            "pw = ROOT / 'etc/passwd'\n"
            "pw.write_text(pw.read_text() + f'{acct}:x:{uid}:{uid}::{home}:/sbin/nologin\\n')\n",
            encoding="utf-8",
        )
        # userdel
        (bin_dir / "userdel").write_text(
            f"#!/usr/bin/env python3\n{helper}\n"
            "acct = sys.argv[-1]\n"
            "st = load_st(); st['log'].append(['userdel', acct]); save_st(st)\n"
            "pw = ROOT / 'etc/passwd'\n"
            "lines = [l for l in pw.read_text().splitlines() if not l.startswith(acct + ':')]\n"
            "pw.write_text('\\n'.join(lines) + '\\n')\n",
            encoding="utf-8",
        )
        # passwd
        (bin_dir / "passwd").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
        # journalctl
        (bin_dir / "journalctl").write_text(
            f"#!/usr/bin/env python3\n{helper}\n"
            "st = load_st(); st['log'].append(['journalctl'] + sys.argv[1:]); save_st(st)\n",
            encoding="utf-8",
        )
        # loginctl
        (bin_dir / "loginctl").write_text(
            f"#!/usr/bin/env python3\n{helper}\n"
            "st = load_st()\n"
            "if st.get('hang_cmd') == 'loginctl': time.sleep(5)\n"
            "act, acct = sys.argv[1], sys.argv[2]\n"
            "st['log'].append(['loginctl', act, acct])\n"
            "if act == 'enable-linger' and st.get('fail_enable_linger'):\n"
            "  save_st(st); sys.exit(1)\n"
            "if act == 'enable-linger' and acct not in st['linger']: st['linger'].append(acct)\n"
            "if act == 'disable-linger' and acct in st['linger']: st['linger'].remove(acct)\n"
            "save_st(st)\n",
            encoding="utf-8",
        )
        # systemctl (accurate ActiveState/MainPID/NRestarts, reset-failed, try-restart no-op on failed, --user tracking)
        (bin_dir / "systemctl").write_text(
            f"#!/usr/bin/env python3\n{helper}\n"
            "st = load_st(); args = sys.argv[1:]\n"
            "st['log'].append(['systemctl'] + args)\n"
            "if args[:1] == ['--user']:\n"
            "  mach = next((a.split('=',1)[1].rstrip('@') for a in args if a.startswith('--machine=')), '')\n"
            "  svcs = st['user_active_services'].setdefault(mach, [])\n"
            "  if 'start' in args:\n"
            "    u = args[-1]\n"
            "    if u not in svcs: svcs.append(u)\n"
            "    save_st(st); sys.exit(0)\n"
            "  if 'is-active' in args:\n"
            "    u = args[-1]\n"
            "    save_st(st); sys.exit(0 if u in svcs else 3)\n"
            "  save_st(st); sys.exit(0)\n"
            "if 'gatehouse-front.service' in args:\n"
            "  mode = st.get('front_fail_mode', 'none')\n"
            "  if 'show' in args:\n"
            "    if '--value' in args: sys.exit(2)\n"
            "    if st.get('front_restarted_in_delayed'):\n"
            "      st['front_show_count_since_restart'] = st.get('front_show_count_since_restart', 0) + 1\n"
            "      if st['front_show_count_since_restart'] >= 2:\n"
            "        st['front_state'] = 'failed'\n"
            "        st['front_pid'] = 0\n"
            "        st['front_restarted_in_delayed'] = False\n"
            "    save_st(st)\n"
            "    # Emit in systemd service-first Key=Value order (MainPID, NRestarts, ActiveState)\n"
            "    print(f'MainPID={st[\"front_pid\"]}')\n"
            "    print(f'NRestarts={st[\"front_restarts\"]}')\n"
            "    print(f'ActiveState={st[\"front_state\"]}')\n"
            "    sys.exit(0)\n"
            "  if 'reset-failed' in args:\n"
            "    if st['front_state'] == 'failed': st['front_state'] = 'inactive'\n"
            "    save_st(st); sys.exit(0)\n"
            "  if 'restart' in args:\n"
            "    st['front_show_count_since_restart'] = 0\n"
            "    st['front_restarted_in_delayed'] = False\n"
            "    if mode == 'immediate':\n"
            "      st['front_state'] = 'failed'; st['front_pid'] = 0; save_st(st); sys.exit(1)\n"
            "    if mode == 'fail_once':\n"
            "      st['front_fail_mode'] = 'none'\n"
            "      st['front_state'] = 'failed'; st['front_pid'] = 0; save_st(st); sys.exit(1)\n"
            "    if mode == 'delayed_exit78':\n"
            "      if st['front_state'] == 'inactive':\n"
            "        st['front_fail_mode'] = 'none'\n"
            "      else:\n"
            "        st['front_restarted_in_delayed'] = True\n"
            "      st['front_state'] = 'active'; st['front_pid'] = st.get('front_pid', 5000) + 1\n"
            "      save_st(st); sys.exit(0)\n"
            "    st['front_state'] = 'active'; st['front_pid'] = st.get('front_pid', 5000) + 1\n"
            "    save_st(st); sys.exit(0)\n"
            "  if 'try-restart' in args:\n"
            "    if st['front_state'] != 'active': save_st(st); sys.exit(0)\n"
            "    st['front_pid'] = st.get('front_pid', 5000) + 1; save_st(st); sys.exit(0)\n"
            "  if 'is-active' in args:\n"
            "    save_st(st); sys.exit(0 if st['front_state'] == 'active' else 3)\n"
            "if args[:1] == ['show']:\n"
            "  u = args[1]\n"
            "  if st.get('show_fail_unit') == u:\n"
            "    save_st(st); sys.exit(1)\n"
            "  if u in st.get('show_state_override', {}):\n"
            "    print(f'ActiveState={st[\"show_state_override\"][u]}')\n"
            "    save_st(st); sys.exit(0)\n"
            "  if u.startswith('user-') and u.endswith('.slice'):\n"
            "    if st.get('slice_needs_sigkill'):\n"
            "      print('ActiveState=active'); save_st(st); sys.exit(0)\n"
            "    if st.get('slice_delay_polls', 0) > 0:\n"
            "      st['slice_delay_polls'] -= 1\n"
            "      print('ActiveState=active'); save_st(st); sys.exit(0)\n"
            "    print('ActiveState=inactive'); save_st(st); sys.exit(0)\n"
            "  print(f'ActiveState={\"active\" if u in st[\"active_units\"] else \"inactive\"}')\n"
            "  save_st(st); sys.exit(0)\n"
            "if args[:1] == ['kill']:\n"
            "  if st.get('slice_needs_sigkill') and '--signal=SIGKILL' in args:\n"
            "    st['slice_needs_sigkill'] = False\n"
            "  save_st(st); sys.exit(0)\n"
            "if args[:1] == ['start']:\n"
            "  u = args[1]\n"
            "  if u not in st['active_units']: st['active_units'].append(u)\n"
            "elif args[:1] == ['stop']:\n"
            "  u = args[1]\n"
            "  if st.get('refuse_stop_unit') == u:\n"
            "    save_st(st); sys.exit(1)\n"
            "  if u in st['active_units']: st['active_units'].remove(u)\n"
            "elif args[:2] == ['is-active', '--quiet']:\n"
            "  u = args[2]; save_st(st); sys.exit(0 if u in st['active_units'] else 3)\n"
            "save_st(st)\n",
            encoding="utf-8",
        )
        # systemd-run
        (bin_dir / "systemd-run").write_text(
            f"#!/usr/bin/env python3\n{helper}\n"
            "st = load_st(); args = sys.argv[1:]\n"
            "st['log'].append(['systemd-run'] + args); save_st(st)\n"
            "pat = st.get('fail_systemd_run_match', '')\n"
            "if pat and any(pat in a for a in args): sys.exit(1)\n"
            "spat = st.get('sleep_systemd_run_match', '')\n"
            "if spat and any(spat in a for a in args):\n"
            "  (ROOT / 'sleep_marker').write_text('sleeping')\n"
            "  time.sleep(5)\n"
            "if 'head' in args and '/var/lib/postgresql/data/postmaster.pid' in args:\n"
            "  print('1')\n"
            "sys.exit(0)\n",
            encoding="utf-8",
        )
        # nft
        (bin_dir / "nft").write_text(
            f"#!/usr/bin/env python3\n{helper}\nimport re\n"
            "st = load_st(); args = sys.argv[1:]\n"
            "if args[:2] == ['-c', '-f']:\n"
            "  st['nft_c_calls'] = st.get('nft_c_calls', 0) + 1\n"
            "  mode = st.get('nft_c_fail', 'none')\n"
            "  save_st(st)\n"
            "  if mode == 'all': sys.exit(1)\n"
            "  if mode == 'pre' and '.egress.nft.check.' in args[2]: sys.exit(1)\n"
            "  if mode == 'post' and args[2].endswith('/etc/nftables/egress.nft'): sys.exit(1)\n"
            "  sys.exit(0 if Path(args[2]).is_file() else 1)\n"
            "if args[:4] == ['add', 'element', 'inet', 'egress']:\n"
            "  sname, elem = args[4], int(re.search(r'\\d+', args[5]).group())\n"
            "  if elem not in st[sname]: st[sname].append(elem)\n"
            "  save_st(st); sys.exit(0)\n"
            "if args[:4] == ['delete', 'element', 'inet', 'egress']:\n"
            "  sname, elem = args[4], int(re.search(r'\\d+', args[5]).group())\n"
            "  if elem in st[sname]: st[sname].remove(elem)\n"
            "  save_st(st); sys.exit(0)\n"
            "if args[:4] == ['get', 'element', 'inet', 'egress']:\n"
            "  if st.get('nft_sets_removed'): sys.exit(1)\n"
            "  sname, elem = args[4], int(re.search(r'\\d+', args[5]).group())\n"
            "  sys.exit(0 if elem in st[sname] else 1)\n"
            "if args[:4] == ['-nn', 'list', 'set', 'inet']:\n"
            "  if st.get('nft_sets_removed'): sys.exit(1)\n"
            "  sname = args[5]\n"
            "  elems = ', '.join(str(x) for x in st[sname])\n"
            "  print(f'set {sname} {{ elements = {{ {elems} }} }}' if elems else f'set {sname} {{}}')\n"
            "  sys.exit(0)\n"
            "if args[:4] == ['-nn', 'list', 'table', 'inet']:\n"
            "  if st.get('nft_table_fail'): sys.exit(1)\n"
            "  if st.get('nft_sets_removed'):\n"
            "    print('table inet egress {\\n  chain output {\\n    oifname \"lo\" accept\\n  }\\n}')\n"
            "  else:\n"
            "    print('table inet egress {\\n  set bailey_uids { type uid; }\\n  set front_ports { type inet_service; }\\n}')\n"
            "  sys.exit(0)\n"
            "if args[:4] == ['-nn', 'list', 'chain', 'inet']:\n"
            "  print('table inet egress {\\n  chain output {\\n    meta skuid @bailey_uids counter packets 0 bytes 0 drop\\n    oifname \"lo\" accept\\n  }\\n}')\n"
            "  sys.exit(0)\n"
            "sys.exit(2)\n",
            encoding="utf-8",
        )
        for p in bin_dir.iterdir():
            os.chmod(p, 0o755)

    def _run_inst(self, fx: dict[str, Path], *args: str, extra_env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["BAILEY_TEST_ROOT"] = str(fx["root"])
        env["BAILEY_TEST_FRONT_WAIT_S"] = "0.05"
        env["BAILEY_TEST_DELETE_POLL_S"] = "0.15"
        env["PATH"] = f"{fx['bin']}:{env.get('PATH', '')}"
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["python3", "-I", str(B1_DIR / "inst"), *args],
            env=env,
            capture_output=True,
            text=True,
        )

    def test_full_lifecycle_front_recovery_and_journal_order(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # 1. Create u_aaaaaaaa (slot 1, uid 2001, p_st 18001, reserved p_sp 19001)
            pid_before_create = json.loads(fx["state"].read_text())["front_pid"]
            res = self._run_inst(fx, "create", "u_aaaaaaaa")
            self.assertEqual(res.returncode, 0, res.stderr)
            pid_after_create = json.loads(fx["state"].read_text())["front_pid"]
            self.assertGreater(pid_after_create, pid_before_create, "create must restart gatehouse-front")
            inst_doc = json.loads((root / "etc/bailey/instances.json").read_text())
            self.assertEqual(len(inst_doc["instances"]), 1)
            row = inst_doc["instances"][0]
            self.assertEqual(row["state"], "active")
            self.assertEqual(row["p_st"], 18001)
            self.assertEqual(row["p_sp"], 19001)

            # inst check passes
            chk = self._run_inst(fx, "check")
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

            # Repeated create on active returns 0 idempotently
            self.assertEqual(self._run_inst(fx, "create", "u_aaaaaaaa").returncode, 0)

            # R5-2 & B1 R1-6: start on healthy active (all services up) is a clean no-op
            st_before = json.loads(fx["state"].read_text())
            log_len_before = len(st_before["log"])
            self.assertEqual(self._run_inst(fx, "start", "u_aaaaaaaa").returncode, 0)
            st_after = json.loads(fx["state"].read_text())
            new_cmds = st_after["log"][log_len_before:]
            self.assertFalse(any("start" in c for c in new_cmds))

            # B1 R1-6: if bailey-postgres.service dies while user@ is still up, start repairs ONLY missing service
            st_after["user_active_services"]["bu-aaaaaaaa"].remove("bailey-postgres.service")
            fx["state"].write_text(json.dumps(st_after))
            log_len_before = len(st_after["log"])
            self.assertEqual(self._run_inst(fx, "start", "u_aaaaaaaa").returncode, 0)
            st_repaired = json.loads(fx["state"].read_text())
            self.assertIn("bailey-postgres.service", st_repaired["user_active_services"]["bu-aaaaaaaa"])
            repaired_starts = [c for c in st_repaired["log"][log_len_before:] if c[:2] == ["systemctl", "--user"] and "start" in c]
            self.assertEqual(len(repaired_starts), 1)
            self.assertEqual(repaired_starts[0][-1], "bailey-postgres.service")

            # Stop removes from front.json, restarts gatehouse-front, and disables linger
            pid_before_stop = json.loads(fx["state"].read_text())["front_pid"]
            self.assertEqual(self._run_inst(fx, "stop", "u_aaaaaaaa").returncode, 0)
            self.assertGreater(json.loads(fx["state"].read_text())["front_pid"], pid_before_stop, "stop must restart gatehouse-front")
            fdoc = json.loads((root / "etc/gatehouse/front.json").read_text())
            self.assertEqual(fdoc["user_upstreams"], {})

            # R5-1: start refuses if drop-in is missing
            dropin = root / f"etc/systemd/system/user@{row['uid']}.service.d/bailey.conf"
            saved_dropin = dropin.read_text()
            dropin.unlink()
            res = self._run_inst(fx, "start", "u_aaaaaaaa")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("missing fail-closed drop-in", res.stderr)
            dropin.write_text(saved_dropin)

            # B1 R1-2: delayed exit-78 on gatehouse-front caught by stability poll, recovers via reset-failed+restart
            st = json.loads(fx["state"].read_text())
            st["front_fail_mode"] = "delayed_exit78"
            fx["state"].write_text(json.dumps(st))
            res = self._run_inst(fx, "start", "u_aaaaaaaa")
            self.assertNotEqual(res.returncode, 0)
            st = json.loads(fx["state"].read_text())
            self.assertEqual(st["front_state"], "active")
            self.assertIn(["systemctl", "reset-failed", "gatehouse-front.service"], st["log"])
            inst_doc = json.loads((root / "etc/bailey/instances.json").read_text())
            self.assertEqual(inst_doc["instances"][0]["state"], "stopped")
            fdoc = json.loads((root / "etc/gatehouse/front.json").read_text())
            self.assertEqual(fdoc["user_upstreams"], {})

            # Clean start succeeds
            self.assertEqual(self._run_inst(fx, "start", "u_aaaaaaaa").returncode, 0)

            # B1 R1-5 & R1-12: stop with front failing keeps reduced front.json, stops instance, and exits non-zero
            st = json.loads(fx["state"].read_text())
            st["front_fail_mode"] = "immediate"
            fx["state"].write_text(json.dumps(st))
            res_stop = self._run_inst(fx, "stop", "u_aaaaaaaa")
            self.assertNotEqual(res_stop.returncode, 0)
            fdoc = json.loads((root / "etc/gatehouse/front.json").read_text())
            self.assertEqual(fdoc["user_upstreams"], {})  # reduced file KEPT, not restored!
            st = json.loads(fx["state"].read_text())
            self.assertNotIn(f"user@{row['uid']}.service", st["active_units"])
            st["front_fail_mode"] = "none"
            st["front_state"] = "active"
            fx["state"].write_text(json.dumps(st))

            # Clean start then test delete with journal cleanup strictly BEFORE userdel (B1 R1-12)
            self.assertEqual(self._run_inst(fx, "start", "u_aaaaaaaa").returncode, 0)
            jdir = root / "var/log/journal/machine1"
            (jdir / f"user-{row['uid']}.journal").write_bytes(b"j1")
            (jdir / f"user-{row['uid']}@abc.journal~").write_bytes(b"j2")
            (jdir / f"user-{row['uid']}0.journal").write_bytes(b"other-user")

            pid_before_del = json.loads(fx["state"].read_text())["front_pid"]
            res = self._run_inst(fx, "delete", "u_aaaaaaaa")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertGreater(json.loads(fx["state"].read_text())["front_pid"], pid_before_del, "delete must restart gatehouse-front")
            self.assertFalse((jdir / f"user-{row['uid']}.journal").exists())
            self.assertFalse((jdir / f"user-{row['uid']}@abc.journal~").exists())
            self.assertTrue((jdir / f"user-{row['uid']}0.journal").exists())
            st = json.loads(fx["state"].read_text())
            j_idx = next(i for i, c in enumerate(st["log"]) if c == ["journalctl", "--rotate"])
            ud_idx = next(i for i, c in enumerate(st["log"]) if c == ["userdel", "bu-aaaaaaaa"])
            self.assertLess(j_idx, ud_idx, "journal cleanup must happen before userdel")
            self.assertEqual(json.loads((root / "etc/bailey/instances.json").read_text())["instances"], [])

    def test_create_missing_keys_uid_collision_and_failed_create_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # 1. Missing keep key fails BEFORE useradd (B1 R1-1)
            (root / "etc/gstories/secrets/llm_chat.key").unlink()
            res = self._run_inst(fx, "create", "u_aaaaaaaa")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("missing keep keys", res.stderr)
            st = json.loads(fx["state"].read_text())
            self.assertFalse(any(c[0] == "useradd" for c in st["log"]))
            (root / "etc/gstories/secrets/llm_chat.key").write_text("test-backend-key\n")

            # 2. Failed-create cleanup: fail during spm init -> _delete_unlocked removes account, home, row (B1 R1-12)
            st["fail_systemd_run_match"] = "init"
            fx["state"].write_text(json.dumps(st))
            res = self._run_inst(fx, "create", "u_bbbbbbbb")
            self.assertNotEqual(res.returncode, 0)
            self.assertEqual(json.loads((root / "etc/bailey/instances.json").read_text())["instances"], [])
            self.assertFalse((root / "var/lib/bailey/users/bu-bbbbbbbb").exists())
            self.assertNotIn("bu-bbbbbbbb", (root / "etc/passwd").read_text())
            st = json.loads(fx["state"].read_text())
            st["fail_systemd_run_match"] = ""
            fx["state"].write_text(json.dumps(st))

            # 3. Create refuses a UID already recorded on another row (B1 R1-12 & R2-3)
            #    and cleanup MUST NOT touch the other row's drop-in or journal!
            existing_dropin = root / "etc/systemd/system/user@2099.service.d/bailey.conf"
            existing_dropin.parent.mkdir(parents=True, exist_ok=True)
            existing_dropin.write_text("keep-2099\n")
            existing_journal = root / "var/log/journal/machine1/user-2099.journal"
            existing_journal.write_bytes(b"keep-2099")
            (root / "etc/bailey/instances.json").write_text(
                json.dumps(
                    {
                        "instances": [
                            {
                                "user_id": "u_11111111",
                                "slot": 1,
                                "uid": 2099,
                                "p_st": 18001,
                                "p_sp": 19001,
                                "mode": "full",
                                "state": "stopped",
                                "created_at": "2026-12-30T00:00:00Z",
                            }
                        ]
                    }
                )
            )
            st = json.loads(fx["state"].read_text())
            st["next_uid"] = 2099
            fx["state"].write_text(json.dumps(st))
            res = self._run_inst(fx, "create", "u_22222222")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("already recorded on another row", res.stderr)
            # Cleanup removed failed u_22222222 row and kept u_11111111 + its drop-in/journal intact
            self.assertTrue(existing_dropin.exists())
            self.assertTrue(existing_journal.exists())
            rows = json.loads((root / "etc/bailey/instances.json").read_text())["instances"]
            self.assertEqual([r["user_id"] for r in rows], ["u_11111111"])

            # 4. Malformed active row with uid=None is rejected cleanly by load_instances (B1 R2-2)
            (root / "etc/bailey/instances.json").write_text(
                json.dumps(
                    {
                        "instances": [
                            {
                                "user_id": "u_11111111",
                                "slot": 1,
                                "uid": None,
                                "p_st": 18001,
                                "p_sp": 19001,
                                "mode": "full",
                                "state": "active",
                                "created_at": "2026-12-30T00:00:00Z",
                            }
                        ]
                    }
                )
            )
            res_bad_uid = self._run_inst(fx, "stop", "u_11111111")
            self.assertNotEqual(res_bad_uid.returncode, 0)
            self.assertIn("malformed uid", res_bad_uid.stderr)

    def test_delete_keeps_isolation_when_stop_fails_and_sighup_cleans_up_create(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # 1. B1 R4-2: if user@<uid>.service refuses to stop, delete keeps drop-in, bailey_uids, home, subid, and deleting row
            self.assertEqual(self._run_inst(fx, "create", "u_eeeeeeee").returncode, 0)
            row = json.loads((root / "etc/bailey/instances.json").read_text())["instances"][0]
            uid = row["uid"]
            st = json.loads(fx["state"].read_text())
            st["refuse_stop_unit"] = f"user@{uid}.service"
            fx["state"].write_text(json.dumps(st))

            res_del = self._run_inst(fx, "delete", "u_eeeeeeee")
            self.assertNotEqual(res_del.returncode, 0)
            self.assertIn("instance_still_running", res_del.stderr)
            # All isolation MUST remain intact so delete can be retried safely
            self.assertTrue((root / f"etc/systemd/system/user@{uid}.service.d/bailey.conf").is_file())
            self.assertTrue((root / "var/lib/bailey/users/bu-eeeeeeee").is_dir())
            self.assertIn("bu-eeeeeeee:", (root / "etc/subuid").read_text())
            st = json.loads(fx["state"].read_text())
            self.assertIn(uid, st["bailey_uids"])
            rows = json.loads((root / "etc/bailey/instances.json").read_text())["instances"]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["state"], "deleting")

            # Once stop succeeds, retrying delete finishes cleanly
            st["refuse_stop_unit"] = ""
            fx["state"].write_text(json.dumps(st))
            self.assertEqual(self._run_inst(fx, "delete", "u_eeeeeeee").returncode, 0)
            self.assertEqual(json.loads((root / "etc/bailey/instances.json").read_text())["instances"], [])

            # 1b. B1.1 R5-1: systemctl show failure (D-Bus error/timeout) or 'deactivating' MUST count as running (fail-closed)
            self.assertEqual(self._run_inst(fx, "create", "u_eeeeeeee").returncode, 0)
            row = json.loads((root / "etc/bailey/instances.json").read_text())["instances"][0]
            uid = row["uid"]
            st = json.loads(fx["state"].read_text())
            st["show_fail_unit"] = f"user-{uid}.slice"
            fx["state"].write_text(json.dumps(st))
            res_show_err = self._run_inst(fx, "delete", "u_eeeeeeee")
            self.assertNotEqual(res_show_err.returncode, 0)
            self.assertIn("instance_still_running", res_show_err.stderr)
            self.assertTrue((root / f"etc/systemd/system/user@{uid}.service.d/bailey.conf").is_file())

            # B1.1 R5 Note 1: while u_eeeeeeee is stuck in 'deleting', creating another user keeps u_eeeeeeee's uid in egress.bailey.nft
            # (omitting its p_st), and inst check does NOT report extra_bailey_uid for it!
            self.assertEqual(self._run_inst(fx, "create", "u_12345678").returncode, 0)
            bailey_nft_text = (root / "etc/nftables/egress.bailey.nft").read_text()
            self.assertIn(str(uid), bailey_nft_text)
            self.assertNotIn(str(row["p_st"]), bailey_nft_text)
            chk = self._run_inst(fx, "check")
            self.assertNotIn(f"extra_bailey_uid:{uid}", chk.stdout)

            # B1.1 R5-2a: slice delays 2 polls then stops cleanly -> delete succeeds WITHOUT sending SIGKILL
            st = json.loads(fx["state"].read_text())
            st["show_fail_unit"] = ""
            st["slice_delay_polls"] = 2
            log_before = len(st["log"])
            fx["state"].write_text(json.dumps(st))
            res_delay_ok = self._run_inst(fx, "delete", "u_eeeeeeee")
            self.assertEqual(res_delay_ok.returncode, 0, res_delay_ok.stderr)
            st_after = json.loads(fx["state"].read_text())
            self.assertFalse(any("kill" in c for c in st_after["log"][log_before:]), "should not SIGKILL when slice stops during poll")

            # B1.1 R5-2b: slice stays active until SIGKILL -> delete sends SIGKILL, polls again, and succeeds
            st = json.loads(fx["state"].read_text())
            st["slice_needs_sigkill"] = True
            log_before = len(st["log"])
            fx["state"].write_text(json.dumps(st))
            res_kill_ok = self._run_inst(fx, "delete", "u_12345678")
            self.assertEqual(res_kill_ok.returncode, 0, res_kill_ok.stderr)
            st_after = json.loads(fx["state"].read_text())
            self.assertTrue(any("kill" in c and "--signal=SIGKILL" in c for c in st_after["log"][log_before:]))

            # B1.1 R5 Note 2: enable-linger failure during start still runs rollback (disable-linger + stop)
            self.assertEqual(self._run_inst(fx, "create", "u_99999999").returncode, 0)
            self.assertEqual(self._run_inst(fx, "stop", "u_99999999").returncode, 0)
            st = json.loads(fx["state"].read_text())
            st["fail_enable_linger"] = True
            log_before = len(st["log"])
            fx["state"].write_text(json.dumps(st))
            res_st_fail = self._run_inst(fx, "start", "u_99999999")
            self.assertNotEqual(res_st_fail.returncode, 0)
            st_after = json.loads(fx["state"].read_text())
            self.assertIn(["loginctl", "disable-linger", "bu-99999999"], st_after["log"][log_before:])
            st_after["fail_enable_linger"] = False
            fx["state"].write_text(json.dumps(st_after))
            self.assertEqual(self._run_inst(fx, "delete", "u_99999999").returncode, 0)

            # 2. B1 R4-3: SIGHUP mid-create triggers cleanup (removes partial account, home, and row)
            st = json.loads(fx["state"].read_text())
            st["sleep_systemd_run_match"] = "init"
            fx["state"].write_text(json.dumps(st))
            env = os.environ.copy()
            env["BAILEY_TEST_ROOT"] = str(root)
            env["BAILEY_TEST_FRONT_WAIT_S"] = "0.05"
            env["PATH"] = f"{fx['bin']}:{env.get('PATH', '')}"
            proc = subprocess.Popen(
                ["python3", "-I", str(B1_DIR / "inst"), "create", "u_ffffffff"],
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            marker = root / "sleep_marker"
            deadline = time.monotonic() + 5.0
            while not marker.exists() and time.monotonic() < deadline:
                time.sleep(0.05)
            self.assertTrue(marker.exists(), "create never reached sleep point")
            proc.send_signal(signal.SIGHUP)
            _, _ = proc.communicate(timeout=10)
            self.assertNotEqual(proc.returncode, 0)
            self.assertEqual(json.loads((root / "etc/bailey/instances.json").read_text())["instances"], [])
            self.assertFalse((root / "var/lib/bailey/users/bu-ffffffff").exists())
            self.assertNotIn("bu-ffffffff", (root / "etc/passwd").read_text())

    def test_nft_c_both_failure_paths_and_delete_after_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # Pre-rename nft -c failure leaves original egress.bailey.nft untouched
            orig_bailey = (root / "etc/nftables/egress.bailey.nft").read_text()
            st = json.loads(fx["state"].read_text())
            st["nft_c_fail"] = "pre"
            fx["state"].write_text(json.dumps(st))
            res = self._run_inst(fx, "create", "u_cccccccc")
            self.assertNotEqual(res.returncode, 0)
            self.assertEqual((root / "etc/nftables/egress.bailey.nft").read_text(), orig_bailey)

            # Post-rename nft -c failure restores previous egress.bailey.nft
            st = json.loads(fx["state"].read_text())
            st["nft_c_fail"] = "post"
            fx["state"].write_text(json.dumps(st))
            res = self._run_inst(fx, "create", "u_cccccccc")
            self.assertNotEqual(res.returncode, 0)
            self.assertEqual((root / "etc/nftables/egress.bailey.nft").read_text(), orig_bailey)

            # Create normally, then simulate real B1 rollback (egress.nft loses include line AND sets removed from live table)
            # -> delete still exits 0 (B1.1 R5-3)
            st = json.loads(fx["state"].read_text())
            st["nft_c_fail"] = "none"
            fx["state"].write_text(json.dumps(st))
            self.assertEqual(self._run_inst(fx, "create", "u_cccccccc").returncode, 0)
            (root / "etc/nftables/egress.nft").write_text("table inet egress { chain output { oifname \"lo\" accept } }\n")
            st = json.loads(fx["state"].read_text())
            st["nft_sets_removed"] = True
            fx["state"].write_text(json.dumps(st))
            res_del = self._run_inst(fx, "delete", "u_cccccccc")
            self.assertEqual(res_del.returncode, 0, res_del.stderr)
            self.assertFalse((root / "var/lib/bailey/users/bu-cccccccc").exists())
            self.assertEqual(json.loads((root / "etc/bailey/instances.json").read_text())["instances"], [])

            # Real nft error (table unreadable) MUST still fail delete with nft_delete_uid_failed (B1.1 R5-3)
            st = json.loads(fx["state"].read_text())
            st["nft_sets_removed"] = False
            fx["state"].write_text(json.dumps(st))
            (root / "etc/nftables/egress.nft").write_text(
                'table inet egress {\n  set bailey_uids { type uid; }\n  set front_ports { type inet_service; }\n  chain output {\n    meta skuid "gh-front" counter drop\n    oifname "lo" accept\n  }\n}\ninclude "/etc/nftables/egress.bailey.nft"\n'
            )
            self.assertEqual(self._run_inst(fx, "create", "u_cccccccc").returncode, 0)
            st = json.loads(fx["state"].read_text())
            st["nft_sets_removed"] = True
            st["nft_table_fail"] = True
            fx["state"].write_text(json.dumps(st))
            res_del_err = self._run_inst(fx, "delete", "u_cccccccc")
            self.assertNotEqual(res_del_err.returncode, 0)
            self.assertIn("nft_delete_uid_failed", res_del_err.stderr)

    def test_check_reports_all_mismatches_and_extras(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            self.assertEqual(self._run_inst(fx, "create", "u_dddddddd").returncode, 0)
            # Introduce every mismatch inst check should catch (B1 R1-11 & R1-12)
            st = json.loads(fx["state"].read_text())
            st["bailey_uids"] = [9999]  # missing 2001, extra 9999
            st["front_ports"] = [18099]  # missing 18001, extra 18099
            fx["state"].write_text(json.dumps(st))

            (root / "etc/gatehouse/front.json").write_text('{"user_upstreams": {}, "spm_upstreams": {}}\n')
            (root / "etc/nftables/egress.bailey.nft").write_text("# drifted\n")
            (root / "etc/passwd").write_text((root / "etc/passwd").read_text() + "bu-orphan01:x:2999:2999::/tmp:/sbin/nologin\n")
            (root / "var/lib/bailey/users/bu-orphan02").mkdir()
            (root / "etc/systemd/system/user@2001.service.d/bailey.conf").unlink()

            chk = self._run_inst(fx, "check")
            self.assertNotEqual(chk.returncode, 0)
            report = json.loads(chk.stdout)
            issues = set(report["issues"])
            for expected in (
                "egress_bailey_nft_mismatch",
                "orphan_account:bu-orphan01",
                "orphan_home:bu-orphan02",
                "front_upstreams_mismatch",
                "missing_bailey_uid:u_dddddddd",
                "missing_front_port:u_dddddddd",
                "missing_dropin:u_dddddddd",
                "extra_bailey_uid:9999",
                "extra_front_port:18099",
            ):
                self.assertIn(expected, issues, f"missing expected issue {expected} in {issues}")

    def test_timeouts_missing_instances_and_round5_stop_uid_reuse(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # Missing instances.json is an error (B1 R1 Note)
            (root / "etc/bailey/instances.json").unlink()
            res = self._run_inst(fx, "status")
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("missing instances.json", res.stderr)

            # Seed stuck creating/deleting rows & test stop refusal + UID reuse guard
            (root / "etc/bailey/instances.json").write_text(
                json.dumps(
                    {
                        "instances": [
                            {"user_id": "u_11111111", "slot": 1, "uid": 2050, "p_st": 18001, "p_sp": 19001, "mode": "full", "state": "creating", "created_at": "2026-12-30T00:00:00Z"},
                            {"user_id": "u_22222222", "slot": 2, "uid": 2051, "p_st": 18002, "p_sp": 19002, "mode": "full", "state": "deleting", "created_at": "2026-12-30T00:00:00Z"},
                        ]
                    }
                )
            )
            self.assertNotEqual(self._run_inst(fx, "stop", "u_11111111").returncode, 0)
            self.assertNotEqual(self._run_inst(fx, "stop", "u_22222222").returncode, 0)

            pw = root / "etc/passwd"
            pw.write_text(pw.read_text() + "otheruser:x:2051:2051::/home/other:/bin/bash\n")
            other_dropin = root / "etc/systemd/system/user@2051.service.d/bailey.conf"
            other_dropin.parent.mkdir(parents=True)
            other_dropin.write_text("keep-me\n")
            other_journal = root / "var/log/journal/machine1/user-2051.journal"
            other_journal.write_bytes(b"keep-me")

            res = self._run_inst(fx, "delete", "u_22222222")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertTrue(other_dropin.exists())
            self.assertTrue(other_journal.exists())

            # Lock timeout (B1 R1-7)
            lock_p = root / "run/bailey-inst.lock"
            lock_p.parent.mkdir(parents=True, exist_ok=True)
            fd = os.open(lock_p, os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                res_lock = self._run_inst(
                    fx, "stop", "u_11111111", extra_env={"BAILEY_TEST_LOCK_TIMEOUT_S": "0.1"}
                )
                self.assertNotEqual(res_lock.returncode, 0)
                self.assertIn("lock_timeout", res_lock.stderr)
            finally:
                fcntl.flock(fd, fcntl.LOCK_UN)
                os.close(fd)

            # Command timeout during stop does not hang (B1 R1-7)
            (root / "etc/bailey/instances.json").write_text(
                json.dumps(
                    {
                        "instances": [
                            {"user_id": "u_33333333", "slot": 1, "uid": 2060, "p_st": 18001, "p_sp": 19001, "mode": "full", "state": "active", "created_at": "2026-12-30T00:00:00Z"},
                        ]
                    }
                )
            )
            st = json.loads(fx["state"].read_text())
            st["hang_cmd"] = "loginctl"
            fx["state"].write_text(json.dumps(st))
            res_to = self._run_inst(fx, "stop", "u_33333333", extra_env={"BAILEY_TEST_CMD_TIMEOUT_S": "0.2"})
            self.assertNotEqual(res_to.returncode, 0)
            self.assertIn("disable_linger_failed", res_to.stderr)

    def test_cap_spm_only_and_unparseable_instances_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            self.assertEqual(self._run_inst(fx, "create", "--spm-only", "u_00000001").returncode, 0)
            self.assertEqual(self._run_inst(fx, "create", "u_00000002").returncode, 0)
            self.assertEqual(self._run_inst(fx, "create", "u_00000003").returncode, 0)
            self.assertEqual(self._run_inst(fx, "create", "u_00000004").returncode, 0)

            r5 = self._run_inst(fx, "create", "u_00000005")
            self.assertNotEqual(r5.returncode, 0)
            self.assertIn("cap reached", r5.stderr)

            fdoc = json.loads((root / "etc/gatehouse/front.json").read_text())
            self.assertNotIn("u_00000001", fdoc["user_upstreams"])
            self.assertFalse((root / "var/lib/bailey/users/bu-00000001/.config/containers/systemd/bailey-st.container").exists())

            (root / "etc/bailey/instances.json").write_text("{corrupt", encoding="utf-8")
            bad = self._run_inst(fx, "status")
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("unparseable instances.json", bad.stderr)


class TestB1BuildScript(unittest.TestCase):
    def test_b1_build_apply_active_only_deadman_gatehouse_and_rollback_resilience(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            root = td_path / "root"
            bin_dir = td_path / "bin"
            ctl_log = td_path / "ctl.txt"
            run_log = td_path / "systemd_run.txt"
            fail_egress_flag = td_path / "fail_egress"
            root.mkdir()
            bin_dir.mkdir()

            (root / "etc/nftables").mkdir(parents=True)
            h1_egress = (REPO_ROOT / "amdserver/e8/h1/egress.nft").read_text(encoding="utf-8")
            post_g1 = h1_egress.replace(
                'meta skuid "gsmon" counter drop',
                'meta skuid "gsmon" counter drop\n        meta skuid "gh-front" counter drop',
                1,
            )
            (root / "etc/nftables/egress.nft").write_text(post_g1, encoding="utf-8")
            (root / "etc/gatehouse").mkdir(parents=True)
            (root / "etc/gatehouse/front.json").write_text('{"user_upstreams": {}, "spm_upstreams": {}}\n')
            (root / "etc/passwd").write_text("root:x:0:0:root:/root:/bin/bash\n")
            (root / "etc/subuid").write_text("osmon:100000:65536\n")
            (root / "etc/subgid").write_text("osmon:100000:65536\n")
            (root / "var/lib/bailey/users").mkdir(parents=True)

            # Pre-seed instances.json with one active (2001) and one stopped (2002) instance
            (root / "etc/bailey").mkdir(parents=True)
            (root / "etc/bailey/instances.json").write_text(
                json.dumps(
                    {
                        "instances": [
                            {"user_id": "u_aaaaaaaa", "slot": 1, "uid": 2001, "p_st": 18001, "p_sp": 19001, "mode": "full", "state": "active", "created_at": "2026-12-30T00:00:00Z"},
                            {"user_id": "u_bbbbbbbb", "slot": 2, "uid": 2002, "p_st": 18002, "p_sp": 19002, "mode": "full", "state": "stopped", "created_at": "2026-12-30T00:00:00Z"},
                        ]
                    }
                )
            )

            # Stub nft, systemctl, systemd-run
            (bin_dir / "nft").write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "$1" == "-c" && "$2" == "-f" ]]; then test -f "$3"; exit $?; fi\n'
                'if [[ "$1" == "-nn" && "$2" == "list" && "$3" == "set" ]]; then echo "set $6 {}"; exit 0; fi\n'
                "exit 0\n",
                encoding="utf-8",
            )
            (bin_dir / "systemctl").write_text(
                f"#!/usr/bin/env bash\n"
                f'echo "$*" >> {str(ctl_log)!r}\n'
                f'if [[ "$1" == "show" && "$4" == "b1-deadman.service" && -f {str(td_path / "deadman_svc_active")!r} ]]; then echo "ActiveState=active"; exit 0; fi\n'
                f'if [[ "$1" == "show" ]]; then echo "ActiveState=inactive"; exit 0; fi\n'
                f'if [[ "$1" == "is-active" ]]; then exit 0; fi\n'
                f'if [[ "$1" == "restart" && "$2" == "egress-rules.service" && -f {str(fail_egress_flag)!r} ]]; then exit 1; fi\n'
                "exit 0\n",
                encoding="utf-8",
            )
            (bin_dir / "systemd-run").write_text(
                f'#!/usr/bin/env bash\necho "$*" >> {str(run_log)!r}\nexit 0\n',
                encoding="utf-8",
            )
            for p in bin_dir.iterdir():
                os.chmod(p, 0o755)

            env = os.environ.copy()
            env["BAILEY_TEST_ROOT"] = str(root)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

            # 1. Apply succeeds, arms dead-man's switch, starts Gatehouse + active 2001 ONLY (never 2002)
            res = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "apply"], env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertIn("--on-active=5m --unit=b1-deadman", run_log.read_text())
            ctl_lines = ctl_log.read_text().splitlines()
            self.assertIn("start tailscaled.service", ctl_lines)
            self.assertIn("start gatehouse-home.service", ctl_lines)
            self.assertIn("start gatehouse-front.service", ctl_lines)
            self.assertIn("start gatehouse-watcher.service", ctl_lines)
            self.assertIn("start user@2001.service", ctl_lines)
            self.assertNotIn("start user@2002.service", ctl_lines)

            # 1b. B1.1 R5 Note 3: cancel succeeds when deadman timer+service are inactive and egress.nft has set bailey_uids;
            #     fails if b1-deadman.service is running!
            can_ok = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "cancel"], env=env, capture_output=True, text=True)
            self.assertEqual(can_ok.returncode, 0, can_ok.stderr + can_ok.stdout)
            (td_path / "deadman_svc_active").write_text("1")
            can_busy = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "cancel"], env=env, capture_output=True, text=True)
            self.assertNotEqual(can_busy.returncode, 0)
            self.assertIn("b1-deadman.service is not stopped", can_busy.stderr)
            (td_path / "deadman_svc_active").unlink()

            # 2. Rollback continues restoring tailscaled + stack + Gatehouse even if egress-rules fails & instances.json is corrupt (B1 R1-3)
            ctl_log.write_text("")
            fail_egress_flag.write_text("1")
            (root / "etc/bailey/instances.json").write_text("{corrupt")
            rb = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "rollback"], env=env, capture_output=True, text=True)
            self.assertNotEqual(rb.returncode, 0)  # reports error at end
            rb_lines = ctl_log.read_text().splitlines()
            self.assertIn("start tailscaled.service", rb_lines)
            self.assertIn("start gatehouse-home.service", rb_lines)
            self.assertIn("start gatehouse-front.service", rb_lines)
            self.assertIn("stop b1-deadman.timer", rb_lines)
            self.assertEqual((root / "etc/nftables/egress.nft").read_text(encoding="utf-8"), post_g1)

            # B1.1 R5 Note 3: cancel AFTER rollback (egress.nft no longer has set bailey_uids) MUST fail!
            can_post_rb = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "cancel"], env=env, capture_output=True, text=True)
            self.assertNotEqual(can_post_rb.returncode, 0)
            self.assertIn("does not contain Bailey rules", can_post_rb.stderr)

            # 3. Fresh backup on re-apply after a Gatehouse rule edit (B1 R1-8)
            fail_egress_flag.unlink()
            (root / "etc/bailey/instances.json").write_text('{"instances": []}\n')
            post_g1_v2 = post_g1 + "# gatehouse-v2-marker\n"
            (root / "etc/nftables/egress.nft").write_text(post_g1_v2, encoding="utf-8")
            res2 = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "apply"], env=env, capture_output=True, text=True)
            self.assertEqual(res2.returncode, 0, res2.stderr + res2.stdout)
            rb2 = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "rollback"], env=env, capture_output=True, text=True)
            self.assertEqual(rb2.returncode, 0, rb2.stderr + rb2.stdout)
            self.assertEqual((root / "etc/nftables/egress.nft").read_text(encoding="utf-8"), post_g1_v2)

            # 4. Rollback fails loudly if backup is missing (B1 R1-8)
            (root / "root/b1-backup/egress.nft").unlink()
            rb3 = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "rollback"], env=env, capture_output=True, text=True)
            self.assertNotEqual(rb3.returncode, 0)
            self.assertIn("rollback backup missing", rb3.stderr)


if __name__ == "__main__":
    unittest.main()
