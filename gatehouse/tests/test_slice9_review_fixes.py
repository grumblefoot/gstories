"""Slice 9 tests: whole-system security review fixes (findings 1, 2, 3, 4, 6, 7)."""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import re
import stat
import subprocess
from pathlib import Path
from urllib.parse import urlencode

import pytest
import test_slice3_front_core as slice3
import test_slice4_passkeys as slice4
import test_slice5_spm_keys as slice5
import test_slice7_watcher as slice7
import test_slice8_e2e as slice8

from gatehouse import front_main, passkeys as passkeys_module, watcher_main, whitelist as whitelist_module
from gatehouse.framing import ConnectionLimiter
from gatehouse.front_events import FrontEventLogger
from gatehouse.front_server import FrontConfig, FrontTimeouts, ProxiedAllowlist
from gatehouse.google_oidc import GoogleOidcConfig, GoogleOidcProvider
from gatehouse.home_channel import (
    GOOGLE_AUTH_URL,
    InvalidHomeReplyError,
    validate_home_reply,
)
from gatehouse.sessions import SessionStore
from gatehouse.watcher import SINGLE_EVENTS, Watcher, hash_watched

GATEHOUSE = Path(__file__).resolve().parents[1]
DEPLOY = GATEHOUSE / "deploy"
INSTALLER = DEPLOY / "gatehouse-install.sh"
CHECK_EGRESS = DEPLOY / "check-egress.sh"
MAKE_RELEASE = DEPLOY / "make-release.sh"

CLIENT_ID = "client-sample.apps.googleusercontent.com"
REDIRECT_URI = f"{slice3.HOME}/auth/callback"
BASE_PARAMS = {
    "response_type": "code",
    "client_id": CLIENT_ID,
    "redirect_uri": REDIRECT_URI,
    "scope": "openid email profile",
    "state": "B" * 42 + "A",
    "nonce": "C" * 42 + "A",
    "code_challenge": "D" * 42 + "A",
    "code_challenge_method": "S256",
    "prompt": "select_account",
}


def auth_location(**overrides: str) -> str:
    params = {**BASE_PARAMS, **overrides}
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


@pytest.fixture(autouse=True)
def writable_ok(monkeypatch):
    """Files in tmp_path belong to the test user, so disable the owner-only write check."""
    monkeypatch.setattr(whitelist_module, "ensure_not_writable", lambda path, st: None)
    monkeypatch.setattr(passkeys_module, "ensure_not_writable", lambda path, st: None)


# --- Finding 1: Per-service network wall and ExecStartPre=+ check -------------------------------


def test_home_unit_has_ip_deny_and_no_hardcoded_dns_allow():
    text = (DEPLOY / "gatehouse-home.service").read_text("utf-8")
    assert "ExecStartPre=+/usr/local/lib/gatehouse/bin/check-egress.sh gh-home" in text
    deny_lines = [line for line in text.splitlines() if line.startswith("IPAddressDeny=")]
    assert len(deny_lines) == 1
    for cidr in (
        "localhost",
        "link-local",
        "multicast",
        "10.0.0.0/8",
        "172.16.0.0/12",
        "192.168.0.0/16",
        "100.64.0.0/10",
        "fc00::/7",
        "fd7a:115c:a1e0::/48",
    ):
        assert cidr in deny_lines[0]
    allow_lines = [line for line in text.splitlines() if line.startswith("IPAddressAllow=")]
    assert allow_lines == []


def test_front_unit_has_ip_deny_any_and_tailnet_loopback_allow():
    text = (DEPLOY / "gatehouse-front.service").read_text("utf-8")
    assert "ExecStartPre=+/usr/local/lib/gatehouse/bin/check-egress.sh gh-front" in text
    assert "\nIPAddressDeny=any\n" in text
    allow_lines = [line for line in text.splitlines() if line.startswith("IPAddressAllow=")]
    assert len(allow_lines) == 1
    for allowed in ("localhost", "100.64.0.0/10", "fd7a:115c:a1e0::/48"):
        assert allowed in allow_lines[0]


def test_watcher_unit_keeps_private_network_and_has_exec_start_pre():
    text = (DEPLOY / "gatehouse-watcher.service").read_text("utf-8")
    assert "\nPrivateNetwork=yes\n" in text
    assert "\nRestrictAddressFamilies=none\n" in text
    assert "ExecStartPre=+/usr/local/lib/gatehouse/bin/check-egress.sh gh-watcher" in text


