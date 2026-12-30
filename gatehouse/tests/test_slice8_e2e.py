"""Slice 8, offline over loopback: GH-C5, GH-C13, GH-C17 and GH-C18, and whole visits through the
services as they are deployed: `home_main`, `front_main` and `watcher_main` with their own files.

All four ports speak real TLS, with a certificate made for each run. Google, SillyTavern and SPM are
stand-ins, and passkeys are real keys in software. Two devices are two loopback addresses.

The channel is a real Unix socket. Where those can't be made, both ends of it are a socket pair,
SO_PEERCRED included, and `test_the_channel_is_a_real_unix_socket` is skipped to say so.

No browser runs here. GH-C5 is shown by sending what a browser would send for a hostile page.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import datetime
import functools
import json
import logging
import os
import pwd
import re
import signal
import socket
import ssl
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode

import httpx
import pytest
import test_slice1_signin_whitelist as slice1
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    BestAvailableEncryption,
    Encoding,
    NoEncryption,
    PrivateFormat,
)
from cryptography.x509.oid import NameOID
from test_slice4_passkeys import Passkey

from gatehouse import front_main, home_main, passkey_admin, passkeys, watcher_main
from gatehouse import whitelist as whitelist_module
from gatehouse.google_oidc import GoogleOidcProvider
from gatehouse.home_channel import HomeChannelClient
from gatehouse.home_server import HomeServer
from gatehouse.watcher_collector import WatcherCollector

GATEHOUSE = Path(__file__).resolve().parents[1]
SOURCES = sorted((GATEHOUSE / "src" / "gatehouse").glob("*.py"))
DEPLOY = GATEHOUSE / "deploy"
INSTALLER = DEPLOY / "gatehouse-install.sh"

HOST = "gatehouse.example.com"
ME = pwd.getpwuid(os.geteuid()).pw_name
PRIVILEGED, BASIC = "u_sample01", "u_sample02"
PEOPLE = {
    PRIVILEGED: ("canary.one@gmail.com", "CANARYsub-one"),
    BASIC: ("canary.two@gmail.com", "CANARYsub-two"),
}
ADDR_A, ADDR_B, ADDR_C, ADDR_PROBE = "127.0.0.1", "127.0.0.2", "127.0.0.3", "127.0.0.9"
PORTS = ("home", "confirm", "proxied", "api")
CHAT, MODELS = "/v1/chat/completions", "/v1/models"
PHRASE = "CANARY the owl sings at noon"
QUESTION = json.dumps({"model": "x", "messages": [{"role": "user", "content": PHRASE}]}).encode()
REFUSED = b'{"error":"refused"}'
SCRIPT = "<script>alert(1)</script>"


def unix_sockets_work():
    try:
        socket.socket(socket.AF_UNIX).close()
    except OSError:
        return False
    return True


needs_unix = pytest.mark.skipif(not unix_sockets_work(), reason="AF_UNIX sockets are not allowed")


@pytest.fixture(autouse=True)
def files_count_as_the_owners(monkeypatch):
    """The tests own the files they make, which `front` and `home` rightly refuse."""
    for module in (whitelist_module, passkeys):
        monkeypatch.setattr(module, "ensure_not_writable", lambda _path, _st: None)


@pytest.fixture(autouse=True)
def channel(monkeypatch):
    if unix_sockets_work():
        return
    listening = []

    async def start(server):
        listening.append(server)

    async def stop(server):
        listening.remove(server)
        await real_stop(server)

    async def connect(_client):
        if not listening:
            raise ConnectionRefusedError
        ours, theirs = socket.socketpair()
        theirs.setblocking(False)
        listening[0].accept(*await asyncio.open_unix_connection(sock=theirs))
        ours.setblocking(False)
        return ours

    real_stop = HomeServer.stop
    monkeypatch.setattr(HomeServer, "start", start)
    monkeypatch.setattr(HomeServer, "stop", stop)
    monkeypatch.setattr(HomeChannelClient, "_connect", connect)


# --- The machine ---------------------------------------------------------------------------------


def make_certificate(folder, password=None):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOST)])
    now = datetime.datetime.now(datetime.UTC)
    usage = dict.fromkeys(
        ("content_commitment", "key_encipherment", "data_encipherment", "key_agreement")
        + ("crl_sign", "encipher_only", "decipher_only"),
        False,
    )
    certificate = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(hours=1))
        .not_valid_after(now + datetime.timedelta(hours=1))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOST)]), critical=False)
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(digital_signature=True, key_cert_sign=True, **usage), critical=True
        )
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    lock = BestAvailableEncryption(password) if password else NoEncryption()
    cert_path, key_path = folder / "cert", folder / "key"
    cert_path.write_bytes(certificate.public_bytes(Encoding.PEM))
    key_path.write_bytes(key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, lock))
    key_path.chmod(0o600)
    return cert_path, key_path


def free_ports(number):
    held = [socket.create_server((ADDR_A, 0)) for _ in range(number)]
    ports = [sock.getsockname()[1] for sock in held]
    for sock in held:
        sock.close()
    return ports


def write(path, content, mode=0o600):
    path.write_text(content if isinstance(content, str) else json.dumps(content), "utf-8")
    path.chmod(mode)
    return path


class Machine:
    """What the installer and the owner leave behind, in a temporary folder."""

    def __init__(self, folder):
        self.folder = folder
        for name in ("etc", "var", "log", "run", "creds"):
            (folder / name).mkdir()
        self.etc, self.var, self.log = folder / "etc", folder / "var", folder / "log"
        self.ports = dict(zip(PORTS, free_ports(4), strict=True))
        self.origins = {name: f"https://{HOST}:{port}" for name, port in self.ports.items()}
        make_certificate(self.etc)
        write(folder / "creds" / "google_client_secret", slice1.CLIENT_SECRET + "\n", 0o400)
        self.whitelist = self.etc / "whitelist.json"
        self.set_whitelist()
        self.approved = write(self.etc / "approved.json", '{"version":1,"passkeys":[]}')
        write(
            self.etc / "allowlist.json",
            {
                "sillytavern": {
                    "non_get_exact": [["POST", "/api/chats/save"]],
                    "get_exact": ["/"],
                    "get_prefixes": ["/scripts/"],
                }
            },
        )
        write(self.var / "google_ids.jsonl", "")
        write(self.var / "known.json", '{"version":1,"devices":{}}')
        self.waiting = write(self.var / "waiting.json", '{"version":1,"waiting":{}}')
        write(self.var / "keys.json", '{"version":1,"keys":{}}')
        self.source_key = os.urandom(32).hex()
        write(self.var / "source.key", self.source_key)
        for name in ("home", "front", "owner_admin"):
            write(self.log / f"{name}.jsonl", "", 0o640)

    def set_whitelist(self, *, name="Sample One", services=("stories", "spm", "agent")):
        def service(id_, kind, url):
            return {"id": id_, "name": id_.title(), "kind": kind, "url": url}

        def person(user_id, called, theirs):
            return {
                "id": user_id,
                "email": PEOPLE[user_id][0],
                "name": called,
                "services": list(theirs),
                "two_step_confirmed": "2026-01-01",
            }

        document = {
            "version": 1,
            "services": [
                service("stories", "proxied", f"{self.origins['proxied']}/"),
                service("spm", "keyed_api", f"{self.origins['api']}/v1"),
                service("agent", "link", "https://agent.example.com/"),
            ],
            "users": [
                person(PRIVILEGED, name, services),
                person(BASIC, "Sample Two", ["spm"]),
            ],
        }
        write(self.whitelist, document)

    def home_config(self):
        return {
            "home_origin": self.origins["home"],
            "confirm_origin": self.origins["confirm"],
            "client_id": slice1.CLIENT_ID,
            "client_secret_file": None,
            "socket_path": str(self.folder / "run" / "home.sock"),
            "front_user": ME,
            "whitelist_path": str(self.whitelist),
            "google_ids_path": str(self.var / "google_ids.jsonl"),
            "event_log_path": str(self.log / "home.jsonl"),
        }

    def front_config(self, stories=None, spm=None):
        def places(services):
            return {
                user: {"address": service.address[0], "port": service.address[1]}
                for user, service in (services or {}).items()
            }

        return {
            "home_origin": self.origins["home"],
            "confirm_origin": self.origins["confirm"],
            "proxied_origin": self.origins["proxied"],
            "api_port": self.ports["api"],
            "listen_address": ADDR_A,
            "rp_id": HOST,
            "provider_prefix": "https://accounts.google.com/",
            "google_client_id": slice1.CLIENT_ID,
            "max_connections_per_source": 8,
            "exempt_source_address": None,
            "tls_cert_path": str(self.etc / "cert"),
            "tls_key_path": str(self.etc / "key"),
            "socket_path": str(self.folder / "run" / "home.sock"),
            "home_user": ME,
            "whitelist_path": str(self.whitelist),
            "approved_passkeys_path": str(self.approved),
            "waiting_passkeys_path": str(self.waiting),
            "keys_path": str(self.var / "keys.json"),
            "source_key_path": str(self.var / "source.key"),
            "known_devices_path": str(self.var / "known.json"),
            "event_log_path": str(self.log / "front.jsonl"),
            "allowlist_path": str(self.etc / "allowlist.json"),
            "proxied_service": "stories",
            "user_upstreams": places(stories),
            "spm_upstreams": places(spm),
        }

    def watcher_config(self):
        return {
            "logs": {
                name: str(self.log / f"{name}.jsonl") for name in ("home", "front", "owner_admin")
            },
            "watched": {
                "whitelist": str(self.whitelist),
                "approved_passkeys": str(self.approved),
                "code": str(GATEHOUSE / "src" / "gatehouse"),
            },
            "output_path": str(self.var / "output.jsonl"),
            "state_path": str(self.var / "state.json"),
            "poll_interval_s": 0.1,
        }


@pytest.fixture
def machine(tmp_path, monkeypatch):
    made = Machine(tmp_path)
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "creds"))
    return made


# --- What answers behind `front` -----------------------------------------------------------------


@dataclass
class Seen:
    line: str
    headers: list
    body: bytes

    def all(self, name):
        return [value for key, value in self.headers if key.lower() == name.lower()]


class FakeService:
    """One person's SillyTavern or SPM. It tries to set Gatehouse's cookies in every answer."""

    def __init__(self, name):
        self.name = name
        self.seen = []

    async def start(self):
        self.server = await asyncio.start_server(self._serve, ADDR_A, 0)
        self.address = self.server.sockets[0].getsockname()

    async def stop(self):
        self.server.close()
        await self.server.wait_closed()

    async def _serve(self, reader, writer):
        with contextlib.suppress(asyncio.IncompleteReadError, ConnectionError):
            head = await reader.readuntil(b"\r\n\r\n")
            line, *rest = head[:-4].decode("latin-1").split("\r\n")
            seen = Seen(line, [tuple(item.split(": ", 1)) for item in rest], b"")
            seen.body = await reader.readexactly(int((seen.all("Content-Length") or ["0"])[0]))
            self.seen.append(seen)
            body = f"{self.name}: {PHRASE}".encode()
            writer.write(
                b"HTTP/1.1 200 OK\r\nContent-Type: text/plain\r\n"
                b"Set-Cookie: __Host-gh_session=evil; Path=/; Secure\r\n"
                b"set-cookie: __HOST-GH_ticket=evil; Path=/; Secure\r\n"
                b"Set-Cookie: =__Host-gh_session=evil; Path=/; Secure\r\n"
                b"Set-Cookie: own=kept; Path=/\r\nGatehouse-Verified: u_sample01\r\n"
                b"Content-Length: %d\r\n\r\n%s" % (len(body), body)
            )
            await writer.drain()
        writer.close()


@dataclass
class Reply:
    status: int
    headers: list
    body: bytes

    def all(self, name):
        return [value for key, value in self.headers if key.lower() == name.lower()]

    @property
    def json(self):
        return json.loads(self.body)


# --- Everything together -------------------------------------------------------------------------


class Site:
    def __init__(self, machine, monkeypatch):
        self.machine = machine
        self.google = slice1.FakeGoogle(SimpleNamespace(wall=time.time))
        monkeypatch.setattr(
            home_main,
            "GoogleOidcProvider",
            functools.partial(
                GoogleOidcProvider, transport=httpx.MockTransport(self.google)
            ),
        )
        self.stories = {PRIVILEGED: FakeService("stories-one")}
        self.spm = {user: FakeService(f"spm-{user}") for user in PEOPLE}
        self.secrets = set()  # every value that no log may hold
        self.tls = ssl.create_default_context(cafile=machine.etc / "cert")

    async def __aenter__(self):
        for service in (*self.stories.values(), *self.spm.values()):
            await service.start()
        self.watcher = watcher_main.make_watcher(
            watcher_main.load_settings(self.machine.watcher_config())
        )
        self.alerts = []
        folder = self.machine.folder / "off-machine"
        folder.mkdir()
        self.mirror = folder / "mirror.jsonl"
        self.collector = WatcherCollector(self.mirror, folder / "state.json", self.alerts.append)
        assert self.watch() == []

        self.stop = asyncio.Event()
        home = home_main.load_settings(self.machine.home_config())
        front = front_main.load_settings(self.machine.front_config(self.stories, self.spm))
        self.settings = front
        self.tasks = [asyncio.create_task(home_main.run(home, self.stop))]
        await asyncio.sleep(0)  # `home` listens before `front` first asks
        self.tasks.append(asyncio.create_task(front_main.run(front, self.stop)))
        probe = Browser(self, ADDR_PROBE)
        async with asyncio.timeout(15):
            while True:
                with contextlib.suppress(ConnectionRefusedError):
                    # Neither counted nor logged without a cookie.
                    if (await probe.ask("home", "/api/me")).status == 404:
                        return self
                await asyncio.sleep(0.02)

    async def __aexit__(self, *_exc):
        self.stop.set()
        async with asyncio.timeout(10):
            await asyncio.gather(*self.tasks)
        for service in (*self.stories.values(), *self.spm.values()):
            await service.stop()

    def watch(self):
        """The watcher looks once and the admin machine fetches. Returns the new alerts."""
        before = len(self.alerts)
        self.watcher.poll()
        output = self.machine.var / "output.jsonl"
        self.collector.pull_once(
            lambda last: output.read_text("ascii").splitlines(keepends=True)[last:]
        )
        assert self.collector.check_liveness()
        assert self.mirror.read_bytes() == output.read_bytes()
        return self.alerts[before:]

    def events(self, name):
        text = (self.machine.log / f"{name}.jsonl").read_text("ascii")
        return [json.loads(line) for line in text.splitlines()]

    def names(self, name):
        return [event["event"] for event in self.events(name)]

    def refusals(self):
        return [
            (event["route"], event["outcome"])
            for event in self.events("front")
            if event["event"] == "request_refused"
        ]

    async def send(self, port, raw, address, *, tls=True):
        options = {"ssl": self.tls, "server_hostname": HOST} if tls else {}
        reader, writer = await asyncio.open_connection(
            ADDR_A, self.machine.ports[port], local_addr=(address, 0), **options
        )
        try:
            async with asyncio.timeout(15):
                writer.write(raw)
                return await reader.read()
        finally:
            writer.close()
            with contextlib.suppress(OSError):
                await writer.wait_closed()

    async def api(self, method, target, key, *extra, address=ADDR_A, body=b""):
        headers = [("Host", self.host("api")), *extra]
        if key is not None:
            headers.append(("Authorization", f"Bearer {key}"))
        if body:
            headers += [("Content-Type", "application/json"), ("Content-Length", str(len(body)))]
        return parse(await self.send("api", raw_request(method, target, headers, body), address))

    def host(self, port):
        return f"{HOST}:{self.machine.ports[port]}"

    def approve(self, user, code, address):
        """The owner's command line."""
        machine = self.machine
        arguments = ["--waiting", str(machine.waiting), "--approved", str(machine.approved)]
        arguments += ["--audit", str(machine.log / "owner_admin.jsonl"), "--user", user]
        return passkey_admin.main(["approve", *arguments, "--code", code, "--device", address])


