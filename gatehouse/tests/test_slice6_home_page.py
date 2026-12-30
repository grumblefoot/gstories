"""Slice 6, offline over loopback: GH-C6, GH-C7 and GH-C13, and `home`'s side of the channel.

Most tests hand `home` one end of a socket pair, in the way asyncio's listener hands over what it
accepted. SO_PEERCRED is real there too. Tests of the listening socket itself, and the second run of
the tests with a real `front`, need AF_UNIX sockets and are skipped where those can't be made.

No JavaScript runs here. The tests of `home.js` read its text.
"""

from __future__ import annotations

import ast
import asyncio
import base64
import contextlib
import copy
import json
import logging
import os
import re
import socket
import stat
import struct
from html.parser import HTMLParser
from pathlib import Path

import pytest
import test_slice5_spm_keys as slice5
from test_slice4_passkeys import ADDR_A, CONFIRM, HOME, HOSTS, ONE, TWO, raw_request, source_of

from gatehouse import home_server, passkeys
from gatehouse import whitelist as whitelist_module
from gatehouse.auth_provider import (
    AttemptInvalidError,
    AuthStartResult,
    RateLimitedError,
    VerifiedIdentity,
)
from gatehouse.events import EventLogger
from gatehouse.framing import RequestHead
from gatehouse.google_ids import GoogleIdStore
from gatehouse.home_auth import HomeAuthHandler, HomeResponse
from gatehouse.home_channel import PROVIDER_PREFIX, HomeChannelClient, validate_home_reply
from gatehouse.home_page import STATIC_FILES, render_home_page
from gatehouse.home_server import HomeServer
from gatehouse.whitelist import load_whitelist, parse_whitelist

GATEHOUSE = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((GATEHOUSE / "contract" / "examples.json").read_text("utf-8"))

THREE, STRANGER = "u_sample03", "u_nobody00"
SOURCE = "a" * 64
ATTEMPT = "A" * 42 + "Q"
GOOGLE_CLIENT_ID = "client-sample.apps.googleusercontent.com"
GOOGLE = (
    PROVIDER_PREFIX
    + "o/oauth2/v2/auth"
    + "?response_type=code"
    + f"&client_id={GOOGLE_CLIENT_ID}"
    + "&redirect_uri=https%3A%2F%2Fgatehouse.example.com%3A8443%2Fauth%2Fcallback"
    + "&scope=openid+email+profile"
    + "&state=CANARYstateBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB"
    + "&nonce=CCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCCA"
    + "&code_challenge=DDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDDA"
    + "&code_challenge_method=S256"
    + "&prompt=select_account"
)
CALLBACK = "state=CANARYstate&code=CANARYcode"
XSS = '<img src=x onerror="CANARY()">'

STORIES = {
    "id": "stories", "name": "Stories", "kind": "proxied",
    "url": "https://gatehouse.example.com:8446/",
}  # fmt: skip
SPM = {
    "id": "spm", "name": "SPM", "kind": "keyed_api",
    "url": "https://gatehouse.example.com:8445/v1",
}  # fmt: skip
AGENT = {"id": "agent", "name": "Agent", "kind": "link", "url": "https://agent.example.com/"}


def person(user_id, name, *services):
    return {
        "id": user_id,
        "email": f"canary.{user_id[2:]}@gmail.com",
        "name": name,
        "services": list(services),
        "two_step_confirmed": "2026-01-01",
    }


# One privileged person, one basic user, and one with SillyTavern only.
WHITELIST = {
    "version": 1,
    "services": [STORIES, SPM, AGENT],
    "users": [
        person(ONE, "CANARY One", "agent", "spm", "stories"),
        person(TWO, XSS, "spm"),
        person(THREE, "CANARY Zoë", "stories"),
    ],
}


def unix_sockets_work():
    try:
        socket.socket(socket.AF_UNIX).close()
    except OSError:
        return False
    return True


needs_unix = pytest.mark.skipif(not unix_sockets_work(), reason="AF_UNIX sockets are not allowed")


@pytest.fixture(autouse=True)
def files_count_as_the_owners(monkeypatch):
    for module in (whitelist_module, passkeys):
        monkeypatch.setattr(module, "ensure_not_writable", lambda _path, _st: None)


# --- The harness ---------------------------------------------------------------------------------


class Provider:
    """Stands in for Google."""

    def __init__(self):
        self.limited = False

    def start_signin(self, _source):
        if self.limited:
            raise RateLimitedError
        return AuthStartResult(GOOGLE, ATTEMPT)

    async def complete_callback(self, _source, attempt_cookie, query):
        if (attempt_cookie, query) != (ATTEMPT, CALLBACK):
            raise AttemptInvalidError
        return VerifiedIdentity("CANARYsub1", "canary.sample01@gmail.com", "CANARY name")