def test_check_egress_script_enforces_account_and_rules(tmp_path):
    fake_bin = tmp_path / "bin"
    fake_bin.mkdir()
    fake_id = fake_bin / "id"
    fake_id.write_text("#!/usr/bin/env bash\necho 995\n", encoding="utf-8")
    fake_id.chmod(0o755)
    fake_nft = fake_bin / "nft"
    env = {"PATH": f"{fake_bin}:/usr/bin:/bin"}

    # Unknown account refused before calling nft.
    res = subprocess.run([str(CHECK_EGRESS), "root"], env=env, capture_output=True, check=False)
    assert res.returncode == 64

    # Missing table inet egress -> fails closed.
    fake_nft.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
    fake_nft.chmod(0o755)
    res = subprocess.run([str(CHECK_EGRESS), "gh-home"], env=env, capture_output=True, check=False)
    assert res.returncode == 1

    # Table present, no rule for gh-home -> fails closed.
    fake_nft.write_text(
        '#!/usr/bin/env bash\nprintf \'table inet egress { meta skuid "stfront" drop }\n\'\n',
        encoding="utf-8",
    )
    res = subprocess.run([str(CHECK_EGRESS), "gh-home"], env=env, capture_output=True, check=False)
    assert res.returncode == 1

    # Partial numeric uid match (9950 != 995) -> fails closed.
    fake_nft.write_text(
        "#!/usr/bin/env bash\nprintf 'table inet egress { meta skuid 9950 counter drop }\n'\n",
        encoding="utf-8",
    )
    res = subprocess.run([str(CHECK_EGRESS), "gh-home"], env=env, capture_output=True, check=False)
    assert res.returncode == 1

    # Symbolic account name -> succeeds.
    fake_nft.write_text(
        '#!/usr/bin/env bash\nprintf \'table inet egress { meta skuid "gh-home" counter drop }\n\'\n',
        encoding="utf-8",
    )
    res = subprocess.run([str(CHECK_EGRESS), "gh-home"], env=env, capture_output=True, check=False)
    assert res.returncode == 0

    # Numeric uid matching id -u -> succeeds.
    fake_nft.write_text(
        "#!/usr/bin/env bash\nprintf 'table inet egress { meta skuid 995 counter drop }\n'\n",
        encoding="utf-8",
    )
    res = subprocess.run([str(CHECK_EGRESS), "gh-front"], env=env, capture_output=True, check=False)
    assert res.returncode == 0


# --- Finding 2: Overall site request deadline and per-source connection cap ----------------------


def test_connection_limiter_per_source_and_exempt_source():
    limiter = ConnectionLimiter(limit=6, per_source_limit=2, exempt_source="127.0.0.1")
    # Non-exempt source capped at 2.
    assert limiter.try_acquire("100.64.0.1")
    assert limiter.try_acquire("100.64.0.1")
    assert not limiter.try_acquire("100.64.0.1")
    # Another source still gets in.
    assert limiter.try_acquire("100.64.0.2")
    # Exempt source bypasses per-source cap up to the global limit (6 - 3 = 3 remaining).
    assert limiter.try_acquire("127.0.0.1")
    assert limiter.try_acquire("127.0.0.1")
    assert limiter.try_acquire("127.0.0.1")
    assert not limiter.try_acquire("127.0.0.1")  # global limit reached
    limiter.release("100.64.0.1")
    assert limiter.try_acquire("100.64.0.1")


def test_front_config_validates_connection_cap_and_exempt_source():
    allowlist = ProxiedAllowlist([("GET", "/")])
    base = {
        "home_origin": slice3.HOME,
        "confirm_origin": slice3.CONFIRM,
        "proxied_origin": slice3.STORIES,
        "proxied_service": "stories",
        "user_upstreams": {},
        "allowlist": allowlist,
    }
    assert FrontConfig(**base, max_connections_per_source=8, exempt_source_address="127.0.0.1")
    for bad_cap in (0, -1, 65, True):
        with pytest.raises(ValueError):
            FrontConfig(**base, max_connections_per_source=bad_cap)
    for bad_ip in ("localhost", "not-an-ip", ""):
        with pytest.raises(ValueError):
            FrontConfig(**base, exempt_source_address=bad_ip)