def raw_request(method, target, headers, body=b""):
    lines = [f"{method} {target} HTTP/1.1", *(f"{name}: {value}" for name, value in headers)]
    return "\r\n".join([*lines, "", ""]).encode("latin-1") + body


def parse(data):
    head, _, body = data.partition(b"\r\n\r\n")
    line, *rest = head.decode("latin-1").split("\r\n")
    headers = [tuple(item.split(": ", 1)) for item in rest]
    return Reply(int(line.split(" ")[1]), headers, body)


class Browser:
    """One device. Like a browser, it sends its cookies to every port of the host."""

    def __init__(self, site, address):
        self.site, self.address = site, address
        self.jar = {}  # name: value and SameSite
        self.csrf = None

    async def ask(self, port, target, *, method="GET", mode="cors", fetched="same-origin",
                  origin=None, csrf=None, extra=(), body=None):  # fmt: skip
        headers = [
            ("Host", self.site.host(port)),
            ("Sec-Fetch-Mode", mode),
            ("Sec-Fetch-Site", fetched),
            *extra,
        ]
        cookies = [
            f"{name}={value}"
            for name, (value, same_site) in self.jar.items()
            if fetched != "cross-site" or same_site == "Lax"
        ]
        if cookies:
            headers.append(("Cookie", "; ".join(cookies)))
        if origin is not None:
            headers.append(("Origin", origin))
        if csrf is not None:
            headers.append(("Gatehouse-CSRF", csrf))
        data = b""
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            headers += [("Content-Type", "application/json"), ("Content-Length", str(len(data)))]
        raw = raw_request(method, target, headers, data)
        reply = parse(await self.site.send(port, raw, self.address))
        for line in reply.all("Set-Cookie"):
            self._keep(line)
        return reply

    def _keep(self, line):
        pair, *attributes = line.split("; ")
        name, _, value = pair.partition("=")
        if name.startswith("__Host-"):
            assert {"Path=/", "Secure", "HttpOnly"} <= set(attributes)
        same_site = next((a[9:] for a in attributes if a.startswith("SameSite=")), "Lax")
        if "Max-Age=0" in attributes:
            self.jar.pop(name, None)
        else:
            self.jar[name] = (value, same_site)
            if name.startswith("__Host-"):
                self.site.secrets.add(value)

    async def visit(self, port, target, fetched="same-origin"):
        return await self.ask(port, target, mode="navigate", fetched=fetched)

    async def post(self, port, target, fields, **changes):
        changes = {"origin": self.site.machine.origins[port], "csrf": self.csrf, **changes}
        return await self.ask(port, target, method="POST", body=fields, **changes)

    async def page_token(self, target):
        """Open a page of the confirm site, and take its request token."""
        page = await self.visit("confirm", target)
        assert page.status == 200, target
        found = re.search(rb'name="gatehouse_csrf" content="([A-Za-z0-9_-]{43})"', page.body)
        self.csrf = found[1].decode()
        self.site.secrets.add(self.csrf)
        return page

    # Whole steps of a visit

    async def google(self, user):
        """From the home page through Google to the confirm site."""
        site = self.site
        assert (await self.visit("home", "/", "none")).status == 200
        started = await self.visit("home", "/auth/start")
        assert started.status == 303
        site.google.email, site.google.sub = PEOPLE[user]
        back = site.google.consent(started.all("Location")[0])
        site.secrets |= set(back.values())
        landed = await self.visit("home", f"/auth/callback?{urlencode(back)}", "cross-site")
        site.secrets.add(site.google.id_tokens[-1])
        assert landed.status == 303
        assert landed.all("Location") == [f"{site.machine.origins['confirm']}/signin"]
        assert "__Host-gh_attempt" not in self.jar
        await self.page_token("/signin")

    async def register(self, passkey):
        begun = await self.post("confirm", "/register/begin", {})
        client = {"origin": self.site.machine.origins["confirm"]}
        answer = passkey.create(begun.json["public_key"], client=client)
        fields = {"ceremony_id": begun.json["ceremony_id"], "credential": answer}
        done = await self.post("confirm", "/register/finish", fields)
        assert done.status == 200 and "__Host-gh_ticket" not in self.jar
        self.site.secrets.add(done.json["code"])
        return done.json["code"]

    async def confirm(self, path, passkey, fields=None):
        """`/signin` or `/key`: begin, touch the passkey, finish."""
        begun = await self.post("confirm", f"{path}/begin", fields or {})
        assert begun.status == 200
        client = {"origin": self.site.machine.origins["confirm"]}
        answer = passkey.get(begun.json["public_key"], client=client)
        answered = {"ceremony_id": begun.json["ceremony_id"], "credential": answer}
        return await self.post("confirm", f"{path}/finish", answered)

    async def sign_in(self, user, passkey):
        await self.google(user)
        done = await self.confirm("/signin", passkey)
        assert done.status == 200
        assert done.json == {"next": f"{self.site.machine.origins['home']}/"}

    async def join(self, user, passkey):
        """The first visit, the owner's approval, and the second visit."""
        await self.google(user)
        code = await self.register(passkey)
        assert self.site.approve(user, code, self.address) == 0
        await self.sign_in(user, passkey)

    async def issue_key(self, passkey):
        await self.page_token("/key?action=issue")
        done = await self.confirm("/key", passkey, {"action": "issue"})
        assert done.status == 200
        key = done.json["key"]
        self.site.secrets |= {key, key[-4:] + '"'}
        return key

    async def home_token(self):
        self.csrf = (await self.ask("home", "/api/session")).json["csrf"]
        self.site.secrets.add(self.csrf)


