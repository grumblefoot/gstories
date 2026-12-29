"""Slice 2, offline: GH-C3, GH-C4 and GH-C13, and the contract's sample messages for `front`."""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import logging
import re
from pathlib import Path

import pytest

from gatehouse import sessions as sessions_module
from gatehouse.front_events import FRONT_EVENTS, ROUTE_IDS, FrontEventLogger
from gatehouse.front_session_api import (
    SESSION_ROUTES,
    FrontSessionApi,
    PostRefusedError,
    check_site_post,
)
from gatehouse.refusals import REFUSALS, build_refusal, check_origin, protective_headers
from gatehouse.sessions import (
    AccessRefusedError,
    SessionStore,
    expire_session_cookie,
    expire_ticket_cookie,
    extract_single_cookie,
    format_session_cookie,
    format_ticket_cookie,
    new_token,
    verify_csrf,
)
from gatehouse.whitelist import WhitelistError, parse_whitelist

GATEHOUSE = Path(__file__).resolve().parents[1]
EXAMPLES = json.loads((GATEHOUSE / "contract" / "examples.json").read_text("utf-8"))
HOME_EVENTS = {
    "signin_started",
    "signin_limited",
    "signin_check_failed",
    "signin_verified",
    "google_id_recorded",
    "home_records_unavailable",
    "channel_client_refused",
}
FRONT_SAMPLES = [event for event in EXAMPLES["events"] if event["event"] not in HOME_EVENTS]
SESSION_SAMPLES = [
    sample for sample in EXAMPLES["front_routes"] if sample["route"] in SESSION_ROUTES.values()
]
REFUSAL_SAMPLES = [
    sample for sample in EXAMPLES["front_routes"] if sample["reply"]["status"] >= 400
]

HOME = "https://gatehouse.example.com:8443"
CONFIRM = "https://gatehouse.example.com:8444"
A, B = "a" * 64, "b" * 64  # two devices
ONE, TWO = "u_sample01", "u_sample02"
WALL_START = 1_767_225_600.0  # 2026-01-01T00:00:00Z
HOURS = 3600
PHRASE = "CANARY the owl sings at noon"