@pytest.mark.parametrize("port_name", ["home", "confirm"])
def test_slow_trickle_body_cut_off_at_overall_deadline(tmp_path, port_name):
    async def scenario():
        timeouts = FrontTimeouts(head_s=5.0, body_s=0.3, site_request_s=0.45)
        async with slice5.Stack(tmp_path) as stack:
            stack.front._config = FrontConfig(
                home_origin=stack.front._config.home_origin,
                confirm_origin=stack.front._config.confirm_origin,
                proxied_origin=stack.front._config.proxied_origin,
                proxied_service=stack.front._config.proxied_service,
                user_upstreams=stack.front._config.user_upstreams,
                spm_upstreams=stack.front._config.spm_upstreams,
                allowlist=stack.front._config.allowlist,
                timeouts=timeouts,
            )
            host = slice5.HOSTS[port_name]
            port = stack.ports[port_name]
            reader, writer = await asyncio.open_connection(slice3.ADDR_A, port)
            try:
                head = (
                    f"POST /api/session/end HTTP/1.1\r\n"
                    f"Host: {host}\r\n"
                    f"Content-Length: 20\r\n\r\n"
                ).encode()
                writer.write(head)
                await writer.drain()
                # Trickle 1 byte every 0.08s (< body_s=0.3s); must be cut at site_request_s=0.45s.
                cut = False
                for _ in range(15):
                    await asyncio.sleep(0.08)
                    try:
                        writer.write(b"x")
                        await writer.drain()
                    except (ConnectionError, BrokenPipeError):
                        cut = True
                        break
                    if reader.at_eof():
                        cut = True
                        break
                if not cut:
                    data = await asyncio.wait_for(reader.read(1024), timeout=1.0)
                    assert data == b""
            finally:
                writer.close()

    asyncio.run(scenario())


def test_per_source_cap_limits_one_source_while_other_gets_in(tmp_path):
    async def scenario():
        async with slice5.Stack(tmp_path) as stack:
            stack.front._config = FrontConfig(
                home_origin=stack.front._config.home_origin,
                confirm_origin=stack.front._config.confirm_origin,
                proxied_origin=stack.front._config.proxied_origin,
                proxied_service=stack.front._config.proxied_service,
                user_upstreams=stack.front._config.user_upstreams,
                spm_upstreams=stack.front._config.spm_upstreams,
                allowlist=stack.front._config.allowlist,
                max_connections_per_source=2,
            )
            port = await stack.front.listen("home", "0.0.0.0", 0)
            held = []
            try:
                for _ in range(2):
                    r, w = await asyncio.open_connection(
                        slice3.ADDR_A, port, local_addr=(slice3.ADDR_A, 0)
                    )
                    held.append((r, w))
                await asyncio.sleep(0.05)

                # Third connection from ADDR_A is closed unanswered immediately.
                r3, w3 = await asyncio.open_connection(
                    slice3.ADDR_A, port, local_addr=(slice3.ADDR_A, 0)
                )
                try:
                    assert await asyncio.wait_for(r3.read(1024), timeout=1.0) == b""
                finally:
                    w3.close()

                # ADDR_B still gets in and receives a full HTTP response.
                rb, wb = await asyncio.open_connection(
                    slice3.ADDR_B, port, local_addr=(slice3.ADDR_B, 0)
                )
                try:
                    wb.write(
                        f"GET /api/me HTTP/1.1\r\nHost: {slice5.HOSTS['home']}\r\n\r\n".encode()
                    )
                    await wb.drain()
                    reply = await asyncio.wait_for(rb.read(65536), timeout=2.0)
                    assert reply.startswith(b"HTTP/1.1 404 ")
                finally:
                    wb.close()
            finally:
                for _r, w in held:
                    w.close()

    asyncio.run(scenario())


# --- Finding 3: Full Google OAuth URL validation in front ----------------------------------------


def test_valid_google_auth_url_in_any_param_order():
    reversed_params = dict(reversed(list(BASE_PARAMS.items())))
    loc = f"{GOOGLE_AUTH_URL}?{urlencode(reversed_params)}"
    headers = [
        ("Content-Length", "0"),
        ("Location", loc),
        ("Set-Cookie", slice3.ATTEMPT_LINE),
    ]
    reply = validate_home_reply(
        "auth_start",
        303,
        headers,
        b"",
        google_client_id=CLIENT_ID,
        redirect_uri=REDIRECT_URI,
    )
    assert ("Location", loc) in reply.headers