def run(machine, monkeypatch, scenario):
    async def whole():
        async with Site(machine, monkeypatch) as site:
            await scenario(site)
        return site

    return asyncio.run(whole())


def alert_names(alerts):
    assert {alert["channel"] for alert in alerts} <= {"single"}
    return [(alert["event"], alert.get("user") or alert.get("target")) for alert in alerts]


# --- Whole visits --------------------------------------------------------------------------------


@needs_unix
def test_the_channel_is_a_real_unix_socket(machine, monkeypatch):
    """Skipped where the tests above and below had to do with a socket pair."""

    async def scenario(site):
        path = machine.folder / "run" / "home.sock"
        assert path.is_socket()
        assert path.stat().st_mode & 0o777 == 0o660
        assert (await Browser(site, ADDR_A).visit("home", "/")).status == 200

    run(machine, monkeypatch, scenario)
    assert not (machine.folder / "run" / "home.sock").exists()


def test_a_privileged_persons_whole_visit(machine, monkeypatch):
    one = PRIVILEGED

    async def scenario(site):
        browser, passkey = Browser(site, ADDR_A), Passkey()
        origins = machine.origins

        # The first visit ends with a passkey that waits, and no session.
        await browser.google(one)
        code = await browser.register(passkey)
        assert (await browser.ask("home", "/api/me")).body == REFUSED
        assert alert_names(site.watch()) == [
            ("passkey_waiting", one),
            ("google_id_recorded", one),
        ]

        # The owner compares the code and the device. Wrong ones change nothing.
        wrong = "000000" if code != "000000" else "111111"
        assert site.approve(one, wrong, ADDR_A) == 1
        assert site.approve(one, code, ADDR_B) == 1
        assert site.watch() == []
        assert site.approve(one, code, ADDR_A) == 0
        assert alert_names(site.watch()) == [
            ("file_changed", "approved_passkeys"),  # the watcher's own look at the file
            ("passkey_approved", one),
        ]

        await browser.sign_in(one, passkey)
        assert alert_names(site.watch()) == [("session_new_device", one)]

        page = await browser.visit("home", "/")
        assert page.status == 200 and b"Gatehouse is an alpha" in page.body
        me = await browser.ask("home", "/api/me")
        assert me.json["name"] == "Sample One"
        assert [(item["id"], item["kind"], item["url"]) for item in me.json["services"]] == [
            ("stories", "proxied", f"{origins['proxied']}/"),
            ("spm", "keyed_api", f"{origins['api']}/v1"),
            ("agent", "link", "https://agent.example.com/"),
        ]
        none = {"state": "none", "last_four": None, "expires": None, "last_used_day": None}
        assert (await browser.ask("home", "/api/key")).json == none

        # SillyTavern, a page and a change.
        stories = site.stories[one]
        assert (await browser.visit("proxied", "/")).body == f"stories-one: {PHRASE}".encode()
        chat = {"mes": PHRASE}
        assert (await browser.post("proxied", "/api/chats/save", chat, csrf=None)).status == 200
        assert [seen.line for seen in stories.seen] == [
            "GET / HTTP/1.1",
            "POST /api/chats/save HTTP/1.1",
        ]
        assert json.loads(stories.seen[1].body) == chat
        assert site.watch() == []

        # The SPM key, used by an app on another device. Nothing in it can name another person.
        key = await browser.issue_key(passkey)
        assert alert_names(site.watch()) == [("key_issued", one)]
        spm = site.spm[one]
        pretend = ("X-SPM-User", BASIC)
        reply = await site.api("POST", CHAT, key, pretend, address=ADDR_C, body=QUESTION)
        assert (reply.status, reply.body) == (200, f"spm-{one}: {PHRASE}".encode())
        assert (await site.api("GET", MODELS, key)).status == 200
        assert [seen.line for seen in spm.seen] == [
            f"POST {CHAT} HTTP/1.1",
            f"GET {MODELS} HTTP/1.1",
        ]
        assert spm.seen[0].body == QUESTION
        for seen in spm.seen:
            assert seen.all("X-SPM-User") == [one]
            assert not seen.all("Authorization") and not seen.all("Cookie")
        assert site.spm[BASIC].seen == []
        assert alert_names(site.watch()) == [("key_new_device", one)]
        state = (await browser.ask("home", "/api/key")).json
        assert (state["state"], state["last_four"]) == ("active", key[-4:])
        assert state["last_used_day"] is not None

        # Sign-out. The old cookie is worth nothing, and the key goes on (contract 3.3).
        old = dict(browser.jar)
        await browser.home_token()
        assert (await browser.post("home", "/api/session/end", {})).json == {"ok": True}
        assert "__Host-gh_session" not in browser.jar
        browser.jar = old
        assert (await browser.ask("home", "/api/me")).body == REFUSED
        assert (await browser.visit("proxied", "/")).status == 404
        assert (await site.api("GET", MODELS, key)).status == 200
        assert site.watch() == []

    site = run(machine, monkeypatch, scenario)
    assert site.names("home") == [
        "signin_started",
        "google_id_recorded",
        "signin_verified",
        "signin_started",
        "signin_verified",
    ]
    assert site.names("front") == [
        "home_available",
        "ticket_made",
        "passkey_waiting",
        "ticket_made",
        "session_new_device",
        "session_started",
        "key_issued",
        "key_new_device",
        "session_ended",
        "request_refused",
        "request_refused",
    ]
    assert site.names("owner_admin") == ["passkey_approved"]
    # The chain on the admin machine is whole, from the first record to the last.
    records = [json.loads(line) for line in site.mirror.read_text("ascii").splitlines()]
    assert [record["seq"] for record in records] == list(range(1, len(records) + 1))
    assert {record["channel"] for record in records} == {"heartbeat", "single"}