# CONTRACT.md 4.4, written out again on purpose.
PROTECTIVE = {
    "Content-Security-Policy": (
        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
        "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Strict-Transport-Security": "max-age=31536000",
    "Permissions-Policy": "publickey-credentials-get=(), publickey-credentials-create=()",
}


def whitelist_of(*user_ids):
    document = copy.deepcopy(EXAMPLES["whitelist_valid"])
    document["users"] = [user for user in document["users"] if user["id"] in user_ids]
    for user in document["users"]:
        user["email"] = f"canary.{user['id'].replace('_', '')}@example.com"
        user["name"] = PHRASE
    return parse_whitelist(json.dumps(document).encode())


BOTH = whitelist_of(ONE, TWO)


class Front:
    """The handler with a hand-moved clock, a changeable whitelist, and everything recorded."""

    def __init__(self):
        self.now = 1000.0
        self.lines, self.ended, self.replies = [], [], []
        self.whitelist = BOTH
        self.logger = FrontEventLogger(self.lines.append, wall_clock=lambda: WALL_START)
        self.store = SessionStore(self.logger, clock=lambda: self.now)
        self.api = FrontSessionApi(
            HOME, CONFIRM, self.store, self.load, self.logger, on_sessions_ended=self.ended.extend
        )

    def load(self):
        if self.whitelist is None:
            raise WhitelistError("whitelist is missing, unsafe or unreadable")
        return self.whitelist

    @property
    def events(self):
        return [json.loads(line) for line in self.lines]

    def named(self, name):
        return [event for event in self.events if event["event"] == name]

    def endings(self):
        return [(event["user"], event["outcome"]) for event in self.named("session_ended")]

    def sign_in(self, user=ONE, source=A, **kwargs):
        cookie, record, _ = self.store.create_session(user, source, **kwargs)
        return cookie, record

    def request(self, method, target, headers=(), body=b"", source=A):
        reply = self.api.handle(method, target, list(headers), body, source)
        self.replies.append(reply)
        return reply

    def get(self, cookie, source=A):
        headers = [("Cookie", f"__Host-gh_session={cookie}")]
        return self.request("GET", "/api/session", headers, source=source)

    def post(self, target, cookie, csrf, source=A, body=b"{}", **changes):
        return self.request("POST", target, post_headers(cookie, csrf, **changes), body, source)

    def assert_refused(self, reply, outcome, *, user=None, source=A, route="api_session"):
        assert_plain_refusal(reply)
        last = self.named("request_refused")[-1]
        assert (last["user"], last["source"], last["route"], last["outcome"]) == (
            user,
            source,
            route,
            outcome,
        )


@pytest.fixture
def front():
    return Front()


def post_headers(cookie, csrf, *, drop=None, **replace):
    """The right headers, but for `drop` or for headers replaced by a list of values."""
    headers = {
        "Cookie": [f"__Host-gh_session={cookie}"],
        "Origin": [HOME],
        "Gatehouse-CSRF": [csrf],
        "Content-Type": ["application/json"],
    }
    headers.update({name.replace("_", "-"): values for name, values in replace.items()})
    return [(name, value) for name, values in headers.items() if name != drop for value in values]


def assert_protected(reply):
    names = [name for name, _ in reply.headers]
    assert len({name.lower() for name in names}) == len(names)
    headers = dict(reply.headers)
    assert {name: headers.get(name) for name in PROTECTIVE} == PROTECTIVE
    assert headers["Content-Length"] == str(len(reply.body))
    # So no Access-Control-*, Server, Retry-After or anything else either.
    assert set(names) <= {*PROTECTIVE, "Content-Type", "Content-Length", "Set-Cookie"}


def assert_plain_refusal(reply):
    assert (reply.status, reply.body) == (404, b'{"error":"refused"}')
    assert_protected(reply)
    assert "Set-Cookie" not in dict(reply.headers)


def outcome_of(call, *args, **kwargs):
    with pytest.raises(AccessRefusedError) as caught:
        call(*args, **kwargs)
    return caught.value.outcome


# --- Events --------------------------------------------------------------------------------------


def test_samples_cover_every_front_event():
    assert len(FRONT_EVENTS) == 25
    assert {sample["event"] for sample in FRONT_SAMPLES} == set(FRONT_EVENTS)


def emit_sample(sample, **changes):
    lines = []
    fields = {key: value for key, value in sample.items() if key not in ("time", "event")}
    FrontEventLogger(lines.append, wall_clock=lambda: WALL_START).emit(
        sample["event"], **(fields | changes)
    )
    return lines


@pytest.mark.parametrize("sample", FRONT_SAMPLES, ids=lambda sample: sample["event"])
def test_front_event_samples(sample):
    assert emit_sample(sample) == [json.dumps(sample, separators=(",", ":")) + "\n"]


BAD_VALUES = {
    "user": [PHRASE, "", "u_SAMPLE01", "u_sample01\n", "u_sample012", 1, ["u_sample01"]],
    "source": [PHRASE, None, "A" * 64, "0" * 63, "0" * 64 + "\n", "100.64.0.1", 0],
    "key_id": [PHRASE, None, "k_sample1", "k_sample01\n", "u_sample01", 1],
    "count": [0, -1, True, None, 1.0, "1", PHRASE],
    "route": [PHRASE, None, "/api/session", "nowhere", 1, []],
    "outcome": [PHRASE, None, "home_down", "", 1, {}],
}


@pytest.mark.parametrize("sample", FRONT_SAMPLES, ids=lambda sample: sample["event"])
def test_front_events_refuse_anything_else(sample):
    fields = [name for name in sample if name not in ("time", "event")]
    for name in fields:
        for bad in BAD_VALUES[name]:
            with pytest.raises(ValueError) as caught:
                emit_sample(sample, **{name: bad})
            assert str(caught.value) == "invalid value in event"
        with pytest.raises(ValueError, match="^wrong fields for this event$"):
            emit_sample({key: value for key, value in sample.items() if key != name})
    with pytest.raises(ValueError, match="^wrong fields for this event$"):
        emit_sample(sample, email=PHRASE)
    if "user" in fields:
        if sample["event"] in ("request_refused", "signin_refused", "passkey_failed"):
            assert json.loads(emit_sample(sample, user=None)[0])["user"] is None
        else:
            with pytest.raises(ValueError, match="^invalid value in event$"):
                emit_sample(sample, user=None)


def test_event_specific_values(front):
    emit = front.logger.emit
    emit("home_reply_invalid", source=None, route="internal_health")
    emit("request_refused", user=None, source=A, route="none", outcome="wrong_route")
    for route in ROUTE_IDS:
        emit("request_refused", user=ONE, source=A, route=route, outcome="not_listed")
    assert ROUTE_IDS >= {sample["route"] for sample in EXAMPLES["front_routes"]} - {"none"}
    count = len(front.lines)
    for event, fields in [
        ("home_reply_invalid", {"source": A, "route": "internal_health"}),
        ("home_reply_invalid", {"source": None, "route": "auth_start"}),
        ("home_reply_invalid", {"source": A, "route": "none"}),
        ("session_ended", {"user": ONE, "outcome": "not_listed"}),
        ("records_unavailable", {"outcome": "records_damaged"}),
        ("signin_refused", {"user": None, "source": A, "outcome": "attempt_invalid"}),
        ("begins_limited", {"user": ONE, "source": A, "route": "signin_finish"}),
        ("passkey_failed", {"user": ONE, "source": A, "route": "none", "outcome": "bad_key"}),
    ]:
        with pytest.raises(ValueError, match="^invalid value in event$"):
            emit(event, **fields)
    for unknown in ("signin_started", PHRASE, None, []):
        with pytest.raises(ValueError, match="^unknown event$"):
            emit(unknown)
    assert len(front.lines) == count


# --- Refusals and protective headers -------------------------------------------------------------


def test_refusal_table_matches_the_contract():
    contract = (GATEHOUSE / "CONTRACT.md").read_text("utf-8")
    rows = re.findall(r"^\| `(\w+)` \| (\d{3}) \| `(.+)` \|$", contract, re.M)
    assert len(rows) == 6
    assert dict(REFUSALS) == {code: (int(status), text) for code, status, text in rows}


@pytest.mark.parametrize("sample", REFUSAL_SAMPLES, ids=lambda sample: sample["name"])
def test_refusals_match_every_sample(sample):
    """All 4xx and 5xx samples of the contract, whatever their port and route."""
    expected = sample["reply"]
    code = next(
        code
        for code, (status, text) in REFUSALS.items()
        if status == expected["status"] and (code in expected["body"] or text in expected["body"])
    )
    host = dict(sample["request"]["headers"])["Host"]
    port = {"8444": "confirm", "8445": "api", "8446": "proxied"}.get(host[-4:], "home")
    extra = [pair for pair in map(tuple, expected["headers"]) if pair[0] == "Set-Cookie"]
    reply = build_refusal(
        code,
        port=port,
        request_headers=[tuple(pair) for pair in sample["request"]["headers"]],
        home_origin=HOME,
        extra=extra,
    )
    assert reply.status == expected["status"]
    assert reply.body.decode() == expected["body"]
    size = len(expected["headers"])
    assert reply.headers[:size] == [tuple(pair) for pair in expected["headers"]]
    assert reply.headers[size:] == protective_headers(port)


@pytest.mark.parametrize("code", REFUSALS)
def test_refusal_formats(code):
    status, text = REFUSALS[code]

    def build(port, *headers):
        return build_refusal(code, port=port, request_headers=list(headers), home_origin=HOME)

    navigate = ("sec-fetch-mode", "navigate")
    for port in ("home", "confirm", "proxied"):
        page = build(port, navigate)
        assert dict(page.headers)["Content-Type"] == "text/html; charset=utf-8"
        assert page.body.decode() == (
            '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width"><link rel="icon" href="data:,"><title>Gatehouse</title>'
            f'</head><body><main><p>{text}</p><p><a href="{HOME}/">Home page</a></p></main>'
            "</body></html>"
        )
        for headers in ([], [("Sec-Fetch-Mode", "cors")], [navigate, navigate]):
            assert build(port, *headers).body == b'{"error":"%s"}' % code.encode()
    api = build("api", navigate)
    assert api.body.decode() == (
        f'{{"error":{{"message":"{text}","type":"gatehouse","code":"{code}"}}}}'
    )
    for reply in (page, api):
        assert reply.status == status
        assert_protected(reply)


def test_protective_headers():
    assert dict(protective_headers("home")) == PROTECTIVE
    assert dict(protective_headers("confirm")) == PROTECTIVE | {
        "Permissions-Policy": (
            "publickey-credentials-get=(self), publickey-credentials-create=(self)"
        )
    }
    assert dict(protective_headers("api")) == dict(protective_headers("proxied")) == PROTECTIVE
    with pytest.raises(ValueError, match="^unknown port$"):
        protective_headers("other")
    with pytest.raises(ValueError, match="^unknown refusal$"):
        build_refusal("not_listed", port="home", request_headers=[], home_origin=HOME)


@pytest.mark.parametrize(
    "origin",
    [
        f"{HOME}/",
        "http://a.example.com",
        "https://A.example.com",
        "https://a.example.com:443",
        "https://a.example.com\n",
        'https://a.example.com"',
        "https://",
        "null",
    ],
)
def test_bad_configured_origin(origin):
    with pytest.raises(ValueError, match="^invalid configured origin$"):
        check_origin(origin)


# --- Cookies and tokens --------------------------------------------------------------------------


def test_cookie_flags():
    value = new_token()
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", value) and value != new_token()
    assert len(base64.urlsafe_b64decode(value + "=")) == 32
    assert format_ticket_cookie(value) == (
        f"__Host-gh_ticket={value}; Path=/; Max-Age=600; Secure; HttpOnly; SameSite=Lax"
    )
    assert expire_ticket_cookie() == (
        "__Host-gh_ticket=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Lax"
    )
    assert format_session_cookie(value) == (
        f"__Host-gh_session={value}; Path=/; Max-Age=43200; Secure; HttpOnly; SameSite=Strict"
    )
    assert expire_session_cookie() == (
        "__Host-gh_session=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict"
    )
    for bad in ("", f"{value}\n", f"{value[:-1]};"):
        for write in (format_ticket_cookie, format_session_cookie):
            with pytest.raises(ValueError, match="^invalid cookie value$"):
                write(bad)


def test_cookies_match_the_samples():
    """Every ticket or session cookie that `front` sets anywhere in the samples."""
    seen = {
        value
        for sample in EXAMPLES["front_routes"]
        for name, value in sample["reply"]["headers"]
        if name == "Set-Cookie" and "gh_attempt" not in value
    }
    session = next(value for value in seen if "Max-Age=43200" in value)
    raw = session.partition("=")[2].partition(";")[0]
    assert seen == {format_session_cookie(raw), expire_session_cookie(), expire_ticket_cookie()}


def test_extract_single_cookie():
    name, value, other = "__Host-gh_session", "A" * 43, "B" * 43
    good = f"{name}={value}"

    def extract(*lines):
        return extract_single_cookie([("cookie", line) for line in lines], name)

    assert extract(good) == value
    assert extract(f"theme=dark; {good}; __Host-gh_ticket={other}") == value
    for lines in (
        (),
        (good, "theme=dark"),
        (f"{good}; {good}",),
        (f"{good}; {name}={other}",),
        (f"{good}; {name}",),
        (f"{name}=",),
        (f"{name}={'A' * 42}",),
        (f"{name}={'A' * 44}",),
        (f'{name}="{value}"',),
        (f"{name}={'é' * 43}",),
        (f"{good}\n",),
        (f"{name.lower()}={value}",),
        (f"x{good}",),
    ):
        assert extract(*lines) is None


def test_verify_csrf():
    token = new_token()
    assert verify_csrf(token, token)
    for bad in (None, "", token[:-1], token + "A", token + "\n", "é" * 43, new_token(), 5):
        assert verify_csrf(bad, token) is False
    assert verify_csrf("", "") is False


# --- Tickets -------------------------------------------------------------------------------------


def test_ticket_life(front):
    raw, record = front.store.create_ticket(ONE, A)
    assert front.store.check_ticket(raw, A, BOTH) == record
    assert record.csrf_token != raw and re.fullmatch(r"[A-Za-z0-9_-]{43}", record.csrf_token)
    front.now += 599
    assert front.store.check_ticket(raw, A, BOTH) == record
    front.now += 1
    assert outcome_of(front.store.check_ticket, raw, A, BOTH) == "no_ticket"
    assert front.named("ticket_made") == [
        {"time": "2026-01-01T00:00:00Z", "event": "ticket_made", "user": ONE, "source": A}
    ]


def test_ticket_is_used_up(front):
    raw, record = front.store.create_ticket(ONE, A)
    assert front.store.consume_ticket(record.ticket_id) is True
    assert front.store.consume_ticket(record.ticket_id) is False
    assert outcome_of(front.store.check_ticket, raw, A, BOTH) == "no_ticket"


@pytest.mark.parametrize("cookie", [None, "", "A" * 43, "A" * 44, "é" * 43, 5])
def test_unknown_cookies(front, cookie):
    front.store.create_ticket(ONE, A)
    front.sign_in()
    assert outcome_of(front.store.check_ticket, cookie, A, BOTH) == "no_ticket"
    assert outcome_of(front.store.check_session, cookie, A, BOTH) == "no_session"


def test_copied_ticket_is_refused_and_alerts(front):
    raw, record = front.store.create_ticket(ONE, A)
    assert outcome_of(front.store.check_ticket, raw, B, BOTH) == "ticket_other_device"
    (alert,) = front.named("ticket_wrong_device")
    assert (alert["user"], alert["source"]) == (ONE, B)
    assert front.store.check_ticket(raw, A, BOTH) == record


def test_ten_tickets_per_device(front):
    other, _ = front.store.create_ticket(TWO, B)
    raws = []
    for index in range(11):
        front.now += 1
        raws.append(front.store.create_ticket((ONE, TWO)[index % 2], A)[0])
    assert outcome_of(front.store.check_ticket, raws[0], A, BOTH) == "no_ticket"
    for raw in raws[1:]:
        front.store.check_ticket(raw, A, BOTH)
    front.store.check_ticket(other, B, BOTH)
    front.now += 600
    front.store.create_ticket(ONE, A)
    assert len(front.store._tickets) == 1  # the old ones take no memory


def test_unlisted_person_loses_everything_for_good(front):
    ticket, _ = front.store.create_ticket(ONE, A)
    session, record = front.sign_in()
    assert outcome_of(front.store.check_ticket, ticket, A, whitelist_of(TWO)) == "not_listed"
    assert outcome_of(front.store.check_ticket, ticket, A, BOTH) == "no_ticket"
    assert outcome_of(front.store.check_session, session, A, BOTH) == "no_session"
    assert front.endings() == [(ONE, "person_removed")]
    # The check couldn't return the ended id, so the next sweep does, once.
    assert front.store.reconcile_whitelist(BOTH) == [record.session_id]
    assert front.store.reconcile_whitelist(BOTH) == []


# --- GH-C4: sessions -----------------------------------------------------------------------------


def test_session_gives_its_own_token(front):
    cookie, record = front.sign_in()
    reply = front.get(cookie)
    assert (reply.status, json.loads(reply.body)) == (200, {"csrf": record.csrf_token})
    assert_protected(reply)
    assert record.csrf_token != cookie
    assert [event["event"] for event in front.events] == ["session_started"]


def test_sign_out_ends_one_session(front):
    cookie, record = front.sign_in()
    other, _ = front.sign_in(source=B)
    reply = front.post("/api/session/end", cookie, record.csrf_token)
    assert (reply.status, reply.body) == (200, b'{"ok":true}')
    assert dict(reply.headers)["Set-Cookie"] == expire_session_cookie()
    assert_protected(reply)
    assert front.ended == [record.session_id]
    assert front.endings() == [(ONE, "signed_out")]
    front.assert_refused(front.get(cookie), "no_session")
    assert front.get(other, source=B).status == 200
    assert front.store.end_session(record.session_id) is False


def test_end_all_ends_only_this_persons(front):
    mine = [front.sign_in(source=source) for source in (A, B, A)]
    theirs, _ = front.sign_in(TWO)
    cookie, record = mine[0]
    reply = front.post("/api/session/end-all", cookie, record.csrf_token)
    assert (reply.status, reply.body) == (200, b'{"ok":true}')
    assert dict(reply.headers)["Set-Cookie"] == expire_session_cookie()
    assert_protected(reply)
    assert front.ended == [item.session_id for _, item in mine]
    (event,) = front.named("sessions_ended_all")
    assert (event["user"], event["source"], event["count"]) == (ONE, A, 3)
    for (raw, _), source in zip(mine, (A, B, A)):
        assert front.get(raw, source=source).status == 404
    assert front.get(theirs).status == 200
    assert front.store.end_all_sessions(ONE, A) == []
    assert len(front.named("sessions_ended_all")) == 1


def test_idle_limit(front):
    cookie, record = front.sign_in()
    front.now += 2 * HOURS - 1
    assert front.get(cookie).status == 200  # use: the two hours start again
    front.now += 2 * HOURS - 1
    assert front.get(cookie).status == 200
    front.now += 2 * HOURS
    front.assert_refused(front.get(cookie), "no_session")
    assert front.endings() == [(ONE, "idle")]
    assert front.ended == [record.session_id]


def test_refused_requests_are_not_use(front):
    cookie, _ = front.sign_in()
    front.now += 2 * HOURS - 1
    assert front.post("/api/session/end", cookie, new_token()).status == 404
    assert front.get(cookie, source=B).status == 404
    front.store.check_session(cookie, A, BOTH, touch=False)
    front.now += 1
    front.assert_refused(front.get(cookie), "no_session")
    assert front.endings() == [(ONE, "idle")]


def test_twelve_hour_limit(front):
    cookie, record = front.sign_in()
    for _ in range(11):
        front.now += HOURS
        assert front.get(cookie).status == 200
    front.now += HOURS - 1
    assert front.get(cookie).status == 200
    front.now += 1
    front.assert_refused(front.get(cookie), "no_session")
    assert front.endings() == [(ONE, "too_old")]
    assert front.ended == [record.session_id]


def test_ten_sessions_per_person(front):
    theirs, _ = front.sign_in(TWO)
    first, record = front.sign_in()
    raws = []
    for _ in range(9):
        front.now += 1
        raws.append(front.sign_in()[0])
    assert front.get(first).status == 200  # recent use doesn't save the oldest
    raw, _, ended = front.store.create_session(ONE, B)
    assert ended == [record.session_id]
    assert front.endings() == [(ONE, "over_limit")]
    front.assert_refused(front.get(first), "no_session")
    assert all(front.get(item).status == 200 for item in [*raws, theirs])
    assert front.get(raw, source=B).status == 200


def test_expired_sessions_do_not_count_towards_ten(front):
    for _ in range(10):
        front.sign_in()
    front.now += 2 * HOURS
    _, _, ended = front.store.create_session(ONE, A)
    assert len(ended) == 10 and set(front.endings()) == {(ONE, "idle")}


def test_removed_person_stays_out_when_listed_again(front):
    cookie, record = front.sign_in()
    second, second_record = front.sign_in(source=B)
    front.whitelist = whitelist_of(TWO)
    front.assert_refused(front.get(cookie), "not_listed", user=ONE)
    assert front.ended == [record.session_id, second_record.session_id]
    assert front.endings() == [(ONE, "person_removed")] * 2
    front.whitelist = BOTH
    front.assert_refused(front.get(cookie), "no_session")
    front.assert_refused(front.get(second, source=B), "no_session", source=B)


def test_removal_takes_effect_at_anyones_request(front):
    """The removed person needn't come by: whoever does triggers the sweep."""
    cookie, record = front.sign_in()
    ticket, _ = front.store.create_ticket(ONE, A)
    front.whitelist = whitelist_of(TWO)
    front.request("GET", "/nowhere", source=B)
    assert front.ended == [record.session_id]
    front.whitelist = BOTH
    front.assert_refused(front.get(cookie), "no_session")
    assert outcome_of(front.store.check_ticket, ticket, A, BOTH) == "no_ticket"


def test_reconcile_sweeps_all_kinds(front):
    front.sign_in(TWO)
    front.now += 2 * HOURS
    gone = front.sign_in()[1]
    kept, kept_record = front.sign_in(TWO)
    # The idle one was returned by the sign-in that pruned it, so it isn't reported twice.
    assert front.store.reconcile_whitelist(whitelist_of(TWO)) == [gone.session_id]
    assert front.endings() == [(TWO, "idle"), (ONE, "person_removed")]
    front.now += 2 * HOURS
    assert front.store.reconcile_whitelist(BOTH) == [kept_record.session_id]
    assert outcome_of(front.store.check_session, kept, A, BOTH) == "no_session"


def test_copied_session_is_refused_and_alerts(front):
    cookie, record = front.sign_in()
    front.assert_refused(front.get(cookie, source=B), "session_other_device", user=ONE, source=B)
    reply = front.post("/api/session/end-all", cookie, record.csrf_token, source=B)
    front.assert_refused(
        reply, "session_other_device", user=ONE, source=B, route="api_session_end_all"
    )
    alerts = front.named("session_wrong_device")
    assert [(alert["user"], alert["source"]) for alert in alerts] == [(ONE, B)] * 2
    assert front.get(cookie).status == 200 and front.ended == []


def test_switching_accounts_ends_the_first(front):
    first, record = front.sign_in(ONE)
    raw, new, ended = front.store.create_session(TWO, A, replace_cookie=first)
    assert ended == [record.session_id]
    assert front.endings() == [(ONE, "replaced")]
    assert front.named("session_wrong_device") == []
    front.assert_refused(front.get(first), "no_session")
    assert json.loads(front.get(raw).body) == {"csrf": new.csrf_token}
    for stale in (first, None, "", "é" * 43):
        assert front.store.create_session(TWO, A, replace_cookie=stale)[2] == []


def test_replacing_from_another_device_also_alerts(front):
    first, record = front.sign_in(ONE)
    assert front.store.create_session(TWO, B, replace_cookie=first)[2] == [record.session_id]
    (alert,) = front.named("session_wrong_device")
    assert (alert["user"], alert["source"]) == (ONE, B)


def strings_in(value):
    """Every string held by an object, its containers and its attributes."""
    if isinstance(value, str):
        return {value}
    if isinstance(value, dict):
        parts = [*value.keys(), *value.values()]
    elif isinstance(value, (list, tuple)):
        parts = list(value)
    else:
        parts = list(vars(value).values()) if hasattr(value, "__dict__") else []
    return {text for part in parts for text in strings_in(part)}


def test_only_hashes_are_kept(front):
    ticket, ticket_record = front.store.create_ticket(ONE, A)
    session, session_record = front.sign_in()
    front.get(session)
    front.store.check_ticket(ticket, A, BOTH)
    held = strings_in(front.store)
    for raw in (ticket, session):
        assert hashlib.sha256(raw.encode()).hexdigest() in held
        assert not [text for text in held if raw in text]
    for secret in (ticket_record.csrf_token, session_record.csrf_token):
        assert secret in held  # the search does look inside records
        assert secret not in repr((ticket_record, session_record))


# --- Checks on a POST ----------------------------------------------------------------------------

BAD_POSTS = {
    "origin_missing": ({"drop": "Origin"}, "wrong_origin"),
    "origin_null": ({"Origin": ["null"]}, "wrong_origin"),
    "origin_confirm": ({"Origin": [CONFIRM]}, "wrong_origin"),
    "origin_slash": ({"Origin": [f"{HOME}/"]}, "wrong_origin"),
    "origin_http": ({"Origin": [HOME.replace("https", "http")]}, "wrong_origin"),
    "origin_twice": ({"Origin": [HOME, HOME]}, "wrong_origin"),
    "token_missing": ({"drop": "Gatehouse-CSRF"}, "wrong_token"),
    "token_empty": ({"Gatehouse_CSRF": [""]}, "wrong_token"),
    "token_other": ({"Gatehouse_CSRF": ["C" * 42 + "A"]}, "wrong_token"),
    "token_not_ascii": ({"Gatehouse_CSRF": ["é" * 43]}, "wrong_token"),
    "type_missing": ({"drop": "Content-Type"}, "bad_body"),
    "type_charset": ({"Content_Type": ["application/json; charset=utf-8"]}, "bad_body"),
    "type_form": ({"Content_Type": ["application/x-www-form-urlencoded"]}, "bad_body"),
    "type_twice": ({"Content_Type": ["application/json"] * 2}, "bad_body"),
}


@pytest.mark.parametrize("target", ["/api/session/end", "/api/session/end-all"])
@pytest.mark.parametrize("case", BAD_POSTS)
def test_bad_post_headers(front, case, target):
    changes, outcome = BAD_POSTS[case]
    cookie, record = front.sign_in()
    reply = front.post(target, cookie, record.csrf_token, **changes)
    front.assert_refused(reply, outcome, user=ONE, route=SESSION_ROUTES["POST", target])
    assert front.ended == [] and front.get(cookie).status == 200


BAD_BODIES = {
    "empty": b"",
    "null": b"null",
    "list": b"[]",
    "string": b'"x"',
    "cut_short": b"{",
    "extra_key": b'{"a":1}',
    "repeated_key": b'{"a":1,"a":1}',
    "two_objects": b"{}{}",
    "not_utf8": b"\xff{}",
    "byte_order_mark": b"\xef\xbb\xbf{}",
    "nan": b"NaN",
    "form": b"ok=true",
    "deep": b"[" * 100_000,
}


@pytest.mark.parametrize("case", BAD_BODIES)
def test_bad_post_body(front, case):
    cookie, record = front.sign_in()
    reply = front.post("/api/session/end", cookie, record.csrf_token, body=BAD_BODIES[case])
    front.assert_refused(reply, "bad_body", user=ONE, route="api_session_end")
    assert front.ended == [] and front.get(cookie).status == 200


def test_right_token_sent_twice(front):
    cookie, record = front.sign_in()
    twice = [record.csrf_token] * 2
    reply = front.post("/api/session/end", cookie, record.csrf_token, Gatehouse_CSRF=twice)
    front.assert_refused(reply, "wrong_token", user=ONE, route="api_session_end")


def test_post_checks_run_in_order():
    token = new_token()

    def outcome(headers, body=b"{}"):
        with pytest.raises(PostRefusedError) as caught:
            check_site_post(headers, body, HOME, token, ())
        return caught.value.outcome

    assert outcome([], b"x") == "wrong_origin"
    assert outcome([("Origin", HOME)], b"x") == "wrong_token"
    assert outcome([("Origin", HOME), ("Gatehouse-CSRF", token)]) == "bad_body"


def test_post_fields_must_be_exact():
    token = new_token()
    headers = [("origin", HOME), ("gatehouse-csrf", token), ("content-type", "application/json")]

    def check(body, keys=("action",)):
        return check_site_post(headers, body, HOME, token, keys)

    assert check(b'{"action":"issue"}') == {"action": "issue"}
    assert check(b" {} ", ()) == {}
    for body in (b"{}", b'{"action":1,"x":2}', b'{"action":1,"action":1}', b'{"Action":1}'):
        with pytest.raises(PostRefusedError, match="^bad_body$"):
            check(body)


def test_ticket_and_session_tokens_never_stand_in_for_each_other(front):
    cookie, session = front.sign_in()
    ticket_cookie, ticket = front.store.create_ticket(ONE, A)
    reply = front.post("/api/session/end", cookie, ticket.csrf_token)
    front.assert_refused(reply, "wrong_token", user=ONE, route="api_session_end")
    headers = post_headers(cookie, session.csrf_token, Origin=[CONFIRM])
    with pytest.raises(PostRefusedError, match="^wrong_token$"):
        check_site_post(headers, b"{}", CONFIRM, ticket.csrf_token, ())
    # Nor do the cookies, or another person's token.
    front.assert_refused(front.get(ticket_cookie), "no_session")
    assert outcome_of(front.store.check_ticket, cookie, A, BOTH) == "no_ticket"
    other = front.sign_in(TWO)[1]
    reply = front.post("/api/session/end", cookie, other.csrf_token)
    front.assert_refused(reply, "wrong_token", user=ONE, route="api_session_end")


def test_session_check_comes_before_the_post_checks(front):
    reply = front.request("POST", "/api/session/end", [], b"x")
    front.assert_refused(reply, "no_session", route="api_session_end")


# --- GH-C3: the whitelist is out of reach; every other route -------------------------------------


@pytest.mark.parametrize("method", ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
@pytest.mark.parametrize(
    "target",
    [
        "/whitelist",
        "/whitelist.json",
        "/admin/whitelist",
        "/api/whitelist",
        "/api/users",
        "/static/../whitelist.json",
        "/api/session/../whitelist",
        "/api/session?whitelist=1",
    ],
)
def test_no_route_reaches_the_whitelist(front, method, target):
    cookie, record = front.sign_in()
    before = dict(front.whitelist.users)
    headers = post_headers(cookie, record.csrf_token)
    replies = [
        front.request(method, target, headers, b'{"users":[]}'),
        front.request(method, target),
    ]
    for reply in replies:
        front.assert_refused(reply, "wrong_route", route="none")
    assert replies[0] == replies[1] == front.request("GET", "/no/such/page")
    assert front.whitelist is BOTH and dict(front.whitelist.users) == before


@pytest.mark.parametrize(
    ("method", "target"),
    [
        ("OPTIONS", "/api/session"),
        ("HEAD", "/api/session"),
        ("POST", "/api/session"),
        ("get", "/api/session"),
        ("GET", "/api/session/"),
        ("GET", "/api/session?"),
        ("GET", "/API/session"),
        ("GET", "//api/session"),
        ("GET", "/api/sessio%6e"),
        ("GET", "/api/session/end"),
        ("OPTIONS", "/api/session/end"),
        ("PUT", "/api/session/end"),
        ("OPTIONS", "/api/session/end-all"),
        ("GET", "/internal/health"),
    ],
)
def test_routes_match_exactly(front, method, target):
    cookie, record = front.sign_in()
    preflight = [("Access-Control-Request-Method", "POST")]
    headers = post_headers(cookie, record.csrf_token) + preflight
    front.assert_refused(
        front.request(method, target, headers, b"{}"), "wrong_route", route="none"
    )
    assert front.ended == []


def test_navigation_gets_a_page(front):
    reply = front.request("GET", "/admin/whitelist", [("Sec-Fetch-Mode", "navigate")])
    assert reply.status == 404 and b"<p>Not available.</p>" in reply.body
    assert_protected(reply)


def test_unreadable_whitelist_refuses_everyone(front):
    cookie, record = front.sign_in()
    front.whitelist = None
    replies = [
        front.get(cookie),
        front.post("/api/session/end", cookie, record.csrf_token),
        front.request("GET", "/whitelist"),
    ]
    for reply in replies:
        assert (reply.status, reply.body) == (503, b'{"error":"unavailable"}')
        assert_protected(reply)
    assert [event["outcome"] for event in front.named("records_unavailable")] == ["whitelist"]
    assert front.named("request_refused") == []  # `unavailable` isn't a counted refusal (4.5)
    front.whitelist = BOTH
    assert front.get(cookie).status == 200
    front.whitelist = None
    front.get(cookie)
    assert len(front.named("records_unavailable")) == 2  # a second outage


def test_sites_need_separate_origins(front):
    with pytest.raises(ValueError, match="^the two sites need separate origins$"):
        FrontSessionApi(HOME, HOME, front.store, front.load, front.logger)


# --- The contract's samples ----------------------------------------------------------------------


def test_there_are_nine_session_samples():
    assert len(SESSION_SAMPLES) == 9


@pytest.mark.parametrize("sample", SESSION_SAMPLES, ids=lambda sample: sample["name"])
def test_session_samples(front, monkeypatch, sample):
    tokens = iter(["A" * 43, "B" * 42 + "A"])  # the cookie, then the request token
    monkeypatch.setattr(sessions_module, "new_token", lambda: next(tokens))
    front.sign_in()
    request, expected = sample["request"], sample["reply"]
    if expected["status"] == 503:
        front.whitelist = None
    reply = front.request(
        request["method"],
        request["path"],
        [tuple(pair) for pair in request["headers"]],
        request["body"].encode(),
    )
    assert reply.status == expected["status"]
    assert reply.body.decode() == expected["body"]
    size = len(expected["headers"])
    assert reply.headers[:size] == [tuple(pair) for pair in expected["headers"]]
    assert reply.headers[size:] == protective_headers("home")
    if expected["status"] == 404:
        outcome = re.match(r"Internal code (\w+)", sample["note"])[1]
        assert front.named("request_refused")[-1]["outcome"] == outcome
        assert front.named("request_refused")[-1]["route"] == sample["route"]


# --- GH-C13: nothing private in logs or replies --------------------------------------------------


def test_nothing_private_leaks(front, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    secrets = {PHRASE, "CANARY", "canary."}

    def sign_in(*args, **kwargs):
        cookie, record = front.sign_in(*args, **kwargs)
        secrets.update((cookie, record.csrf_token))
        return cookie, record

    for source in (A, B):
        ticket, ticket_record = front.store.create_ticket(ONE, source)
        secrets.update((ticket, ticket_record.csrf_token))
    errors = []
    for check, args in [
        (front.store.check_ticket, (ticket, A, BOTH)),
        (front.store.check_ticket, (PHRASE, A, BOTH)),
        (front.store.check_session, (PHRASE, A, BOTH)),
        (front.logger.emit, (PHRASE,)),
        (format_session_cookie, (PHRASE,)),
        (front.store.create_session, (PHRASE, A)),
    ]:
        with pytest.raises((AccessRefusedError, ValueError)) as caught:
            check(*args)
        errors.append(repr(caught.value))

    first, _ = sign_in()
    cookie, record = sign_in(TWO, replace_cookie=first)
    shown, shown_token = front.get(cookie), record.csrf_token
    front.get(cookie, source=B)
    front.get(PHRASE)
    front.request("GET", f"/{PHRASE}", [("Sec-Fetch-Mode", "navigate"), ("X-Canary", PHRASE)])
    front.request(PHRASE, "/api/session")
    end = "/api/session/end"
    front.post(end, cookie, record.csrf_token, Origin=[PHRASE])
    front.post(end, cookie, PHRASE)
    front.post(end, cookie, record.csrf_token, body=json.dumps({PHRASE: PHRASE}).encode())
    front.post(end, cookie, record.csrf_token, Content_Type=[PHRASE])
    assert front.post(end, cookie, record.csrf_token).status == 200
    cookie, record = sign_in()
    assert front.post("/api/session/end-all", cookie, record.csrf_token).status == 200
    for _ in range(11):
        cookie, _ = sign_in()
    front.now += 2 * HOURS
    front.get(cookie)
    cookie, _ = sign_in()
    front.whitelist = whitelist_of(TWO)
    front.get(cookie)
    front.whitelist = None
    front.get(cookie)

    # Every event and outcome this slice can cause was seen, but for `too_old`.
    assert {event["event"] for event in front.events} == {
        "ticket_made",
        "ticket_wrong_device",
        "session_started",
        "session_wrong_device",
        "session_ended",
        "sessions_ended_all",
        "request_refused",
        "records_unavailable",
    }
    assert {event["outcome"] for event in front.events if "outcome" in event} == {
        "wrong_route",
        "no_session",
        "session_other_device",
        "not_listed",
        "wrong_origin",
        "wrong_token",
        "bad_body",
        "signed_out",
        "idle",
        "replaced",
        "over_limit",
        "person_removed",
        "whitelist",
    }

    def leaks(text):
        return [secret for secret in secrets if secret in text]

    assert not leaks("".join(front.lines) + "".join(errors))
    for reply in front.replies:
        # The one exception: GET /api/session tells the signed-in caller their own token.
        allowed = [shown_token] if reply is shown else []
        assert leaks(repr((reply.status, reply.headers, reply.body))) == allowed
        assert not leaks(repr(reply))
    assert caplog.records == []
    assert capsys.readouterr() == ("", "")