def test_google_oidc_provider_output_passes_front_validation():
    provider = GoogleOidcProvider(
        GoogleOidcConfig(
            client_id=CLIENT_ID,
            client_secret="secret-value",
            redirect_uri=REDIRECT_URI,
        )
    )
    started = provider.start_signin("a" * 64)
    cookie = (
        f"__Host-gh_attempt={started.attempt_cookie}; Path=/; Max-Age=600; "
        "Secure; HttpOnly; SameSite=Lax"
    )
    reply = validate_home_reply(
        "auth_start",
        303,
        [("Content-Length", "0"), ("Location", started.redirect_url), ("Set-Cookie", cookie)],
        b"",
        google_client_id=CLIENT_ID,
        redirect_uri=REDIRECT_URI,
    )
    assert ("Location", started.redirect_url) in reply.headers


@pytest.mark.parametrize(
    "bad_location",
    [
        f"http://accounts.google.com/o/oauth2/v2/auth?{urlencode(BASE_PARAMS)}",
        f"https://accounts.google.com:443/o/oauth2/v2/auth?{urlencode(BASE_PARAMS)}",
        f"https://accounts.google.com/ServiceLogin?{urlencode(BASE_PARAMS)}",
        f"https://accounts.google.com/o/oauth2/v2/auth/?{urlencode(BASE_PARAMS)}",
        auth_location() + "#frag",
        auth_location(response_type="token"),
        auth_location(client_id="attacker.apps.googleusercontent.com"),
        auth_location(redirect_uri="https://evil.example.com/auth/callback"),
        auth_location(scope="openid email https://mail.google.com/"),
        auth_location(scope="openid email"),
        auth_location(state="short"),
        auth_location(state="!" * 43),
        auth_location(nonce="short"),
        auth_location(code_challenge="short"),
        auth_location(code_challenge_method="plain"),
        auth_location(prompt="consent"),
        auth_location() + "&login_hint=user@gmail.com",
        auth_location() + "&prompt=select_account",
        f"{GOOGLE_AUTH_URL}?{urlencode({k: v for k, v in BASE_PARAMS.items() if k != 'nonce'})}",
        auth_location().replace("client_id=", "client%5Fid="),
        auth_location() + "&",
    ],
)
def test_rejects_bad_google_auth_urls(bad_location):
    headers = [
        ("Content-Length", "0"),
        ("Location", bad_location),
        ("Set-Cookie", slice3.ATTEMPT_LINE),
    ]
    with pytest.raises(InvalidHomeReplyError):
        validate_home_reply(
            "auth_start",
            303,
            headers,
            b"",
            google_client_id=CLIENT_ID,
            redirect_uri=REDIRECT_URI,
        )


def test_validate_home_reply_fails_closed_without_client_id():
    headers = [
        ("Content-Length", "0"),
        ("Location", auth_location()),
        ("Set-Cookie", slice3.ATTEMPT_LINE),
    ]
    with pytest.raises(InvalidHomeReplyError):
        validate_home_reply("auth_start", 303, headers, b"", redirect_uri=REDIRECT_URI)


# --- Finding 4: Watcher optional drop-ins, egress files, google_id_recorded ----------------------


def test_optional_watched_folder_missing_is_normal_and_appearing_alerts(tmp_path):
    logs = {name: tmp_path / f"{name}.jsonl" for name in ("home", "front", "owner_admin")}
    for path in logs.values():
        path.touch()
    dropin = tmp_path / "gatehouse-front.service.d"
    req_file = tmp_path / "egress.nft"
    req_file.write_text("table inet egress {}\n", encoding="utf-8")

    watcher = Watcher(
        logs,
        {"egress_nft": req_file, "unit_front_d": dropin},
        tmp_path / "output.jsonl",
        tmp_path / "state.json",
        optional_watched={"unit_front_d"},
    )
    # Missing at baseline -> normal, no alert.
    assert [r for r in watcher.poll() if r["channel"] != "heartbeat"] == []
    assert [r for r in watcher.poll() if r["channel"] != "heartbeat"] == []

    # Empty drop-in folder appears -> alerts.
    dropin.mkdir()
    alerts = [r for r in watcher.poll() if r["channel"] != "heartbeat"]
    assert [(a["event"], a["target"]) for a in alerts] == [("file_added", "unit_front_d")]

    # Override file dropped inside -> alerts file_added with digest.
    override = dropin / "override.conf"
    override.write_text("[Service]\nUser=root\n", encoding="utf-8")
    alerts = [r for r in watcher.poll() if r["channel"] != "heartbeat"]
    assert [(a["event"], a["target"]) for a in alerts] == [
        ("file_added", "unit_front_d:override.conf")
    ]

    # Override file modified -> alerts file_changed.
    override.write_text("[Service]\nUser=nobody\n", encoding="utf-8")
    alerts = [r for r in watcher.poll() if r["channel"] != "heartbeat"]
    assert [(a["event"], a["target"]) for a in alerts] == [
        ("file_changed", "unit_front_d:override.conf")
    ]

    # Drop-in removed -> alerts file_missing.
    override.unlink()
    dropin.rmdir()
    alerts = [r for r in watcher.poll() if r["channel"] != "heartbeat"]
    assert [(a["event"], a["target"]) for a in alerts] == [
        ("file_missing", "unit_front_d:override.conf")
    ]