def test_a_basic_persons_whole_visit(machine, monkeypatch):
    async def scenario(site):
        browser, passkey = Browser(site, ADDR_B), Passkey()
        await browser.join(BASIC, passkey)
        me = (await browser.ask("home", "/api/me")).json
        assert [service["id"] for service in me["services"]] == ["spm"]

        # SillyTavern isn't theirs, by any route.
        assert (await browser.visit("proxied", "/")).status == 404
        reply = await browser.post("proxied", "/api/chats/save", {}, csrf=None)
        assert reply.body == REFUSED
        assert site.refusals() == [("proxied", "no_service")] * 2
        assert site.stories[PRIVILEGED].seen == []

        key = await browser.issue_key(passkey)
        reply = await site.api("POST", CHAT, key, address=ADDR_B, body=QUESTION)
        assert reply.body == f"spm-{BASIC}: {PHRASE}".encode()
        assert (await site.api("GET", MODELS, key, address=ADDR_B)).status == 200
        assert [seen.all("X-SPM-User") for seen in site.spm[BASIC].seen] == [[BASIC]] * 2
        assert site.spm[PRIVILEGED].seen == []
        await browser.home_token()
        assert (await browser.post("home", "/api/session/end-all", {})).json == {"ok": True}
        assert alert_names(site.watch()) == [
            ("file_changed", "approved_passkeys"),
            ("passkey_approved", BASIC),
            ("passkey_waiting", BASIC),
            ("session_new_device", BASIC),
            ("key_issued", BASIC),  # and used where the session is, so on no new device
            ("google_id_recorded", BASIC),
        ]

    run(machine, monkeypatch, scenario)


def test_two_people_side_by_side(machine, monkeypatch):
    async def scenario(site):
        one, two = Browser(site, ADDR_A), Browser(site, ADDR_B)
        first, second = Passkey(number=1), Passkey(number=2)
        await one.join(PRIVILEGED, first)
        await two.join(BASIC, second)

        # Another person's passkey, after one's own Google sign-in.
        thief = Browser(site, ADDR_C)
        await thief.google(PRIVILEGED)
        reply = await thief.confirm("/signin", second)
        assert (reply.status, reply.body) == (403, b'{"error":"start_again"}')
        site.watch()

        # A copied cookie on another device is refused, and alerts at once.
        thief.jar = dict(one.jar)
        assert (await thief.visit("proxied", "/")).status == 404
        assert alert_names(site.watch()) == [("session_wrong_device", PRIVILEGED)]
        assert site.stories[PRIVILEGED].seen == []

        # Off the whitelist: out at once, and for the other person nothing changes.
        machine.set_whitelist(services=())
        assert (await one.visit("proxied", "/")).status == 404
        assert (await two.ask("home", "/api/me")).status == 200
        assert alert_names(site.watch()) == [("file_changed", "whitelist")]

    run(machine, monkeypatch, scenario)


def test_home_stops(machine, monkeypatch):
    """GH-C10 with the real `home`: no answer from it, and no port lets anyone in."""

    async def scenario(site):
        browser = Browser(site, ADDR_A)
        await browser.join(PRIVILEGED, Passkey())
        site.tasks[0].cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await site.tasks.pop(0)
        reply = await browser.ask("home", "/api/me")
        assert (reply.status, reply.body) == (503, b'{"error":"unavailable"}')

    run(machine, monkeypatch, scenario)


# --- GH-C5: a hostile SillyTavern page -----------------------------------------------------------


def assert_unreadable(reply):
    """What keeps a page of another origin from reading an answer, or showing it in a frame."""
    assert not [name for name, _ in reply.headers if name.lower().startswith("access-control-")]
    assert reply.all("Cross-Origin-Resource-Policy") == ["same-origin"]
    assert reply.all("Cross-Origin-Opener-Policy") == ["same-origin"]
    assert "frame-ancestors 'none'" in reply.all("Content-Security-Policy")[0]
    assert reply.all("X-Content-Type-Options") == ["nosniff"]


def test_a_script_in_sillytavern_gets_nowhere(machine, monkeypatch):
    stories = machine.origins["proxied"]
    hostile = {"origin": stories, "fetched": "same-site"}

    async def scenario(site):
        browser, passkey = Browser(site, ADDR_A), Passkey()
        await browser.join(PRIVILEGED, passkey)
        started = site.names("home").count("signin_started")
        jar = dict(browser.jar)

        # No hidden sign-in: neither by fetch, frame nor image, nor by leading the tab there.
        for mode in ("cors", "no-cors", "navigate"):
            reply = await browser.ask("home", "/auth/start", mode=mode, **hostile)
            assert reply.status == 404 and not reply.all("Location")
            assert_unreadable(reply)
        assert site.names("home").count("signin_started") == started
        assert site.refusals() == [("auth_start", "wrong_fetch")] * 3

        # No key action, though it is given the right request token, which it can't read.
        await browser.page_token("/key?action=issue")
        for path, fields in (
            ("/key/begin", {"action": "issue"}),
            ("/key/finish", {"ceremony_id": "A" * 43, "credential": {}}),
            ("/key/revoke", {}),
        ):
            for origin in (stories, "null", None):
                reply = await browser.post(
                    "confirm", path, fields, origin=origin, fetched="same-site"
                )
                assert (reply.status, reply.body) == (404, REFUSED)
                assert_unreadable(reply)
        assert {outcome for _route, outcome in site.refusals()[3:]} == {"wrong_origin"}
        assert (await browser.ask("home", "/api/key")).json["state"] == "none"

        # Nor can it end a session.
        await browser.home_token()
        for path in ("/api/session/end", "/api/session/end-all"):
            assert (await browser.post("home", path, {}, **hostile)).body == REFUSED
        assert site.refusals()[-1] == ("api_session_end_all", "wrong_origin")

        # No preflight is ever answered, so no request with a header of its own leaves the browser.
        ask = (
            ("Access-Control-Request-Method", "POST"),
            ("Access-Control-Request-Headers", "gatehouse-csrf"),
        )
        for port, path in (("home", "/api/session/end"), ("confirm", "/key/begin")):
            reply = await browser.ask(port, path, method="OPTIONS", extra=ask, **hostile)
            assert reply.status == 404
            assert_unreadable(reply)

        # The browser sends these with the person's cookies, and keeps the answers from the script.
        for port, path in (
            ("home", "/"),
            ("home", "/api/me"),
            ("home", "/api/session"),
            ("home", "/api/key"),
            ("confirm", "/key?action=issue"),
        ):
            assert_unreadable(await browser.ask(port, path, **hostile))
        assert browser.jar == jar  # the person is still signed in
        assert (await browser.ask("home", "/api/me")).status == 200
        assert "session_ended" not in site.names("front")

    run(machine, monkeypatch, scenario)