class Home:
    """`home` as it runs, with its files in a test's folder."""

    def __init__(self, folder, *, front_uid=None, **options):
        self.path = folder / "home.sock"
        self.whitelist_path = folder / "home_whitelist.json"
        self.ids_path = folder / "google_ids.jsonl"
        self.set_whitelist(WHITELIST)
        self.ids_path.touch()
        self.lines = []
        self.provider = Provider()
        events = EventLogger(self.lines.append, wall_clock=lambda: 1_767_225_600.0)
        self.server = HomeServer(
            self.path,
            os.getuid() if front_uid is None else front_uid,
            CONFIRM,
            lambda: load_whitelist(self.whitelist_path),
            HomeAuthHandler(
                provider=self.provider,
                whitelist_path=self.whitelist_path,
                google_ids=GoogleIdStore(self.ids_path),
                events=events,
            ),
            events,
            **options,
        )

    def set_whitelist(self, document):
        self.whitelist_path.write_text(json.dumps(document), "utf-8")

    @property
    def events(self):
        return [json.loads(line)["event"] for line in self.lines]

    async def connect(self):
        """A connection to `home`, without a listening socket."""
        ours, theirs = socket.socketpair()
        for end in (ours, theirs):
            end.setblocking(False)
        loop = asyncio.get_running_loop()
        await loop.connect_accepted_socket(
            lambda: asyncio.StreamReaderProtocol(asyncio.StreamReader(), self.server.accept),
            theirs,
        )
        return ours

    async def talk(self, raw):
        sock = await self.connect()
        with sock:
            return await talk_on(sock, raw)

    def ask(self, target, *, user=None, **more):
        """One request over a connection of its own: status, headers, body."""
        return split(asyncio.run(self.talk(request(target, user=user, **more))))


async def talk_on(sock, raw):
    loop = asyncio.get_running_loop()
    data = b""
    async with asyncio.timeout(5):
        await loop.sock_sendall(sock, raw)
        # A server that closes with bytes unread resets the connection, after its answer.
        with contextlib.suppress(ConnectionResetError):
            while chunk := await loop.sock_recv(sock, 65536):
                data += chunk
    return data


def context(user=None, source=SOURCE, **more):
    raw = json.dumps({"source": source, "user": user, **more}).encode()
    return "Gatehouse-Context", base64.urlsafe_b64encode(raw).decode().rstrip("=")


def request(target, *extra, user=None, method="GET", contexts=None, body=b""):
    contexts = [context(user)] if contexts is None else contexts
    headers = [("Host", HOSTS["home"]), ("Connection", "close"), *contexts, *extra]
    return raw_request(method, target, headers, body)


def split(data):
    head, _, body = data.partition(b"\r\n\r\n")
    line, *rest = head.decode("latin-1").split("\r\n")
    return int(line.split(" ")[1]), [tuple(item.split(": ", 1)) for item in rest], body


EMPTY_400 = (400, [("Content-Length", "0"), ("Connection", "close")], b"")
EMPTY_404 = (404, [("Content-Length", "0"), ("Connection", "close")], b"")


@pytest.fixture
def home(tmp_path):
    return Home(tmp_path)


# --- The page (GH-C6) ----------------------------------------------------------------------------

PAGE = render_home_page(CONFIRM).decode("utf-8")
CSS, JS, ICON = (
    STATIC_FILES[name][1].decode("utf-8") for name in ("home.css", "home.js", "icon.svg")
)
NOTICE = (
    "Gatehouse is an alpha. Chats are logged, may be read for development, and may be wiped at any "
    "time."
)
VOID = {"meta", "link", "path", "circle", "rect", "stop"}


class Page(HTMLParser):
    """Every element with its attributes, its text and what it is in. Fails on bad nesting."""

    def __init__(self, text):
        super().__init__()
        self.elements, self.open = [], []
        self.feed(text)
        self.close()
        assert self.open == []

    def handle_starttag(self, tag, attrs):
        assert len(dict(attrs)) == len(attrs)
        element = {"tag": tag, "attrs": dict(attrs), "text": "", "in": list(self.open)}
        self.elements.append(element)
        if tag not in VOID:
            self.open.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)

    def handle_endtag(self, tag):
        assert self.open.pop()["tag"] == tag

    def handle_data(self, data):
        for element in self.open:
            element["text"] += data

    def all(self, tag):
        return [element for element in self.elements if element["tag"] == tag]

    def id(self, name):
        [element] = [item for item in self.elements if item["attrs"].get("id") == name]
        return element


DOM = Page(PAGE)


def test_page_landmarks_and_head():
    assert PAGE.startswith("<!doctype html>")
    assert DOM.all("html")[0]["attrs"] == {"lang": "en"}
    for tag in ("header", "main", "h1", "title"):
        assert len(DOM.all(tag)) == 1, tag
    metas = [element["attrs"] for element in DOM.all("meta")]
    assert metas == [
        {"charset": "utf-8"},
        {"name": "viewport", "content": "width=device-width,initial-scale=1"},
        {"name": "gatehouse_confirm", "content": CONFIRM},
    ]
    assert [element["attrs"] for element in DOM.all("link")] == [
        {"rel": "icon", "href": "/static/icon.svg"},
        {"rel": "stylesheet", "href": "/static/home.css"},
    ]
    assert [element["attrs"] for element in DOM.all("script")] == [
        {"defer": None, "src": "/static/home.js"}
    ]


