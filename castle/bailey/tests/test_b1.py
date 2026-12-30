"""Comprehensive offline tests for Bailey B1 (inst, check-egress.sh, uds-relay.py, b1_build.sh).

Runs strictly against scratch paths (BAILEY_TEST_ROOT) with stubbed system tools:
never touches AMDServer, never runs useradd/systemctl/nft/podman against the real host.
"""

from __future__ import annotations

import asyncio
import importlib.machinery
import importlib.util
import json
import os
import socket
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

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
    def test_owner_constants_and_shell_syntax(self) -> None:
        self.assertEqual(INST_MOD.MAX_INSTANCES, 4)
        self.assertEqual(INST_MOD.SPM_MAX_TOKENS_CAP, 1024)
        for script in ("check-egress.sh", "postgres-init-role.sh", "b1_build.sh"):
            res = subprocess.run(["bash", "-n", str(B1_DIR / script)], capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, f"{script}: {res.stderr}")
        self.assertEqual(stat.S_IMODE((B1_DIR / "postgres-init-role.sh").stat().st_mode), 0o755)

    def test_egress_patch_applies_cleanly_to_h1_egress_nft(self) -> None:
        res = subprocess.run(
            ["git", "apply", "--check", str(B1_DIR / "egress.nft.patch")],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )
        self.assertEqual(res.returncode, 0, res.stderr)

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
        # p_st published; p_sp NOT published in G2
        self.assertIn("PublishPort=127.0.0.1:18001:8001", full["bailey.pod"])
        self.assertNotIn("19001", full["bailey.pod"])
        self.assertIn("--no-map-gw", full["bailey.pod"])
        # Quoted POSTGRES_INITDB_ARGS (R4 Note 7)
        self.assertIn('Environment="POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=reject"', full["bailey-postgres.container"])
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
    def test_relay_streams_flushes_eof_and_enforces_cap(self) -> None:
        async def run_scenario() -> None:
            with tempfile.TemporaryDirectory() as td:
                uds_path = str(Path(td) / "proxy.sock")
                hold_event = asyncio.Event()

                async def echo_uds(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
                    data = await reader.read(4096)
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

                    # 2. Enforce MAX_CONNS=2: hold 2 connections, 3rd closes immediately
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
        (root / "etc/nftables/egress.bailey.nft").write_text("# empty\n", encoding="utf-8")
        (root / "etc/nftables/egress.nft").write_text(
            'table inet egress {\n  set bailey_uids { type uid; }\n  set front_ports { type inet_service; }\n  chain output {\n    meta skuid "gh-front" counter drop\n    oifname "lo" accept\n  }\n}\ninclude "/etc/nftables/egress.bailey.nft"\n',
            encoding="utf-8",
        )
        (root / "etc/passwd").write_text("root:x:0:0:root:/root:/bin/bash\n", encoding="utf-8")
        (root / "etc/subuid").write_text("osmon:100000:65536\n", encoding="utf-8")
        (root / "etc/subgid").write_text("osmon:100000:65536\n", encoding="utf-8")
        (root / "etc/gstories/keys").mkdir(parents=True)
        (root / "etc/gstories/keys/backend_key").write_text("test-backend-key\n", encoding="utf-8")
        (root / "etc/gstories/keys/embedding_key").write_text("test-embed-key\n", encoding="utf-8")
        (root / "var/lib/bailey/users").mkdir(parents=True)
        (root / "var/log/journal/machine1").mkdir(parents=True)
        (root / "usr/local/libexec/bailey").mkdir(parents=True)
        # Copy real check-egress.sh into test root
        ce = root / "usr/local/libexec/bailey/check-egress.sh"
        ce.write_text((B1_DIR / "check-egress.sh").read_text(encoding="utf-8"), encoding="utf-8")
        os.chmod(ce, 0o755)

        # Shared state file for stubs
        stub_state = state_dir / "stub_state.json"
        stub_state.write_text(
            json.dumps(
                {
                    "next_uid": 2001,
                    "bailey_uids": [],
                    "front_ports": [],
                    "active_units": ["gatehouse-front.service"],
                    "linger": [],
                    "fail_front": False,
                    "log": [],
                }
            ),
            encoding="utf-8",
        )

        # Install stub commands
        self._write_stubs(bin_dir, root, stub_state)
        return {"root": root, "bin": bin_dir, "state": stub_state}

    def _write_stubs(self, bin_dir: Path, root: Path, stub_state: Path) -> None:
        helper = f"""
import json, os, sys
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
            "act, acct = sys.argv[1], sys.argv[2]\n"
            "if act == 'enable-linger' and acct not in st['linger']: st['linger'].append(acct)\n"
            "if act == 'disable-linger' and acct in st['linger']: st['linger'].remove(acct)\n"
            "st['log'].append(['loginctl', act, acct]); save_st(st)\n",
            encoding="utf-8",
        )
        # systemctl
        (bin_dir / "systemctl").write_text(
            f"#!/usr/bin/env python3\n{helper}\n"
            "st = load_st(); args = sys.argv[1:]\n"
            "st['log'].append(['systemctl'] + args)\n"
            "if 'gatehouse-front.service' in args:\n"
            "  if st.get('fail_front'):\n"
            "    if 'try-restart' in args:\n"
            "      if 'gatehouse-front.service' in st['active_units']: st['active_units'].remove('gatehouse-front.service')\n"
            "      save_st(st); sys.exit(1)\n"
            "    if 'is-active' in args:\n"
            "      save_st(st); sys.exit(1)\n"
            "  else:\n"
            "    if 'gatehouse-front.service' not in st['active_units']: st['active_units'].append('gatehouse-front.service')\n"
            "if args[:1] == ['start']:\n"
            "  u = args[1]\n"
            "  if u not in st['active_units']: st['active_units'].append(u)\n"
            "elif args[:1] == ['stop']:\n"
            "  u = args[1]\n"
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
            "  sname, elem = args[4], int(re.search(r'\\d+', args[5]).group())\n"
            "  sys.exit(0 if elem in st[sname] else 1)\n"
            "if args[:4] == ['-nn', 'list', 'set', 'inet']:\n"
            "  sname = args[5]\n"
            "  elems = ', '.join(str(x) for x in st[sname])\n"
            "  print(f'set {sname} {{ elements = {{ {elems} }} }}' if elems else f'set {sname} {{}}')\n"
            "  sys.exit(0)\n"
            "if args[:4] == ['-nn', 'list', 'chain', 'inet']:\n"
            "  print('table inet egress {\\n  chain output {\\n    meta skuid @bailey_uids counter packets 0 bytes 0 drop\\n    oifname \"lo\" accept\\n  }\\n}')\n"
            "  sys.exit(0)\n"
            "sys.exit(2)\n",
            encoding="utf-8",
        )
        for p in bin_dir.iterdir():
            os.chmod(p, 0o755)

    def _run_inst(self, fx: dict[str, Path], *args: str) -> subprocess.CompletedProcess[str]:
        env = os.environ.copy()
        env["BAILEY_TEST_ROOT"] = str(fx["root"])
        env["PATH"] = f"{fx['bin']}:{env.get('PATH', '')}"
        return subprocess.run(
            ["python3", "-I", str(B1_DIR / "inst"), *args],
            env=env,
            capture_output=True,
            text=True,
        )

    def test_full_lifecycle_and_round5_guards(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # 1. Create u_aaaaaaaa (slot 1, uid 2001, p_st 18001, reserved p_sp 19001)
            res = self._run_inst(fx, "create", "u_aaaaaaaa")
            self.assertEqual(res.returncode, 0, res.stderr)
            inst_doc = json.loads((root / "etc/bailey/instances.json").read_text())
            self.assertEqual(len(inst_doc["instances"]), 1)
            row = inst_doc["instances"][0]
            self.assertEqual(row["state"], "active")
            self.assertEqual(row["p_st"], 18001)
            self.assertEqual(row["p_sp"], 19001)

            # front.json has user_upstreams for u_aaaaaaaa and empty spm_upstreams
            fdoc = json.loads((root / "etc/gatehouse/front.json").read_text())
            self.assertEqual(fdoc["user_upstreams"], {"u_aaaaaaaa": {"address": "127.0.0.1", "port": 18001}})
            self.assertEqual(fdoc["spm_upstreams"], {})

            # inst check passes
            chk = self._run_inst(fx, "check")
            self.assertEqual(chk.returncode, 0, chk.stdout + chk.stderr)

            # Repeated create on active returns 0 idempotently
            self.assertEqual(self._run_inst(fx, "create", "u_aaaaaaaa").returncode, 0)

            # R5-2: start on healthy active is a clean no-op
            self.assertEqual(self._run_inst(fx, "start", "u_aaaaaaaa").returncode, 0)

            # Stop removes from front.json and disables linger
            self.assertEqual(self._run_inst(fx, "stop", "u_aaaaaaaa").returncode, 0)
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

            # R5-2: start rolls back to state="stopped" and regenerates front.json if front fails
            st = json.loads(fx["state"].read_text())
            st["fail_front"] = True
            fx["state"].write_text(json.dumps(st))
            res = self._run_inst(fx, "start", "u_aaaaaaaa")
            self.assertNotEqual(res.returncode, 0)
            inst_doc = json.loads((root / "etc/bailey/instances.json").read_text())
            self.assertEqual(inst_doc["instances"][0]["state"], "stopped")
            fdoc = json.loads((root / "etc/gatehouse/front.json").read_text())
            self.assertEqual(fdoc["user_upstreams"], {})
            st["fail_front"] = False
            fx["state"].write_text(json.dumps(st))

            # Clean start succeeds
            self.assertEqual(self._run_inst(fx, "start", "u_aaaaaaaa").returncode, 0)

            # Create user journal files + sibling user journal file, then delete -> exact cleanup before userdel
            jdir = root / "var/log/journal/machine1"
            (jdir / f"user-{row['uid']}.journal").write_bytes(b"j1")
            (jdir / f"user-{row['uid']}@abc.journal~").write_bytes(b"j2")
            (jdir / f"user-{row['uid']}0.journal").write_bytes(b"other-user")

            # R5-5: delete still succeeds even if gatehouse-front fails to reload
            st = json.loads(fx["state"].read_text())
            st["fail_front"] = True
            fx["state"].write_text(json.dumps(st))
            res = self._run_inst(fx, "delete", "u_aaaaaaaa")
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertFalse((jdir / f"user-{row['uid']}.journal").exists())
            self.assertFalse((jdir / f"user-{row['uid']}@abc.journal~").exists())
            self.assertTrue((jdir / f"user-{row['uid']}0.journal").exists())
            self.assertEqual(json.loads((root / "etc/bailey/instances.json").read_text())["instances"], [])

    def test_round5_stop_refuses_creating_and_deleting_and_uid_reuse_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # Seed a stuck creating row and a deleting row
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
            # R5-1: stop refuses creating and deleting
            r1 = self._run_inst(fx, "stop", "u_11111111")
            self.assertNotEqual(r1.returncode, 0)
            self.assertIn("creating", r1.stderr)
            r2 = self._run_inst(fx, "stop", "u_22222222")
            self.assertNotEqual(r2.returncode, 0)
            self.assertIn("deleting", r2.stderr)

            # R5-7: inst check flags stuck creating/deleting rows
            chk = self._run_inst(fx, "check")
            self.assertNotEqual(chk.returncode, 0)
            self.assertIn("stuck_row:u_11111111:creating", chk.stdout)
            self.assertIn("stuck_row:u_22222222:deleting", chk.stdout)

            # R5-3: retried delete after UID 2051 was reused by another account skips UID-based steps
            pw = root / "etc/passwd"
            pw.write_text(pw.read_text() + "otheruser:x:2051:2051::/home/other:/bin/bash\n")
            other_dropin = root / "etc/systemd/system/user@2051.service.d/bailey.conf"
            other_dropin.parent.mkdir(parents=True)
            other_dropin.write_text("keep-me\n")
            other_journal = root / "var/log/journal/machine1/user-2051.journal"
            other_journal.write_bytes(b"keep-me")

            res = self._run_inst(fx, "delete", "u_22222222")
            self.assertEqual(res.returncode, 0, res.stderr)
            # UID-based artifacts of `otheruser` MUST NOT be touched!
            self.assertTrue(other_dropin.exists())
            self.assertTrue(other_journal.exists())
            # Row for u_22222222 is still removed from instances.json
            rows = json.loads((root / "etc/bailey/instances.json").read_text())["instances"]
            self.assertEqual([r["user_id"] for r in rows], ["u_11111111"])

    def test_cap_spm_only_and_unparseable_instances_json(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fx = self._make_env(Path(td))
            root = fx["root"]

            # Create 4 instances (1 spm-only + 3 full)
            self.assertEqual(self._run_inst(fx, "create", "--spm-only", "u_00000001").returncode, 0)
            self.assertEqual(self._run_inst(fx, "create", "u_00000002").returncode, 0)
            self.assertEqual(self._run_inst(fx, "create", "u_00000003").returncode, 0)
            self.assertEqual(self._run_inst(fx, "create", "u_00000004").returncode, 0)

            # 5th refused by MAX_INSTANCES=4
            r5 = self._run_inst(fx, "create", "u_00000005")
            self.assertNotEqual(r5.returncode, 0)
            self.assertIn("cap reached", r5.stderr)

            # Verify --spm-only has no p_st and no bailey-st.container
            fdoc = json.loads((root / "etc/gatehouse/front.json").read_text())
            self.assertNotIn("u_00000001", fdoc["user_upstreams"])
            self.assertFalse((root / "var/lib/bailey/users/bu-00000001/.config/containers/systemd/bailey-st.container").exists())

            # R5-6: unparseable instances.json refuses instead of resetting
            (root / "etc/bailey/instances.json").write_text("{corrupt", encoding="utf-8")
            bad = self._run_inst(fx, "status")
            self.assertNotEqual(bad.returncode, 0)
            self.assertIn("unparseable instances.json", bad.stderr)


class TestB1BuildScript(unittest.TestCase):
    def test_b1_build_apply_check_cancel_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            root = td_path / "root"
            bin_dir = td_path / "bin"
            started_units = td_path / "started.txt"
            root.mkdir()
            bin_dir.mkdir()

            # Pre-populate egress.nft WITH G1's gh-front drop anchor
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

            # Stub nft, systemctl, systemd-run
            (bin_dir / "nft").write_text(
                "#!/usr/bin/env bash\n"
                'if [[ "$1" == "-c" && "$2" == "-f" ]]; then test -f "$3"; exit $?; fi\n'
                'if [[ "$1" == "-nn" && "$2" == "list" && "$3" == "set" ]]; then echo "set $6 {}"; exit 0; fi\n'
                "exit 0\n",
                encoding="utf-8",
            )
            (bin_dir / "systemctl").write_text(
                f"#!/usr/bin/env bash\necho \"$*\" >> {str(started_units)!r}\nexit 0\n",
                encoding="utf-8",
            )
            (bin_dir / "systemd-run").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            for p in bin_dir.iterdir():
                os.chmod(p, 0o755)

            env = os.environ.copy()
            env["BAILEY_TEST_ROOT"] = str(root)
            env["PATH"] = f"{bin_dir}:{env.get('PATH', '')}"

            # Apply succeeds and patches egress.nft without duplicating gh-front drop
            res = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "apply"], env=env, capture_output=True, text=True)
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            patched = (root / "etc/nftables/egress.nft").read_text(encoding="utf-8")
            self.assertEqual(patched.count('meta skuid "gh-front" counter drop'), 1)
            self.assertIn('meta skuid "gh-front" ip daddr 127.0.0.1 tcp dport @front_ports accept', patched)
            self.assertIn('include "/etc/nftables/egress.bailey.nft"', patched)
            self.assertEqual(stat.S_IMODE((root / "usr/local/share/bailey/postgres-init-role.sh").stat().st_mode), 0o755)

            # Check and cancel succeed
            chk = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "check"], env=env, capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stderr + chk.stdout)
            can = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "cancel"], env=env, capture_output=True, text=True)
            self.assertEqual(can.returncode, 0, can.stderr + can.stdout)

            # Rollback restores original post-G1 egress.nft
            rb = subprocess.run(["bash", str(B1_DIR / "b1_build.sh"), "rollback"], env=env, capture_output=True, text=True)
            self.assertEqual(rb.returncode, 0, rb.stderr + rb.stdout)
            self.assertEqual((root / "etc/nftables/egress.nft").read_text(encoding="utf-8"), post_g1)


if __name__ == "__main__":
    unittest.main()