def test_sillytavern_never_meets_a_gatehouse_cookie(machine, monkeypatch):
    async def scenario(site):
        browser = Browser(site, ADDR_A)
        await browser.join(PRIVILEGED, Passkey())
        session = browser.jar["__Host-gh_session"]
        browser.jar["__Host-gh_ticket"] = browser.jar["__Host-gh_attempt"] = ("T" * 43, "Lax")
        browser.jar["st"] = ("mine", "Lax")
        faked = (("Gatehouse-Context", "x"), ("Remote-User", "admin"), ("Authorization", "x"))
        reply = await browser.ask("proxied", "/scripts/a.js", extra=faked)
        assert reply.status == 200
        assert reply.all("Set-Cookie") == ["own=kept; Path=/"]
        assert not reply.all("Gatehouse-Verified")
        assert browser.jar["__Host-gh_session"] == session

        [seen] = site.stories[PRIVILEGED].seen
        assert [value.strip() for value in seen.all("Cookie")] == ["st=mine"]
        assert not {"gatehouse-context", "remote-user", "authorization"} & {
            name.lower() for name, _ in seen.headers
        }
        assert session[0] not in repr(seen)

    run(machine, monkeypatch, scenario)


# --- GH-C18: hostile input, and TLS only ---------------------------------------------------------


def test_planted_script_and_control_characters(machine, monkeypatch):
    machine.set_whitelist(name=f"{SCRIPT}\"'&")

    async def scenario(site):
        browser, passkey = Browser(site, ADDR_A), Passkey()
        await browser.join(PRIVILEGED, passkey)

        # A name with script in it is only ever data: JSON that no browser takes for a page.
        me = await browser.ask("home", "/api/me")
        assert me.json["name"] == f"{SCRIPT}\"'&"
        assert me.all("Content-Type") == ["application/json"]
        assert me.all("X-Content-Type-Options") == ["nosniff"]
        for port, target in (("home", "/"), ("confirm", "/key?action=issue")):
            page = await browser.visit(port, target)
            assert page.status == 200 and b"alert(1)" not in page.body
            assert "script-src 'self'" in page.all("Content-Security-Policy")[0]

        def request(target, *headers, port="home", method="GET", body=b""):
            named = [("Host", site.host(port)), *headers]
            if body:
                named.append(("Content-Length", str(len(body))))
            return port, raw_request(method, target, named, body)

        script = SCRIPT.replace(" ", "")
        token = ("Gatehouse-CSRF", script)
        as_json = ("Content-Type", "application/json")
        origin = ("Origin", machine.origins["confirm"])
        planted = [
            request(f"/{script}"),
            request(f"/?q={script}"),
            request(f"/static/{script}.js"),
            request(f"/auth/callback?state={script}&code={script}"),
            request("/", ("X-Note", "a\x01b")),
            request("/", ("X-Note", "a\x00b")),
            request("/", ("X-Note", "a\x7fb")),
            request("/", ("X-Note", "a\rSet-Cookie: x=y")),
            request("/", ("Host", script)),
            request("/\x07"),
            request(f"/key?action={script}", port="confirm"),
            request("/signin/begin", origin, token, as_json, port="confirm", method="POST",
                    body=json.dumps({script: "\x00"}).encode()),
            request("/scripts/%00", port="proxied"),
            request("/scripts/%2e%2e/%0d%0a", port="proxied"),
            request(CHAT, ("Authorization", f"Bearer {script}"), as_json, port="api",
                    method="POST", body=QUESTION),
        ]  # fmt: skip
        # At once, as `front` lingers after bad framing, and each from a device of its own.
        answers = await asyncio.gather(
            *(site.send(port, raw, f"127.0.1.{n}") for n, (port, raw) in enumerate(planted, 1))
        )
        for (_port, raw), answer in zip(planted, answers, strict=True):
            reply = parse(answer)
            assert reply.status == 404, raw
            assert b"alert" not in reply.body and "alert" not in repr(reply.headers)
            assert not [line for line in reply.all("Set-Cookie") if "Max-Age=0" not in line]

        # With the right token, so that the body itself is what is refused.
        await browser.page_token("/key?action=issue")
        for body in (
            {"action": SCRIPT},
            {"action": "issue\x00"},
            {"action": "issue", SCRIPT: 1},
            b'{"action":"issue","action":"issue"}',
            b'{"action":"issue"',
            b'{"action":"iss\x01ue"}',
            b"\xff\xfe",
        ):
            assert (await browser.post("confirm", "/key/begin", body)).body == REFUSED
            assert site.refusals()[-1] == ("key_begin", "bad_body")
        assert site.stories[PRIVILEGED].seen == site.spm[PRIVILEGED].seen == []
        logs = "".join(path.read_text("ascii") for path in machine.log.iterdir())
        assert "alert" not in logs and "\\u00" not in logs
        site.watch()
        assert "log_tampered" not in site.mirror.read_text("ascii")

        # A control character in a name makes the whole file invalid: nobody gets in.
        machine.set_whitelist(name="Sample\x1b[2J")
        assert (await browser.ask("home", "/api/me")).status == 503

    run(machine, monkeypatch, scenario)


def test_only_tls_is_spoken(machine, monkeypatch):
    async def scenario(site):
        assert site.settings.tls.minimum_version == ssl.TLSVersion.TLSv1_2
        for port in PORTS:
            raw = raw_request("GET", "/", [("Host", site.host(port))])
            with contextlib.suppress(ConnectionError):
                answer = await site.send(port, raw, ADDR_A, tls=False)
                assert b"HTTP" not in answer and b"Gatehouse" not in answer
            url = f"http://{ADDR_A}:{machine.ports[port]}/"
            async with httpx.AsyncClient(verify=site.tls, trust_env=False) as client:
                with pytest.raises(httpx.TransportError):
                    await client.get(url)
            reader, writer = await asyncio.open_connection(
                ADDR_A, machine.ports[port], ssl=site.tls, server_hostname=HOST
            )
            assert writer.get_extra_info("ssl_object").version() in ("TLSv1.2", "TLSv1.3")
            writer.close()
            await writer.wait_closed()
        assert site.names("front") == ["home_available"]  # none of it became a request
        assert (await Browser(site, ADDR_A).visit("home", "/")).status == 200

    run(machine, monkeypatch, scenario)


# --- GH-C13: nothing private in any log ----------------------------------------------------------