def test_page_is_clean_under_the_policy():
    assert DOM.all("style") == [] and DOM.all("script")[0]["text"] == ""
    names = {name for element in DOM.elements for name in element["attrs"]}
    assert not {name for name in names if name == "style" or name.startswith("on")}
    # Nothing that loads or leads elsewhere. The confirm origin is only told to home.js.
    for name in ("href", "src"):
        for element in DOM.elements:
            assert element["attrs"].get(name, "/").startswith("/")
    assert not names & {"srcset", "action", "formaction", "data", "poster", "xlink:href"}
    assert re.findall(r"https?://[^\"<]*", PAGE) == [CONFIRM]
    for text in (CSS, JS):
        assert "//" not in re.sub(r"(?m)(^|\s)//\s.*$", "", text)
    assert "url(" not in CSS and "@import" not in CSS
    assert ICON.count("http") == 1 and 'xmlns="http://www.w3.org/2000/svg"' in ICON


def test_page_for_screen_readers():
    ids = [element["attrs"]["id"] for element in DOM.elements if "id" in element["attrs"]]
    assert len(ids) == len(set(ids))
    for element in DOM.elements:
        attrs = element["attrs"]
        if "aria-labelledby" in attrs:
            assert DOM.id(attrs["aria-labelledby"])["text"].strip()
        if element["tag"] == "section":
            assert attrs.get("aria-labelledby") or attrs.get("aria-label")
        if element["tag"] == "button":
            assert attrs["type"] == "button" and element["text"].strip()
        if element["tag"] == "a":
            assert element["text"].strip()
        if element["tag"] == "svg":
            assert attrs["aria-hidden"] == "true"
    assert DOM.id("lead")["attrs"]["aria-live"] == "polite"
    assert DOM.id("status")["attrs"]["role"] == "status"


def test_style_sheet_fits_every_device():
    assert CSS.count("{") == CSS.count("}")
    for wanted in (
        ":focus-visible",
        "@media (max-width: 760px)",
        "@media (max-width: 480px)",
        "@media (prefers-reduced-motion: reduce)",
        "color-scheme: light dark",
    ):
        assert wanted in CSS
    assert "outline: none" not in CSS and "outline: 0" not in CSS