def test_optional_watched_folder_present_at_baseline_and_hash_watched(tmp_path):
    logs = {name: tmp_path / f"{name}.jsonl" for name in ("home", "front", "owner_admin")}
    for path in logs.values():
        path.touch()
    home_d = tmp_path / "gatehouse-home.service.d"
    home_d.mkdir()
    dns_conf = home_d / "dns.conf"
    dns_conf.write_text("[Service]\nIPAddressAllow=192.0.2.53\n", encoding="utf-8")
    front_d = tmp_path / "gatehouse-front.service.d"  # absent

    baseline = hash_watched(
        {"unit_home_d": home_d, "unit_front_d": front_d},
        optional={"unit_home_d", "unit_front_d"},
    )
    assert list(baseline) == ["unit_home_d:dns.conf"]

    watcher = Watcher(
        logs,
        {"unit_home_d": home_d, "unit_front_d": front_d},
        tmp_path / "output.jsonl",
        tmp_path / "state.json",
        optional_watched={"unit_home_d", "unit_front_d"},
        baseline=baseline,
    )
    assert [r for r in watcher.poll() if r["channel"] != "heartbeat"] == []
    dns_conf.write_text("[Service]\nIPAddressAllow=any\n", encoding="utf-8")
    alerts = [r for r in watcher.poll() if r["channel"] != "heartbeat"]
    assert [(a["event"], a["target"]) for a in alerts] == [
        ("file_changed", "unit_home_d:dns.conf")
    ]


def test_watcher_main_parses_missing_ok_and_installer_watches_egress_and_dropins():
    files = slice8.documents()
    watcher_doc = files["watcher.json"]
    settings = watcher_main.load_settings(watcher_doc)
    assert {"unit_home_d", "unit_front_d", "unit_watcher_d"} <= settings.optional_watched
    assert {
        "unit_egress",
        "egress_nft",
        "egress_local_nft",
        "bin",
    } <= set(settings.watched)
    assert str(settings.watched["unit_egress"]) == "/etc/systemd/system/egress-rules.service"
    assert str(settings.watched["egress_nft"]) == "/etc/nftables/egress.nft"
    assert str(settings.watched["egress_local_nft"]) == "/etc/nftables/egress.local.nft"

    bad = json.loads(json.dumps(watcher_doc))
    bad["watched"]["unit_home_d"]["missing_ok"] = "yes"
    with pytest.raises(watcher_main.ConfigError):
        watcher_main.load_settings(bad)


def test_google_id_recorded_is_single_alert():
    assert "google_id_recorded" in SINGLE_EVENTS["home"]


# --- Finding 6: Embedded release manifest in installer -------------------------------------------


def test_all_deploy_scripts_pass_bash_n():
    for script in (INSTALLER, CHECK_EGRESS, MAKE_RELEASE):
        res = subprocess.run(["bash", "-n", str(script)], capture_output=True, check=False)
        assert (res.returncode, res.stderr) == (0, b""), script.name