def test_nothing_private_in_any_log(machine, monkeypatch, caplog, capfd):
    async def scenario(site):
        browser, passkey = Browser(site, ADDR_A), Passkey()
        await browser.join(PRIVILEGED, passkey)
        key = await browser.issue_key(passkey)
        await browser.post("proxied", "/api/chats/save", {"mes": PHRASE}, csrf=None)
        await site.api("POST", CHAT, key, body=QUESTION)

        # And everything that goes wrong.
        note = ("X-Note", PHRASE)
        await site.api("POST", CHAT, "gst_" + "x" * 43, note, body=QUESTION)
        await site.api("GET", f"{MODELS}?key={key}", key)
        await browser.visit("home", "/auth/callback?code=CANARYcode&state=CANARYstate")
        await browser.ask("proxied", "/CANARYpath?q=CANARYquery", extra=[note])
        await browser.post("confirm", "/key/begin", {"action": PHRASE})
        await browser.post("home", "/api/session/end", {}, csrf="CANARY")
        await browser.google(PRIVILEGED)
        await browser.confirm("/signin", Passkey(number=3))
        other = Browser(site, ADDR_B)
        other.jar = dict(browser.jar)
        await other.ask("home", "/api/me")
        site.google.override = failing_google
        await browser.visit("home", "/auth/start")
        await browser.visit("home", "/auth/callback?code=CANARYcode&state=CANARYstate")
        with (machine.log / "home.jsonl").open("a") as log:  # as a taken-over `home` might
            log.write(json.dumps({"event": "signin_started", "note": PHRASE}) + "\n")
        site.watch()
        site.secrets |= {passkey.id, passkey.handle}

    async def failing_google(_request):
        return httpx.Response(500, text=PHRASE)

    with caplog.at_level(logging.DEBUG):
        site = run(machine, monkeypatch, scenario)
    planted_log = (machine.log / "home.jsonl").read_text("ascii").splitlines()
    assert PHRASE in planted_log.pop()
    captured = capfd.readouterr()
    assert captured.err == ""
    assert captured.out == "Approved. The person can sign in with this passkey now.\n"
    places = {
        "home.jsonl": "\n".join(planted_log),
        "front.jsonl": (machine.log / "front.jsonl").read_text("ascii"),
        "owner_admin.jsonl": (machine.log / "owner_admin.jsonl").read_text("ascii"),
        "watcher output": (machine.var / "output.jsonl").read_text("ascii"),
        "watcher state": (machine.var / "state.json").read_text("ascii"),
        "mirror": site.mirror.read_text("ascii"),
        "alerts": json.dumps(site.alerts),
        "logging": caplog.text,
    }
    assert "log_tampered" in places["mirror"] and "passkey_failed" in places["front.jsonl"]
    email, sub = PEOPLE[PRIVILEGED]
    fixed = {email, sub, slice1.CLIENT_SECRET, slice1.ACCESS_TOKEN, machine.source_key, ADDR_A}
    fixed |= {ADDR_B, PHRASE, "gst_", "canary", "@gmail.com", "Sample One", HOST}
    assert len(site.secrets) > 15
    for secret in fixed | site.secrets:
        # Not inside a longer number or digest, where six digits may well turn up by chance.
        pattern = re.compile(rf"(?<![0-9a-f]){re.escape(secret)}(?![0-9a-f])", re.IGNORECASE)
        for place, text in places.items():
            assert pattern.search(text) is None, (place, "holds something private")


# --- GH-C17: the code that is deployed -----------------------------------------------------------


def trees():
    return [(path.stem, ast.parse(path.read_text("utf-8"))) for path in SOURCES]


def words_of(tree):
    """Every name, and every string that isn't a docstring."""
    documented = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    docs = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, documented) and node.body and isinstance(node.body[0], ast.Expr)
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs:
            yield node.value
        for name in ("id", "attr", "arg", "name"):
            if isinstance(getattr(node, name, None), str):
                yield getattr(node, name)


def test_the_code_imports_no_ai_and_little_else():
    ai = re.compile(r"openai|anthropic|genai|generativeai|gemini|litellm|langchain|ollama|mistral"
                    r"|cohere|transformers|torch|llama", re.IGNORECASE)  # fmt: skip
    outside = set()
    for name, tree in trees():
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found = {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                found = {node.module}
            else:
                continue
            assert not [module for module in found if ai.search(module)], name
            outside |= {module.partition(".")[0] for module in found} - sys.stdlib_module_names
        text = "\n".join(words_of(tree)).replace("OpenAI-compatible", "")  # on the home page
        assert ai.search(text) is None, name
        assert not {"__import__", "eval", "exec", "import_module"} & set(words_of(tree)), name
    assert outside == {"cryptography", "httpx"}


def test_the_code_has_no_bypass():
    banned = re.compile(r"debug|bypass|backdoor|test_?(?:user|account|mode)|skip_?(?:auth|check)"
                        r"|insecure|changeme|default_?password|CERT_NONE|no_?auth\b"
                        r"|master_?key|breakpoint", re.IGNORECASE)  # fmt: skip
    environment, secrets = {}, {}
    for name, tree in trees():
        words = list(words_of(tree))
        assert not [word for word in words if banned.search(word)], name
        if {"environ", "getenv", "environb"} & set(words):
            environment[name] = [word for word in words if word.isupper() and "CRED" in word]
        for node in ast.walk(tree):  # a password or secret given a fixed value
            pairs = []
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name):
                pairs = [(node.targets[0].id, node.value)]
            elif isinstance(node, ast.keyword):
                pairs = [(node.arg or "", node.value)]
            for label, value in pairs:
                if re.search(r"password|secret", label, re.IGNORECASE) and isinstance(
                    value, ast.Constant
                ):
                    secrets.setdefault(name, []).append((label, value.value))
    # One setting comes from the environment: where systemd put the credential.
    assert environment == {"home_main": ["CREDENTIALS_DIRECTORY"]}
    # The name of a file; and "" so that a locked TLS key fails instead of asking.
    assert secrets.pop("front_main") == [("password", "")]
    assert secrets.pop("home_main") == [
        ("SECRET_NAME", "google_client_secret"),
        ("MAX_SECRET_BYTES", 4096),
    ]
    assert secrets == {}


def test_the_code_serves_only_the_contracts_routes():
    contract = {
        "/", "/api/me", "/api/session", "/api/key", "/api/session/end", "/api/session/end-all",
        "/auth/start", "/auth/callback", "/internal/health", "/signin", "/signin/begin",
        "/signin/finish", "/register/begin", "/register/finish", "/key", "/key/begin",
        "/key/finish", "/key/revoke", CHAT, MODELS,
    }  # fmt: skip
    servers = {"front_server", "front_session_api", "confirm_site", "key_routes", "home_server",
               "home_auth", "home_channel", "home_main", "front_main"}  # fmt: skip
    found = set()
    for name, tree in trees():
        if name in servers:
            found |= {word for word in words_of(tree) if re.fullmatch(r"/(?:\w[\w/.-]*)?", word)}
    assert found == contract


def test_the_code_never_prints_or_logs():
    methods = {"debug", "info", "warning", "error", "exception", "critical", "log", "basicConfig"}
    for name, tree in trees():
        words = set(words_of(tree))
        if name != "passkey_admin":
            assert "print" not in words, name
        assert not {"stdout", "stderr", "traceback", "warnings", "syslog", "print_exc"} & words
        imported = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import | ast.ImportFrom)
            for alias in node.names
        }
        if name == "google_oidc":
            continue
        assert "logging" not in imported | words, name
        assert not {
            node.func.attr
            for node in ast.walk(tree)
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
        } & methods, name
    # The one use of logging: to silence the two HTTP libraries.
    tree = dict(trees())["google_oidc"]
    [silence] = [node for node in tree.body if getattr(node, "name", "") == "_silence_http_loggers"]
    uses = [n for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id == "logging"]
    inside = [n for n in ast.walk(silence) if isinstance(n, ast.Name) and n.id == "logging"]
    assert len(uses) == len(inside) == 3  # getLogger, NullHandler, CRITICAL
    attributes = {node.attr for node in ast.walk(silence) if isinstance(node, ast.Attribute)}
    assert not methods & attributes
    for library in ("httpx", "httpcore"):
        logger = logging.getLogger(library)
        assert not logger.propagate and not logger.isEnabledFor(logging.CRITICAL)


# --- GH-C17: the units and the installer ---------------------------------------------------------


def unit(name):
    """Section to key to values."""
    sections = {}
    for line in (DEPLOY / f"gatehouse-{name}.service").read_text("utf-8").splitlines():
        if line.startswith("["):
            section = sections.setdefault(line.strip("[]"), {})
        elif line and not line.startswith("#"):
            key, _, value = line.partition("=")
            section.setdefault(key, []).append(value)
    return sections