def contrast(one, other):
    def luminance(colour):
        digits = colour[1:] if len(colour) == 7 else "".join(2 * digit for digit in colour[1:])
        parts = [int(digits[at : at + 2], 16) / 255 for at in (0, 2, 4)]
        parts = [p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts]
        return sum(p * weight for p, weight in zip(parts, (0.2126, 0.7152, 0.0722), strict=True))

    light, dark = sorted((luminance(one), luminance(other)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


@pytest.mark.parametrize("scheme", [0, 1], ids=["light", "dark"])
def test_colours_have_enough_contrast(scheme):
    pairs = re.findall(r"--([a-z-]+): light-dark\((#\w+), (#\w+)\);", CSS)
    colour = {name: values[scheme] for name, *values in pairs}
    for name in ("ink", "soft", "act", "bad"):
        assert contrast(colour[name], colour["bg"]) >= 4.5, name
    assert contrast(colour["act-ink"], colour["act"]) >= 4.5
    assert contrast(colour["line"], colour["bg"]) >= 3
    band = CSS.partition(".band, .signed-in #gate {")[2].partition("}")[0]
    colour = dict(re.findall(r"([a-z-]+): (#\w+);", band))
    assert contrast(colour["--ink"], colour["background"]) >= 4.5
    assert contrast(colour["--act"], colour["background"]) >= 4.5
    assert contrast(colour["--act-ink"], colour["--act"]) >= 4.5
    assert contrast(colour["--line"], colour["background"]) >= 3


def test_confirm_origin_is_checked():
    for origin in ("http://x.example.com", "https://x.example.com/", 'https://x"><script>'):
        with pytest.raises(ValueError, match="origin"):
            render_home_page(origin)


# --- home.js, as text ----------------------------------------------------------------------------


def test_script_never_makes_markup_from_text():
    for never in (
        "innerHTML", "outerHTML", "document.write", "insertAdjacentHTML", "eval(", "Function(",
        "DOMParser", "createContextualFragment", "setAttribute", "srcdoc", ".style",
    ):  # fmt: skip
        assert never not in JS, never


def test_script_only_names_elements_of_the_page():
    ids = set(re.findall(r'(?:byId|show)\("([a-z-]+)"\)', JS))
    assert len(ids) > 10
    for name in ids:
        assert DOM.id(name)
    assert "byId(`door-${service.kind}`)" in JS
    for kind in ("proxied", "link"):
        template = DOM.id(f"door-{kind}")
        assert template["tag"] == "template"
        [link] = [item for item in DOM.all("a") if template in item["in"]]
        assert link["attrs"].get("rel") == (None if kind == "proxied" else "noopener noreferrer")
        assert "href" not in link["attrs"]
        assert [item for item in DOM.elements if template in item["in"]
                and item["attrs"].get("class") == "name"]  # fmt: skip


def test_script_talks_to_these_routes_only():
    assert set(re.findall(r'"(/[^"]*)"', JS)) == {
        "/", "/api/me", "/api/key", "/api/session", "/api/session/end", "/api/session/end-all",
    }  # fmt: skip
    assert "mode:" not in JS  # the default, `cors`, sends `Origin` (CONTRACT.md 3.1)
    assert JS.count('method: "POST"') == 1
    assert '"Content-Type": "application/json", "Gatehouse-CSRF": session.csrf' in JS
    assert 'body: "{}"' in JS
    assert 'credentials: "same-origin"' in JS


def test_script_asks_for_the_key_only_with_a_key_service():
    assert JS.count('"/api/key"') == 1
    show_key = JS.partition("const showKey = ")[2].partition("\n};")[0]
    assert '"/api/key"' in show_key
    assert re.findall(r".*showKey\(.*", JS) == ["  if (keyed) showKey(keyed);"]
    assert 'me.services.find(({ kind }) => kind === "keyed_api")' in JS


def test_key_actions_are_links_to_the_confirm_site():
    assert "link.href = `${confirmOrigin}/key?action=${action}`;" in JS
    actions = JS.partition("const KEY_ACTIONS = {")[2].partition("};")[0]
    found = {
        state: re.findall(r'\["(\w+)", ', row)
        for state, row in re.findall(r"(\w+): (\[.*\]),\n", actions)
    }
    assert found == {
        "none": ["issue"],
        "active": ["renew", "replace", "revoke"],
        "expired": ["issue", "revoke"],
    }


# --- The page and `/api/me` for each person (GH-C7) ----------------------------------------------


def test_page_is_the_same_for_everybody_and_has_the_notice(home):
    replies = [home.ask("/", user=user) for user in (None, ONE, TWO, THREE, STRANGER)]
    assert replies == [replies[0]] * 5
    assert replies[0][2] == PAGE.encode()
    notice = DOM.id("notice")
    assert " ".join(notice["text"].split()) == NOTICE
    # Always visible: neither it nor anything around it is ever hidden, by the page or the script.
    for element in (notice, *notice["in"]):
        assert "hidden" not in element["attrs"]
    assert "notice" not in JS
    assert [item["tag"] for item in notice["in"]] == ["html", "body", "main"]


def test_what_is_hidden_until_the_script_knows_more():
    for name in ("account", "sign-in", "retry", "doors", "key"):
        assert "hidden" in DOM.id(name)["attrs"]
    [link] = [element for element in DOM.all("a") if DOM.id("sign-in") in element["in"]]
    assert (link["attrs"]["href"], link["text"]) == ("/auth/start", "Sign in with Google")


@pytest.mark.parametrize(
    ("user", "name", "services"),
    [
        (ONE, "CANARY One", [AGENT, SPM, STORIES]),
        (TWO, XSS, [SPM]),
        (THREE, "CANARY Zoë", [STORIES]),
    ],
    ids=["privileged", "basic", "stories_only"],
)
def test_api_me(home, user, name, services):
    status, headers, body = home.ask("/api/me", user=user)
    assert status == 200
    assert headers == [
        ("Content-Type", "application/json"),
        ("Content-Length", str(len(body))),
        ("Connection", "close"),
    ]
    # The order of the entry, and nothing else: no email, no id, and nothing added to a URL.
    assert json.loads(body) == {"name": name, "services": services}
    assert [list(item) for item in json.loads(body)["services"]] == [
        ["id", "name", "kind", "url"]
    ] * len(services)
    for secret in (user, "gmail", SOURCE):
        assert secret not in body.decode()


def test_api_me_is_the_contracts_sample(home):
    home.set_whitelist(EXAMPLES["whitelist_valid"])
    [sample] = [item["reply"] for item in EXAMPLES["home_replies"] if item["name"] == "api_me_ok"]
    status, headers, body = home.ask("/api/me", user=ONE)
    assert (status, body.decode()) == (200, sample["body"])
    assert [list(item) for item in headers[:-1]] == sample["headers"]


def test_api_me_without_an_entry(home):
    assert home.ask("/api/me", user=STRANGER) == EMPTY_404
    assert home.ask("/api/me", user=None) == EMPTY_400
    # Read afresh each time.
    document = copy.deepcopy(WHITELIST)
    del document["users"][0]
    home.set_whitelist(document)
    assert home.ask("/api/me", user=ONE) == EMPTY_404
    home.set_whitelist({"version": 2})
    assert home.ask("/api/me", user=TWO) == EMPTY_404
    home.whitelist_path.unlink()
    assert home.ask("/api/me", user=TWO) == EMPTY_404
    assert home.lines == []


# --- Requests and replies on the channel ---------------------------------------------------------


def test_static_files(home):
    types = {
        "home.css": "text/css; charset=utf-8",
        "home.js": "text/javascript; charset=utf-8",
        "icon.svg": "image/svg+xml",
    }
    assert STATIC_FILES.keys() == types.keys()
    for name, content_type in types.items():
        status, headers, body = home.ask(f"/static/{name}")
        assert (status, body) == (200, STATIC_FILES[name][1])
        assert headers == [
            ("Content-Type", content_type),
            ("Content-Length", str(len(body))),
            ("Connection", "close"),
        ]
        assert validate_home_reply("home_static", status, headers, body, static_name=name)
    for unknown in ("other.css", "home.png", "a" * 60 + ".css"):
        status, headers, body = reply = home.ask(f"/static/{unknown}")
        assert reply == EMPTY_404
        assert validate_home_reply("home_static", status, headers, body, static_name=unknown)


def test_page_and_api_me_pass_the_check_of_front(home):
    for route, target, user in (
        ("home_page", "/", None),
        ("api_me", "/api/me", ONE),
        ("api_me", "/api/me", STRANGER),
        ("internal_health", "/internal/health", None),
        ("auth_start", "/auth/start", None),
    ):
        assert validate_home_reply(
            route,
            *home.ask(target, user=user),
            google_client_id=GOOGLE_CLIENT_ID,
            redirect_uri=f"https://{HOSTS['home']}/auth/callback",
        )


@pytest.mark.parametrize(
    "target",
    [
        "/?", "/?a=b", "//", "/index.html", "/favicon.ico", "/api/me?", "/api/me/", "/API/me",
        "/api/key", "/api/session", "/static/", "/static/Home.css", "/static/home.css?",
        "/static/../home.css", "/static/home%2ecss", "/static/home.txt", "/static/a/home.css",
        "/static/" + "a" * 61 + ".css", "/auth/start?", "/auth/start?x", "/auth/callback",
        "/auth/callback?", "/auth/callback?" + "x" * 4097, "/auth/callback?\xe9", "/auth/other",
        "/internal/health?", "/internal/health/", "/internal", "http://x/", "*",
    ],
)  # fmt: skip
def test_wrong_target(home, target):
    assert home.ask(target, user=ONE) == EMPTY_400
    assert home.lines == []


@pytest.mark.parametrize("method", ["POST", "HEAD", "PUT", "OPTIONS", "get"])
def test_wrong_method(home, method):
    for target in ("/", "/api/me", "/static/home.css", "/internal/health", "/auth/start"):
        assert home.ask(target, user=ONE, method=method) == EMPTY_400


BAD_CONTEXTS = {
    "none": [],
    "two": [context(), context()],
    "empty": [("Gatehouse-Context", "")],
    "padded": [("Gatehouse-Context", context()[1] + "=")],
    "not_base64": [("Gatehouse-Context", "a.b")],
    "not_json": [("Gatehouse-Context", "AAAA")],
    "extra_field": [context(other=1)],
    "short_source": [context(source="a" * 63)],
    "source_newline": [context(source=SOURCE + "\n")],
    "no_source": [context(source=None)],
    "bad_user": [context("u_SAMPLE01")],
    "user_newline": [context(ONE + "\n")],
    "user_number": [context(1)],
    "repeated_key": [
        (
            "Gatehouse-Context",
            base64.urlsafe_b64encode(
                b'{"source":"%s","user":null,"user":"%s"}' % (SOURCE.encode(), ONE.encode())
            )
            .decode()
            .rstrip("="),
        )
    ],
}


@pytest.mark.parametrize("contexts", BAD_CONTEXTS.values(), ids=BAD_CONTEXTS.keys())
def test_bad_context(home, contexts):
    for target in (
        "/", "/static/home.css", "/static/other.css", "/api/me", "/auth/start",
        f"/auth/callback?{CALLBACK}",
    ):  # fmt: skip
        assert home.ask(target, contexts=contexts) == EMPTY_400
    assert home.ask("/internal/health", contexts=contexts)[0] == 200


LINE = b"GET / HTTP/1.1\r\n"
HOST = b"Host: h\r\n"
CONTEXT = ": ".join(context()).encode() + b"\r\n"


@pytest.mark.parametrize(
    "raw",
    [
        request("/", body=b"x"),
        request("/", ("Content-Length", "1"), body=b"x"),
        request("/", ("Content-Length", "1"), method="POST", body=b"x"),
        request("/", ("Transfer-Encoding", "chunked"), body=b"0\r\n\r\n"),
        request("/", ("Expect", "100-continue")),
        LINE + CONTEXT + b"\r\n",
        LINE + HOST + HOST + CONTEXT + b"\r\n",
        LINE + HOST + CONTEXT + b" folded: x\r\n\r\n",
        LINE.replace(b"1.1", b"2.0") + HOST + CONTEXT + b"\r\n",
        b"GET /\r\n\r\n",
        b"GET / HTTP/1.1\nHost: h\n\n",
        b"\x16\x03\x01\x02\x00\r\n\r\n",
        LINE + HOST + CONTEXT + b"X: " + b"x" * 65536 + b"\r\n\r\n",
        LINE + HOST + b"X: " + b"x" * 70000,
    ],
    ids=lambda raw: f"{len(raw)}_bytes",
)
def test_bad_framing(home, raw):
    assert split(asyncio.run(home.talk(raw))) == EMPTY_400


def test_one_request_per_connection(home):
    # The second one makes the first unclear, so neither is answered.
    assert split(asyncio.run(home.talk(2 * request("/")))) == EMPTY_400


def test_a_stalled_or_silent_client(tmp_path):
    home = Home(tmp_path, head_timeout_s=0.02)

    async def scenario():
        assert await home.talk(b"GET / HT") == b""
        (await home.connect()).close()
        await home.server.stop()

    asyncio.run(scenario())
    assert home.lines == []


def test_a_fault_in_home_says_nothing(home, caplog, capsys):
    def broken(*_args):
        raise RuntimeError("CANARY")

    home.server._load_whitelist = broken
    home.server._auth.handle_request = broken
    assert home.ask("/api/me", user=ONE) == (503, *EMPTY_400[1:])
    assert home.ask("/auth/start") == (503, *EMPTY_400[1:])
    assert home.ask(f"/auth/callback?{CALLBACK}") == (403, *EMPTY_400[1:])
    assert home.lines == [] and caplog.text == ""
    assert "CANARY" not in "".join(capsys.readouterr())


def test_sign_in_routes_go_to_the_handler(home):
    status, headers, body = home.ask("/auth/start")
    assert (status, body, dict(headers)["Location"]) == (303, b"", GOOGLE)
    cookie = ("Cookie", f"__Host-gh_attempt={ATTEMPT}")

    def come_back(*headers):
        raw = request(f"/auth/callback?{CALLBACK}", *headers)
        return split(asyncio.run(home.talk(raw)))

    assert come_back()[0] == 403
    status, headers, body = come_back(cookie)
    assert (status, body, dict(headers)["Gatehouse-Verified"]) == (200, b"", ONE)
    home.provider.limited = True
    assert home.ask("/auth/start")[0] == 429
    assert home.events == [
        "signin_started", "signin_check_failed", "google_id_recorded", "signin_verified",
        "signin_limited",
    ]  # fmt: skip


def test_health(home):
    assert home.ask("/internal/health", contexts=[])[::2] == (200, b'{"ok":true}')
    home.ids_path.unlink()
    for _ in range(2):
        assert home.ask("/internal/health", contexts=[]) == (503, *EMPTY_400[1:])
    assert home.events == ["home_records_unavailable"]


def test_handler_without_a_socket(home):
    head = RequestHead("GET", "/", [context()])
    reply = asyncio.run(home.server.handle_request(head))
    assert isinstance(reply, HomeResponse) and (reply.status, reply.body) == (200, PAGE.encode())


# --- Who may connect -----------------------------------------------------------------------------


@pytest.mark.parametrize("log_works", [True, False])
def test_another_account_is_closed_unread(tmp_path, monkeypatch, caplog, log_works):
    home = Home(tmp_path, front_uid=os.getuid() + 1)

    def never(*_args, **_options):
        raise AssertionError("a refused connection was read")

    monkeypatch.setattr(home_server, "read_request", never)
    if not log_works:
        monkeypatch.setattr(home.server._events, "_write", never)

    async def scenario():
        loop = asyncio.get_running_loop()
        ours, theirs = socket.socketpair()
        ours.setblocking(False)
        theirs.setblocking(False)
        with ours:
            await loop.sock_sendall(ours, request("/"))  # already waiting when `home` accepts
            await loop.connect_accepted_socket(
                lambda: asyncio.StreamReaderProtocol(asyncio.StreamReader(), home.server.accept),
                theirs,
            )
            # Linux reports a reset only if the other end closed with bytes unread.
            with pytest.raises(ConnectionResetError):
                await asyncio.wait_for(loop.sock_recv(ours, 1), 5)

    asyncio.run(scenario())
    assert home.events == (["channel_client_refused"] if log_works else [])
    assert caplog.text == ""


def test_the_uid_and_not_the_pid_or_gid_counts(home):
    class Writer:
        def get_extra_info(self, _name):
            return self

        def getsockopt(self, level, option, size):
            assert (level, option, size) == (socket.SOL_SOCKET, socket.SO_PEERCRED, 12)
            return struct.pack("iII", 11, 4_000_000_000, 33)

    assert home_server._peer_uid(Writer()) == 4_000_000_000


def make_stale_socket(path):
    """What a `home` that crashed leaves behind. This needs no AF_UNIX."""
    os.mknod(path, stat.S_IFSOCK | 0o600)


def test_only_a_stale_socket_is_removed(tmp_path):
    path = tmp_path / "home.sock"
    home_server._remove_stale_socket(str(path))  # nothing there
    make_stale_socket(path)
    home_server._remove_stale_socket(str(path))
    assert not path.exists()

    target = tmp_path / "target.sock"
    make_stale_socket(target)
    path.symlink_to(target)
    with pytest.raises(RuntimeError, match="taken"):
        home_server._remove_stale_socket(str(path))
    assert path.is_symlink() and target.exists()
    path.unlink()
    for make in (path.touch, path.mkdir):
        make()
        with pytest.raises(RuntimeError, match="taken"):
            home_server._remove_stale_socket(str(path))
        assert path.exists()
        path.unlink() if path.is_file() else path.rmdir()


@needs_unix
def test_listening_socket(home):
    async def scenario():
        make_stale_socket(home.path)
        await home.server.start()
        mode = os.lstat(home.path).st_mode
        assert stat.S_ISSOCK(mode) and stat.S_IMODE(mode) == 0o660
        with pytest.raises(RuntimeError, match="started"):
            await home.server.start()
        with socket.socket(socket.AF_UNIX) as sock:
            sock.setblocking(False)
            await asyncio.get_running_loop().sock_connect(sock, str(home.path))
            assert split(await talk_on(sock, request("/")))[2] == PAGE.encode()
        await home.server.stop()
        assert not home.path.exists()
        await home.server.start()  # and again
        # Another `home` that took the path over keeps its socket.
        home.path.unlink()
        make_stale_socket(home.path)
        await home.server.stop()
        assert home.path.exists()

    asyncio.run(scenario())


@needs_unix
def test_listener_refuses_another_account(tmp_path):
    home = Home(tmp_path, front_uid=os.getuid() + 1)

    async def scenario():
        await home.server.start()
        with socket.socket(socket.AF_UNIX) as sock:
            sock.setblocking(False)
            await asyncio.get_running_loop().sock_connect(sock, str(home.path))
            with contextlib.suppress(BrokenPipeError):
                assert await talk_on(sock, request("/")) == b""
        await home.server.stop()

    asyncio.run(scenario())
    assert home.events == ["channel_client_refused"]


# --- A real `front` and a real `home` ------------------------------------------------------------


class PairClient(HomeChannelClient):
    """The real client, SO_PEERCRED check included, over a socket pair."""

    home: Home

    async def _connect(self):
        return await self.home.connect()


class Whole(slice5.Stack):
    """The `front` of slice 5, with sessions, keys and the confirm site, before the real `home`."""

    def __init__(self, folder, *, listener=False, front_uid=None):
        super().__init__(folder)
        self.listener = listener
        self.real = Home(folder, front_uid=front_uid)
        self.whitelist = parse_whitelist(json.dumps(WHITELIST).encode())

    async def __aenter__(self):
        await super().__aenter__()
        kind = HomeChannelClient if self.listener else PairClient
        client = kind(
            self.real.path,
            os.getuid(),
            HOSTS["home"],
            PROVIDER_PREFIX,
            self.logger,
            google_client_id=GOOGLE_CLIENT_ID,
        )
        client.home = self.real
        if self.listener:
            await self.real.server.start()
        # From here on `front` knows only the real one. Its health is asked anew.
        self.front._home = client
        self.health._check, self.health._last_good = client.is_healthy, None
        await self.health.poll()
        self.lines.clear()
        return self

    async def __aexit__(self, *exc):
        await super().__aexit__(*exc)
        await self.real.server.stop()

    async def visit(self, target, *extra, login=None, method="GET", body=b"", mode="cors"):
        headers = [("Host", HOSTS["home"]), ("Sec-Fetch-Mode", mode), *extra]
        if login is not None:
            headers.append(("Cookie", f"__Host-gh_session={login.cookie}"))
        if body:
            headers.append(("Content-Length", str(len(body))))
        return await self.send("home", raw_request(method, target, headers, body), ADDR_A)

    def refusals(self):
        return [(event["route"], event["outcome"]) for event in self.named("request_refused")]


@pytest.fixture(params=[False, pytest.param(True, marks=needs_unix)], ids=["pair", "listener"])
def run(request, tmp_path):
    def run(scenario, **options):
        async def main():
            async with Whole(tmp_path, listener=request.param, **options) as stack:
                await scenario(stack)

        asyncio.run(main())

    return run


NAVIGATE = ("Sec-Fetch-Site", "same-origin")


def assert_protected(reply):
    for name, value in slice5.PROTECTIVE_ELSEWHERE:
        assert reply.all(name) == [value], name
    assert reply.all("Content-Length") == [str(len(reply.body))]


def test_signed_out_visit(run):
    async def scenario(stack):
        page = await stack.visit("/", mode="navigate")
        assert (page.status, page.body) == (200, PAGE.encode())
        assert_protected(page)
        for name, (content_type, body) in STATIC_FILES.items():
            reply = await stack.visit(f"/static/{name}")
            assert (reply.status, reply.body) == (200, body)
            assert reply.all("Content-Type") == [content_type]
            assert_protected(reply)
        me = await stack.visit("/api/me")
        assert (me.status, me.body) == (404, b'{"error":"refused"}')
        assert stack.lines == [] and stack.real.lines == []  # an ordinary visit leaves no trace

        assert (await stack.visit("/static/other.css")).status == 404
        assert stack.refusals() == [("home_static", "home_not_found")]
        assert (await stack.visit("/internal/health")).status == 404
        assert stack.refusals()[1:] == [("none", "wrong_route")]

    run(scenario)


def test_two_people_see_their_own_services(run):
    async def scenario(stack):
        for user, name, services in (
            (ONE, "CANARY One", [AGENT, SPM, STORIES]),
            (TWO, XSS, [SPM]),
            (THREE, "CANARY Zoë", [STORIES]),
        ):
            login = stack.login(user)
            reply = await stack.visit("/api/me", login=login)
            assert reply.status == 200 and reply.json == {"name": name, "services": services}
            assert_protected(reply)
            assert (await stack.visit("/", login=login)).body == PAGE.encode()
            # What home.js does next: only a person with a key service asks for the key.
            key = await stack.visit("/api/key", login=login)
            assert key.status == (200 if SPM in services else 404)
        assert stack.refusals() == [("api_key", "no_service")]  # which home.js so never causes

    run(scenario)


def test_key_links_lead_to_the_confirm_site(run):
    async def scenario(stack):
        login = stack.login(TWO)
        assert (await stack.visit("/api/key", login=login)).json["state"] == "none"
        page = await stack.view("/key?action=issue", login, mode="navigate")
        assert page.status == 200 and b"alpha" in page.body
        assert (await stack.visit("/api/key", login=login)).json["state"] == "none"

    run(scenario)


@pytest.mark.parametrize("path", ["/api/session/end", "/api/session/end-all"])
def test_ending_sessions_as_the_script_does(run, path):
    async def scenario(stack):
        login, other = stack.login(ONE), stack.login(ONE)
        csrf = (await stack.visit("/api/session", login=login)).json["csrf"]
        headers = [
            ("Origin", HOME),
            ("Content-Type", "application/json"),
            ("Gatehouse-CSRF", csrf),
        ]
        reply = await stack.visit(path, *headers, login=login, method="POST", body=b"{}")
        assert (reply.status, reply.json) == (200, {"ok": True})
        assert (await stack.visit("/api/me", login=login)).status == 404
        left = (await stack.visit("/api/me", login=other)).status
        assert left == (404 if path.endswith("all") else 200)

    run(scenario)


def test_sign_in_through_both(run):
    async def scenario(stack):
        reply = await stack.visit("/auth/start", NAVIGATE, mode="navigate")
        assert (reply.status, reply.all("Location")) == (303, [GOOGLE])
        cookie = reply.all("Set-Cookie")[0].partition(";")[0]
        assert_protected(reply)
        target = f"/auth/callback?{CALLBACK}"
        reply = await stack.visit(target, ("Cookie", cookie), mode="navigate")
        assert (reply.status, reply.all("Location")) == (303, [f"{CONFIRM}/signin"])
        assert [event["user"] for event in stack.named("ticket_made")] == [ONE]
        assert stack.real.events == ["signin_started", "google_id_recorded", "signin_verified"]
        reply = await stack.visit(target, mode="navigate")
        assert reply.status == 404 and stack.refusals() == [("auth_callback", "home_refused")]
        stack.real.provider.limited = True
        assert (await stack.visit("/auth/start", NAVIGATE, mode="navigate")).status == 429
        assert stack.named("home_reply_invalid") == []

    run(scenario)


def test_home_with_damaged_records(run):
    async def scenario(stack):
        login = stack.login(ONE)
        stack.real.whitelist_path.write_text("{")
        # `front` still has its own copy here, so this is the race before the next health check.
        assert (await stack.visit("/api/me", login=login)).status == 404
        assert stack.named("home_reply_invalid") == []
        assert await stack.front._home.is_healthy() is False
        assert stack.named("home_reply_invalid") == []
        assert stack.real.events == ["home_records_unavailable"]
        stack.clock.now += 10
        assert (await stack.visit("/")).status == 503

    run(scenario)


def test_front_under_another_account_gets_nothing(run):
    async def scenario(stack):
        assert (await stack.visit("/")).status == 503
        assert set(stack.real.events) == {"channel_client_refused"}

    run(scenario, front_uid=os.getuid() + 1)


# --- Nothing private in a log (GH-C13) -----------------------------------------------------------


def test_nothing_private_is_logged(run, caplog, capsys):
    caplog.set_level(logging.DEBUG)

    async def scenario(stack):
        cookie = ("Cookie", f"__Host-gh_attempt={ATTEMPT}")
        for user in (ONE, TWO, THREE):
            login = stack.login(user)
            for target in ("/", "/api/me", "/static/CANARY.css", "/CANARY?CANARY"):
                await stack.visit(target, ("X-CANARY", "CANARY"), login=login)
        await stack.visit("/auth/start", NAVIGATE, mode="navigate")
        await stack.visit(f"/auth/callback?{CALLBACK}", cookie, mode="navigate")
        await stack.visit("/auth/callback?code=CANARY", cookie, mode="navigate")
        await stack.real.talk(b"CANARY\r\n\r\n")
        stack.real.whitelist_path.write_text('{"CANARY": 1}')
        await stack.visit("/api/me", login=stack.login(ONE))
        await stack.front._home.is_healthy()

        assert len(stack.real.lines) >= 4 and stack.lines
        written = "".join([*stack.real.lines, *stack.lines, caplog.text, *capsys.readouterr()])
        for private in ("canary", "gmail", "onerror", ATTEMPT, "127.0.0.1", "example.com"):
            assert private.lower() not in written.lower(), private
        assert source_of(ADDR_A) in written  # the stand-in id is there

    run(scenario)
    assert "CANARY" not in caplog.text + "".join(capsys.readouterr())


@pytest.mark.parametrize("name", ["home_page.py", "home_server.py"])
def test_no_other_way_to_log(name):
    tree = ast.parse((GATEHOUSE / "src" / "gatehouse" / name).read_text("utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            assert not {alias.name for alias in node.names} & {"logging", "sys", "warnings"}
        if isinstance(node, ast.ImportFrom):
            assert node.module not in ("logging", "sys", "warnings")
        if isinstance(node, ast.Name):
            assert node.id != "print"