def test_embedded_source_and_wheel_manifests_in_installer():
    text = INSTALLER.read_text("utf-8")
    assert "SHA256SUMS" not in text

    src_match = re.search(
        r"SOURCE_MANIFEST=\$\(cat <<'MANIFEST'\n(.*?)\nMANIFEST\n\)", text, re.DOTALL
    )
    whl_match = re.search(
        r"WHEEL_MANIFEST=\$\(cat <<'MANIFEST'\n(.*?)\nMANIFEST\n\)", text, re.DOTALL
    )
    assert src_match is not None and whl_match is not None

    src_entries = {}
    for line in src_match[1].splitlines():
        digest, rel = line.split("  ", 1)
        assert re.fullmatch(r"[0-9a-f]{64}", digest)
        src_entries[rel] = digest

    expected_src = {
        f"src/gatehouse/{p.name}" for p in (GATEHOUSE / "src" / "gatehouse").glob("*.py")
    } | {
        "deploy/check-egress.sh",
        "deploy/gatehouse-front.service",
        "deploy/gatehouse-home.service",
        "deploy/gatehouse-watcher.service",
    }
    assert set(src_entries) == expected_src
    for rel, digest in src_entries.items():
        actual = hashlib.sha256((GATEHOUSE / rel).read_bytes()).hexdigest()
        assert actual == digest, f"stale embedded hash for {rel}; re-run deploy/make-release.sh"

    whl_entries = {}
    for line in whl_match[1].splitlines():
        digest, filename = line.split("  ", 1)
        assert re.fullmatch(r"[0-9a-f]{64}", digest)
        assert filename.endswith(".whl")
        whl_entries[filename] = digest
    assert len(whl_entries) == 9
    for pinned in (
        "anyio-4.17.0-",
        "certifi-2026.11.20-",
        "cffi-2.1.1-cp315-",
        "cryptography-51.0.1-cp315-",
        "h11-0.16.0-",
        "httpcore-1.0.9-",
        "httpx-0.29.0-",
        "idna-3.22-",
        "pycparser-3.12-",
    ):
        assert any(name.startswith(pinned) for name in whl_entries), pinned


# --- Finding 7: Separate confirm-site request token ----------------------------------------------


def test_session_tokens_are_distinct_and_cross_site_refused(tmp_path):
    async def scenario():
        async with slice5.Stack(tmp_path) as stack:
            raw_cookie, record = stack.front.start_session(
                slice5.ONE, slice4.source_of(slice3.ADDR_A)
            )
            assert record.csrf_token != record.confirm_csrf_token
            assert re.fullmatch(r"[A-Za-z0-9_-]{43}", record.csrf_token)
            assert re.fullmatch(r"[A-Za-z0-9_-]{43}", record.confirm_csrf_token)

            # GET /api/session on home returns ONLY home token, never confirm token.
            home_login = slice5.Login(raw_cookie, record.csrf_token, slice3.ADDR_A)
            confirm_login = slice5.Login(raw_cookie, record.confirm_csrf_token, slice3.ADDR_A)
            api_session = await stack.view("/api/session", home_login, port="home")
            assert api_session.status == 200
            assert api_session.json == {"csrf": record.csrf_token}
            assert record.confirm_csrf_token not in api_session.body.decode("utf-8")

            # GET /key?action=issue on confirm carries ONLY confirm token, never home token.
            key_page = await stack.view("/key?action=issue", confirm_login, port="confirm")
            assert key_page.status == 200
            page_text = key_page.body.decode("utf-8")
            assert f'content="{record.confirm_csrf_token}"' in page_text
            assert record.csrf_token not in page_text

            # Confirm-site POST /key/begin refuses the home-site token.
            bad_confirm = await stack.act("begin", {"action": "issue"}, home_login)
            assert bad_confirm.status == 404
            assert stack.events[-1]["outcome"] == "wrong_token"

            # Confirm-site POST /key/begin accepts the confirm-site token.
            good_confirm = await stack.act("begin", {"action": "issue"}, confirm_login)
            assert good_confirm.status == 200

            # Home-site POST /api/session/end refuses the confirm-site token.
            body = b"{}"
            bad_home_headers = [
                ("Host", slice5.HOSTS["home"]),
                ("Sec-Fetch-Mode", "cors"),
                ("Cookie", f"__Host-gh_session={raw_cookie}"),
                ("Origin", slice5.HOME),
                ("Gatehouse-CSRF", record.confirm_csrf_token),
                ("Content-Type", "application/json"),
                ("Content-Length", str(len(body))),
            ]
            bad_home = await stack.send(
                "home",
                slice3.raw_request("POST", "/api/session/end", bad_home_headers, body),
                slice3.ADDR_A,
            )
            assert bad_home.status == 404
            assert stack.events[-1]["outcome"] == "wrong_token"

            # Home-site POST /api/session/end accepts the home-site token.
            good_home_headers = [
                ("Gatehouse-CSRF", record.csrf_token) if k == "Gatehouse-CSRF" else (k, v)
                for k, v in bad_home_headers
            ]
            good_home = await stack.send(
                "home",
                slice3.raw_request("POST", "/api/session/end", good_home_headers, body),
                slice3.ADDR_A,
            )
            assert good_home.status == 200

    asyncio.run(scenario())