@pytest.mark.parametrize("name", ["home", "front", "watcher"])
def test_units_are_hardened(name):
    sections = unit(name)
    service = sections["Service"]
    wanted = {
        "PrivateDevices": "yes",
        "NoNewPrivileges": "yes",
        "ProtectSystem": "strict",
        "ProtectHome": "yes",
        "PrivateTmp": "yes",
        "CapabilityBoundingSet": "",
        "AmbientCapabilities": "",
        "User": f"gh-{name}",
        "LimitCORE": "0",
    }
    assert {key: service.get(key) for key in wanted} == {
        key: [value] for key, value in wanted.items()
    }
    assert "PYTHONDONTWRITEBYTECODE=1" in service["Environment"]
    assert sections["Unit"]["Requires"] == ["egress-rules.service"]
    assert "egress-rules.service" in sections["Unit"]["After"][0].split()
    [command] = service["ExecStart"]
    assert command.endswith(
        f" -m gatehouse.{name}_main --config /etc/gatehouse/{name}.json"
    ) and command.startswith("/usr/bin/python3 -sP ")
    # It may write its own state and its log, never code or configuration (GH-R27).
    writable = service["ReadWritePaths"][0].split()
    assert f"/var/lib/gatehouse/{name}" in writable
    assert set(writable) <= {f"/var/lib/gatehouse/{name}", "/var/log/gatehouse"}
    assert service.get("PrivateNetwork") == (["yes"] if name == "watcher" else None)


def test_what_each_unit_alone_has():
    home, front, watcher = (unit(name)["Service"] for name in ("home", "front", "watcher"))
    secret = "google_client_secret:/etc/gatehouse/secrets/google_client_secret"
    assert home["LoadCredential"] == [secret]
    assert "google" not in (DEPLOY / "gatehouse-front.service").read_text("utf-8")
    assert "LoadCredential" not in watcher
    # The channel's folder: `home` makes the socket in it, the group may pass, others may not.
    assert (home["RuntimeDirectory"], home["RuntimeDirectoryMode"]) == (["gatehouse"], ["0750"])
    assert home["Group"] == front["SupplementaryGroups"] == ["gh-channel"]
    assert watcher["SupplementaryGroups"] == ["gh-logs"]
    assert watcher["RestrictAddressFamilies"] == ["none"]


def test_the_installer():
    """Read and parsed only. Nothing here runs it."""
    checked = subprocess.run(["bash", "-n", INSTALLER], capture_output=True, check=False)
    assert (checked.returncode, checked.stderr) == (0, b"")
    text = INSTALLER.read_text("utf-8")
    code = [line for line in text.splitlines() if not line.lstrip().startswith("#")]
    assert code[0] == "set -euo pipefail"
    for needed in (
        '"$(id -u)" == 0',
        "useradd --system",
        "--shell /usr/sbin/nologin",
        'chattr +a "$GOOGLE_IDS"',
        "known_devices.json",
        "waiting_passkeys.json",
        "approved_passkeys.json",
        "keys.json",
        "source.key",
        "home gh-home\nfront gh-front\nowner_admin root\n",
        '-g gh-logs -m 0640 /dev/null "$log"',
    ):
        assert needed in text, needed
    # It leaves the firewall alone, fetches nothing and starts nothing.
    for line in code:
        assert not re.search(r"(?<!\.)\b(?:curl|wget|nft|firewall-cmd|iptables|dnf)\b", line)
        assert not re.search(r"systemctl (?!daemon-reload)", line)


def documents():
    """The JSON files the installer writes."""
    text = INSTALLER.read_text("utf-8")
    found = re.findall(r"owner_file \"\$ETC/(\S+)\" <<'JSON'\n(.*?)\nJSON\n", text, re.DOTALL)
    return {name: json.loads(body) for name, body in found}


def test_the_installers_files_are_what_the_services_read(tmp_path, machine, monkeypatch):
    files = documents()
    empty = whitelist_module.parse_whitelist(json.dumps(files["whitelist.json"]).encode())
    assert not empty.users
    assert passkeys.parse_approved(json.dumps(files["approved_passkeys.json"]).encode()) == ()
    settings = watcher_main.load_settings(files["watcher.json"])
    assert set(settings.watched) >= {"whitelist", "approved_passkeys", "code", "config_home"}

    # The examples name accounts and files of the real machine. Those alone are replaced.
    home, front = files["home.json.example"], files["front.json.example"]
    assert home["front_user"] == "gh-front" and front["home_user"] == "gh-home"
    assert home["socket_path"] == front["socket_path"]
    ours = machine.home_config()
    home_main.load_settings({**home, **{k: ours[k] for k in ("front_user", "event_log_path")}})
    ours = machine.front_config()
    replaced = ("home_user", "event_log_path", "allowlist_path", "tls_cert_path", "tls_key_path")
    front_main.load_settings({**front, **{k: ours[k] for k in replaced}})

    # The empty records it makes load.
    text = INSTALLER.read_text("utf-8")
    for name in ("known_devices", "waiting_passkeys", "keys"):
        [body] = re.findall(rf"echo '(\S+)' >\"\$part/{name}\.json\"", text)
        write({"known_devices": machine.var / "known.json", "waiting_passkeys": machine.waiting,
               "keys": machine.var / "keys.json"}[name], body)  # fmt: skip

    async def scenario(site):
        assert (await Browser(site, ADDR_A).visit("home", "/")).status == 200

    run(machine, monkeypatch, scenario)


def test_package_metadata():
    import tomllib

    project = tomllib.loads((GATEHOUSE / "pyproject.toml").read_text("utf-8"))["project"]
    assert project["name"] == "gatehouse"
    assert sorted(re.match(r"[a-z]+", item)[0] for item in project["dependencies"]) == [
        "cryptography",
        "httpx",
    ]


# --- The entry points ----------------------------------------------------------------------------

MAINS = {"home": home_main, "front": front_main, "watcher": watcher_main}


def config_file(machine, name, **changes):
    document = {**getattr(machine, f"{name}_config")(), **changes}
    document = {key: value for key, value in document.items() if value != "LEFT OUT"}
    return write(machine.etc / f"{name}.json", document, 0o644)


@pytest.fixture
def never_serves(monkeypatch):
    def fail(*_args):
        raise AssertionError("it started")

    for module in (home_main, front_main):
        monkeypatch.setattr(module, "run", fail)
    monkeypatch.setattr(watcher_main, "_serve", fail)


@pytest.mark.parametrize("name", MAINS)
def test_a_faulty_configuration_stops_the_start(name, machine, never_serves, capfd):
    main = MAINS[name].main
    path = config_file(machine, name)
    good = path.read_text("utf-8")
    assert main(["--config", str(path)]) == watcher_main.EXIT_FAULT  # it loaded, and "started"

    faults = [good[:-1], "[]", "null", "", good.replace("{", '{"CANARY": 1, ', 1)]
    first = good.partition(",")[0].lstrip("{")
    if name != "watcher":  # there the first field is an object
        faults.append(good.replace("{", f"{{{first}, ", 1))  # a repeated key
    for field, value in json.loads(good).items():
        for wrong in ("LEFT OUT", [], ""):
            if value != wrong:
                config_file(machine, name, **{field: wrong})
                faults.append(path.read_text("utf-8"))
    for text in faults:
        path.write_text(text, "utf-8")
        assert main(["--config", str(path)]) == watcher_main.EXIT_CONFIG, text

    path.write_text(good, "utf-8")
    path.chmod(0o664)
    assert main(["--config", str(path)]) == watcher_main.EXIT_CONFIG
    path.chmod(0o644)
    link = machine.etc / "link.json"
    link.symlink_to(path)
    for wrong in (link, machine.etc, machine.etc / "none.json"):
        assert main(["--config", str(wrong)]) == watcher_main.EXIT_CONFIG
    for arguments in ([], ["--config"], [str(path)], ["--config", str(path), "CANARY"],
                      ["--client-secret", "CANARY"]):  # fmt: skip
        assert main(arguments) == watcher_main.EXIT_USAGE
    assert capfd.readouterr() == ("", "")


def test_the_client_secret_comes_from_its_file_only(machine, never_serves, monkeypatch, capfd):
    credential = machine.folder / "creds" / "google_client_secret"
    settings = home_main.load_settings(machine.home_config())
    assert settings.oidc.client_secret == slice1.CLIENT_SECRET
    assert slice1.CLIENT_SECRET not in repr(settings)
    by_path = {**machine.home_config(), "client_secret_file": str(credential)}
    named = home_main.load_settings(by_path)
    assert named.oidc.client_secret == slice1.CLIENT_SECRET

    def outcome(**changes):
        return home_main.main(["--config", str(config_file(machine, "home", **changes))])

    assert outcome(client_secret="CANARY") == watcher_main.EXIT_CONFIG
    credential.chmod(0o444)
    assert outcome() == watcher_main.EXIT_CONFIG
    credential.chmod(0o600)
    for text in ("", "\n", "CANARY one\n", "CANARY\n\n", "CANARYé"):
        credential.write_text(text, "utf-8")
        assert outcome() == watcher_main.EXIT_CONFIG, text
    credential.write_text(slice1.CLIENT_SECRET)
    assert outcome() == watcher_main.EXIT_FAULT
    monkeypatch.delenv("CREDENTIALS_DIRECTORY")
    assert outcome() == watcher_main.EXIT_CONFIG
    assert capfd.readouterr() == ("", "")


def test_front_refuses_an_unsafe_setup(machine, never_serves, capfd):
    def outcome(**changes):
        return front_main.main(["--config", str(config_file(machine, "front", **changes))])

    config = machine.front_config()
    place = {"address": ADDR_A, "port": 1}
    for changes in (
        {"listen_address": "0.0.0.0"},
        {"listen_address": "::"},
        {"listen_address": HOST},
        {"api_port": machine.ports["home"]},
        {"api_port": True},
        {"confirm_origin": config["home_origin"]},
        {"home_origin": f"http://{HOST}:8443"},
        {"rp_id": "other.example.com"},
        {"provider_prefix": "https://accounts.google.com"},
        {"home_user": "no-such-account"},
        {"user_upstreams": {"u_sample01": {**place, "address": "localhost"}}},
        {"user_upstreams": {"admin": place}},
        {"user_upstreams": {"u_sample01": place, "u_sample02": place}},
        {"user_upstreams": {"u_sample01": place}, "spm_upstreams": {"u_sample01": place}},
    ):
        assert outcome(**changes) == watcher_main.EXIT_CONFIG, changes

    (machine.etc / "key").chmod(0o644)
    assert outcome() == watcher_main.EXIT_CONFIG
    (machine.etc / "key").chmod(0o600)
    assert outcome() == watcher_main.EXIT_FAULT
    make_certificate(machine.etc, b"CANARY")  # a locked key doesn't ask
    assert outcome() == watcher_main.EXIT_CONFIG
    assert capfd.readouterr() == ("", "")


def test_event_log_files(tmp_path):
    path = tmp_path / "home.jsonl"
    with pytest.raises(watcher_main.ConfigError):
        watcher_main.EventFile(path)  # never made by the program
    path.touch()
    log = watcher_main.EventFile(path)
    log("one\n")
    path.rename(tmp_path / "home.jsonl.1")  # rotated
    with pytest.raises(whitelist_module.UnsafeFileError):
        log("lost\n")
    path.touch()
    log("two\n")
    assert path.read_text() == "two\n"
    path.unlink()
    path.symlink_to(tmp_path / "home.jsonl.1")
    with pytest.raises(whitelist_module.UnsafeFileError):
        log("three\n")
    assert (tmp_path / "home.jsonl.1").read_text() == "one\n"


def start_service(name, path):
    """As the unit does, but for the interpreter."""
    environment = {
        "PATH": os.environ["PATH"],
        "PYTHONPATH": str(GATEHOUSE / "src"),
        "PYTHONDONTWRITEBYTECODE": "1",
        "CREDENTIALS_DIRECTORY": os.environ.get("CREDENTIALS_DIRECTORY", ""),
    }
    command = [sys.executable, "-sP", "-m", f"gatehouse.{name}_main", "--config", str(path)]
    return subprocess.Popen(
        command, env=environment, cwd="/", stdout=subprocess.PIPE, stderr=subprocess.PIPE
    )


def wait_for(condition, process, timeout=15):
    deadline = time.monotonic() + timeout
    while not condition():
        assert process.poll() is None and time.monotonic() < deadline
        time.sleep(0.02)


def assert_stops(process, number):
    process.send_signal(number)
    out, err = process.communicate(timeout=10)
    assert (process.returncode, out, err) == (0, b"", b"")


@pytest.mark.parametrize("number", sorted(watcher_main.STOP_SIGNALS))
def test_the_watcher_process(machine, number):
    output = machine.var / "output.jsonl"
    process = start_service("watcher", config_file(machine, "watcher"))
    try:
        wait_for(lambda: output.exists() and b"watcher_alive" in output.read_bytes(), process)
        machine.whitelist.write_text("{}")
        wait_for(lambda: b"file_changed" in output.read_bytes(), process)
        assert_stops(process, number)
    finally:
        process.kill()
        process.communicate()


@pytest.mark.parametrize("number", sorted(watcher_main.STOP_SIGNALS))
def test_the_front_process(machine, number):
    """Alone, without `home`: it is up on all four ports, and lets nobody in."""
    process = start_service("front", config_file(machine, "front"))
    client = ssl.create_default_context(cafile=machine.etc / "cert")

    def ask(port):
        with socket.create_connection((ADDR_A, machine.ports[port]), timeout=10) as plain:
            with client.wrap_socket(plain, server_hostname=HOST) as sock:
                host = f"{HOST}:{machine.ports[port]}"
                sock.sendall(raw_request("GET", "/", [("Host", host)]))
                return b"".join(iter(lambda: sock.recv(65536), b""))

    def up():
        try:
            return ask("api").startswith(b"HTTP/1.1 503 ")
        except ConnectionRefusedError:
            return False

    try:
        wait_for(up, process)
        for port in PORTS:
            assert ask(port).startswith(b"HTTP/1.1 503 ")
        with socket.create_connection((ADDR_A, machine.ports["home"])):  # one left open
            assert_stops(process, number)
    finally:
        process.kill()
        process.communicate()


def test_a_connection_that_comes_with_the_signal_holds_nothing_up(tmp_path):
    """For a few steps of the loop `FrontServer.stop` doesn't know of it, and its handshake could
    take 15 seconds. Each of those steps is tried."""

    async def stopped_after(steps):
        folder = tmp_path / str(steps)
        folder.mkdir()
        machine = Machine(folder)
        settings, stop = front_main.load_settings(machine.front_config()), asyncio.Event()
        front = asyncio.create_task(front_main.run(settings, stop))
        await asyncio.sleep(0.3)
        with socket.create_connection((ADDR_A, machine.ports["home"])):
            for _ in range(steps):
                await asyncio.sleep(0)
            stop.set()
            async with asyncio.timeout(8):
                await front

    async def scenario():
        await asyncio.gather(*map(stopped_after, range(8)))

    asyncio.run(scenario())


@pytest.mark.parametrize("number", sorted(watcher_main.STOP_SIGNALS))
def test_home_stops_at_a_signal(machine, monkeypatch, capfd, number):
    """In this process, so that it also runs where there are no Unix sockets."""
    real_start, real_stop, calls = HomeServer.start, HomeServer.stop, []

    async def start(server):
        await real_start(server)
        calls.append("start")
        os.kill(os.getpid(), number)

    async def stop(server):
        await real_stop(server)
        calls.append("stop")

    monkeypatch.setattr(HomeServer, "start", start)
    monkeypatch.setattr(HomeServer, "stop", stop)
    assert home_main.main(["--config", str(config_file(machine, "home"))]) == 0
    assert calls == ["start", "stop"]
    assert capfd.readouterr() == ("", "")


@needs_unix
def test_the_home_process(machine):
    process = start_service("home", config_file(machine, "home"))
    path = machine.folder / "run" / "home.sock"
    try:
        wait_for(path.is_socket, process)
        assert_stops(process, signal.SIGTERM)
        assert not path.exists()
    finally:
        process.kill()
        process.communicate()


def test_a_port_in_use_is_a_fault_without_a_word(machine):
    with socket.create_server((ADDR_A, machine.ports["api"])):
        process = start_service("front", config_file(machine, "front"))
        out, err = process.communicate(timeout=15)
    assert (process.returncode, out, err) == (watcher_main.EXIT_FAULT, b"", b"")
