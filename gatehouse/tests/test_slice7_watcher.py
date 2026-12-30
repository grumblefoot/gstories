"""Slice 7: the watcher and its off-machine collector (GH-C16, GH-C13). No network, no sleeping."""

import ast
import datetime
import hashlib
import json
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

import gatehouse.watcher as watcher_module
from gatehouse.events import EventLogger
from gatehouse.front_events import FRONT_EVENTS, FrontEventLogger
from gatehouse.passkey_admin import _audit
from gatehouse.watcher import (
    FIRST_PREV_HASH,
    SINGLE_EVENTS,
    SUMMED_EVENTS,
    Watcher,
    WatcherError,
    hash_watched,
    parse_record,
)
from gatehouse.watcher_collector import CollectorError, WatcherCollector

SRC = Path(watcher_module.__file__).parent
START = 1_800_000_000.0
USER = "u_sample01"
SOURCE = "ab" * 32
KEY_ID = "k_sample01"

CANARY_EMAIL = "canary.person@gmail.com"
CANARY_KEY = "gst_" + "C4nary-Key_" * 3 + "0123456789"
CANARY_TOKEN = "C4naryToken" + "x" * 32
CANARY_TEXT = "the secret phrase of the canary"
CANARIES = (CANARY_EMAIL, CANARY_KEY, CANARY_TOKEN, CANARY_TEXT, "100.64.7.7")

FRONT_SINGLES = {
    "home_unavailable": {},
    "records_unavailable": {"outcome": "keys"},
    "ticket_wrong_device": {"user": USER, "source": SOURCE},
    "session_new_device": {"user": USER, "source": SOURCE},
    "session_wrong_device": {"user": USER, "source": SOURCE},
    "passkey_waiting": {"user": USER, "source": SOURCE},
    "key_issued": {"user": USER, "source": SOURCE, "key_id": KEY_ID},
    "key_renewed": {"user": USER, "source": SOURCE, "key_id": KEY_ID},
    "key_replaced": {"user": USER, "source": SOURCE, "key_id": KEY_ID},
    "key_new_device": {"user": USER, "source": SOURCE, "key_id": KEY_ID},
}
SINGLES = [
    ("home", "home_records_unavailable", {"outcome": "home_records_damaged"}),
    ("home", "google_id_recorded", {"user": USER, "source": SOURCE}),
    *(("front", event, fields) for event, fields in FRONT_SINGLES.items()),
    ("owner_admin", "passkey_approved", {"user": USER}),
    ("owner_admin", "passkey_removed", {"user": USER}),
]
SUMMED = [
    ("home", "channel_client_refused", {}),
    ("front", "channel_server_refused", {}),
    ("front", "home_reply_invalid", {"source": SOURCE, "route": "api_me"}),
    ("front", "home_reply_invalid", {"source": None, "route": "internal_health"}),
    ("front", "signin_refused", {"user": None, "source": SOURCE, "outcome": "home_refused"}),
    (
        "front",
        "passkey_failed",
        {"user": USER, "source": SOURCE, "route": "signin_finish", "outcome": "passkey_invalid"},
    ),
    ("front", "refusal_burst", {"count": 300}),
]
_US = {"user": USER, "source": SOURCE}
RECORD_ONLY = [
    ("home", "signin_started", {"source": SOURCE}),
    ("home", "signin_limited", {"source": SOURCE}),
    ("home", "signin_check_failed", {**_US, "outcome": "not_listed"}),
    ("home", "signin_verified", _US),
    ("front", "home_available", {}),
    ("front", "request_refused", {**_US, "route": "none", "outcome": "wrong_route"}),
    ("front", "ticket_made", _US),
    ("front", "session_started", _US),
    ("front", "session_ended", {"user": USER, "outcome": "idle"}),
    ("front", "sessions_ended_all", {**_US, "count": 2}),
    ("front", "begins_limited", {**_US, "route": "key_begin"}),
    ("front", "key_revoked", {**_US, "key_id": KEY_ID}),
    ("front", "key_expired", {"user": USER, "key_id": KEY_ID}),
    ("front", "device_limited", {"source": SOURCE, "count": 31}),
]


class Host:
    """Gatehouse's machine: logs, watched files and the watcher."""

    def __init__(self, root):
        self.now = START
        self.root = root
        self.logs = {name: root / f"{name}.jsonl" for name in ("home", "front", "owner_admin")}
        for path in self.logs.values():
            path.touch()
        self.code = root / "code"
        (self.code / "sub").mkdir(parents=True)
        (self.code / "front_server.py").write_text(f"# {CANARY_TEXT}\n")
        (self.code / "sub" / "extra.py").write_text("x = 1\n")
        self.watched = {
            "whitelist": root / "whitelist.json",
            "config": root / "config.json",
            "approved_passkeys": root / "approved.json",
            "code": self.code,
        }
        for label in ("whitelist", "config", "approved_passkeys"):
            self.watched[label].write_text(f"{label} {CANARY_EMAIL} {CANARY_KEY}")
        self.output = root / "watcher.jsonl"
        self.state = root / "watcher_state.json"
        self.watcher = self.start()

    def start(self, **options):
        return Watcher(
            self.logs,
            self.watched,
            self.output,
            self.state,
            clock=lambda: self.now - START,
            wall_clock=lambda: self.now,
            **options,
        )

    def write(self, log, event, **fields):
        with open(self.logs[log], "a", encoding="ascii") as handle:
            if log == "owner_admin":
                _audit(handle.write, event, fields["user"], self.now)
            else:
                logger = EventLogger if log == "home" else FrontEventLogger
                logger(handle.write, wall_clock=lambda: self.now).emit(event, **fields)

    def raw(self, log, data):
        with open(self.logs[log], "ab") as handle:
            handle.write(data)

    def poll(self):
        """What a poll wrote, without heartbeats."""
        return [r for r in self.watcher.poll() if r["channel"] != "heartbeat"]

    def alerts(self):
        return [
            (r["event"], r.get("target", r.get("log")))
            for r in self.poll()
            if r["channel"] == "single"
        ]

    def lines(self):
        return self.output.read_text("ascii").splitlines(keepends=True)

    def pull(self, last_seq):
        return self.lines()[last_seq:]


class Admin:
    """The admin machine."""

    def __init__(self, root, host):
        self.host = host
        self.mirror = root / "mirror.jsonl"
        self.state = root / "collector_state.json"
        self.sent = []
        self.collector = self.start()

    def start(self, sink=None):
        return WatcherCollector(
            self.mirror,
            self.state,
            sink or self.sent.append,
            clock=lambda: self.host.now - START,
            wall_clock=lambda: self.host.now,
        )

    def events(self):
        return [alert["event"] for alert in self.sent]


@pytest.fixture
def host(tmp_path):
    root = tmp_path / "host"
    root.mkdir()
    host = Host(root)
    assert host.poll() == []  # the baseline
    return host


@pytest.fixture
def admin(tmp_path, host):
    root = tmp_path / "admin"
    root.mkdir()
    return Admin(root, host)


def assert_chain(lines):
    seq, previous = 0, FIRST_PREV_HASH
    for line in lines:
        assert line.endswith("\n")
        raw = line[:-1].encode("ascii")
        record = json.loads(raw)
        assert (record["seq"], record["prev_hash"]) == (seq + 1, previous)
        assert parse_record(raw, seq, previous) == record
        seq, previous = seq + 1, hashlib.sha256(raw).hexdigest()


# --- Classification ------------------------------------------------------------------------------


@pytest.mark.parametrize(("log", "event", "fields"), SINGLES, ids=[s[1] for s in SINGLES])
def test_each_single_event_alerts_at_once(host, admin, log, event, fields):
    host.write(log, event, **fields)
    host.write(log, event, **fields)
    records = host.poll()
    assert [(r["channel"], r["event"], r["log"]) for r in records] == [("single", event, log)] * 2
    assert all(record[name] == value for record in records for name, value in fields.items())
    admin.collector.pull_once(host.pull)
    assert admin.sent == records


@pytest.mark.parametrize(("log", "event", "fields"), SUMMED, ids=[s[1] for s in SUMMED])
def test_each_summed_event_waits_for_the_summary(host, log, event, fields):
    host.write(log, event, **fields)
    assert host.poll() == []
    host.now += 299
    assert host.poll() == []
    host.now += 1
    [summary] = host.poll()
    assert (summary["channel"], summary["event"]) == ("summed", "burst_summary")
    assert summary["counts"] == {event: 1}


@pytest.mark.parametrize(("log", "event", "fields"), RECORD_ONLY, ids=[r[1] for r in RECORD_ONLY])
def test_record_only_events_never_alert(host, log, event, fields):
    host.write(log, event, **fields)
    assert host.poll() == []
    host.now += 1000
    assert host.poll() == []


def test_classification_is_the_contract_table():
    table = {}
    contract = (SRC.parents[1] / "CONTRACT.md").read_text("utf-8")
    section = contract.split("\n## 7. Events")[1].split("\n## 8.")[0]
    for row in section.splitlines():
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        if len(cells) == 5 and cells[1] in ("`home`", "`front`"):
            table[cells[0].strip("`")] = (cells[1].strip("`"), cells[4].split(":")[0])
    assert len(table) == 7 + len(FRONT_EVENTS)
    for log in ("home", "front"):
        assert SINGLE_EVENTS[log] == {e for e, row in table.items() if row == (log, "single")}
    assert SUMMED_EVENTS == {e for e, row in table.items() if row[1] == "summed"}
    # And the lists in this file leave none out.
    assert {s[1] for s in SINGLES} == set().union(*SINGLE_EVENTS.values())
    assert {s[1] for s in SUMMED} == SUMMED_EVENTS
    assert {r[1] for r in RECORD_ONLY} == {e for e, row in table.items() if row[1] == "no"}


def test_a_flood_buries_nothing(host, admin):
    refusals = [s for s in SUMMED if s[1] in ("signin_refused", "passkey_failed", "refusal_burst")]
    for number in range(1000):
        log, event, fields = refusals[number % 3]
        host.write(log, event, **fields)
        if number == 400:
            host.write("front", "session_wrong_device", user=USER, source=SOURCE)
        if number == 700:
            host.write("front", "key_issued", user=USER, source=SOURCE, key_id=KEY_ID)
    assert [r["event"] for r in host.poll()] == ["session_wrong_device", "key_issued"]
    admin.collector.pull_once(host.pull)
    assert admin.events() == ["session_wrong_device", "key_issued"]

    host.now += 300
    [summary] = host.poll()
    assert summary["channel"] == "summed"
    assert summary["count"] == 1000
    assert summary["counts"] == {"passkey_failed": 333, "refusal_burst": 333, "signin_refused": 334}
    host.now += 300
    assert host.poll() == []
    admin.collector.pull_once(host.pull)
    assert [a["channel"] for a in admin.sent] == ["single", "single", "summed"]


def test_summaries_come_once_per_window_at_most(host):
    summaries = []
    for _ in range(100):
        host.write("front", "refusal_burst", count=300)
        summaries += host.poll()
        host.now += 10
    assert [s["count"] for s in summaries] == [30, 30, 30]


def test_a_restart_keeps_the_burst_and_its_window(host):
    host.write("front", "refusal_burst", count=300)
    host.poll()
    host.now += 200
    host.watcher = host.start()
    assert host.poll() == []
    host.now += 100
    assert host.poll()[0]["counts"] == {"refusal_burst": 1}


# --- Watched files -------------------------------------------------------------------------------


@pytest.mark.parametrize("home_log", ["silent", "gone"])
def test_file_changes_alert_with_home_stopped(host, home_log):
    if home_log == "gone":
        host.logs["home"].unlink()
        assert host.alerts() == [("log_tampered", "home")]
    for label in ("whitelist", "config", "approved_passkeys"):
        host.watched[label].write_text(f"new {label}")
    (host.code / "front_server.py").write_text("changed")
    records = host.poll()
    expected = {
        label: hashlib.sha256(f"new {label}".encode()).hexdigest()
        for label in ("whitelist", "config", "approved_passkeys")
    }
    expected["code:front_server.py"] = hashlib.sha256(b"changed").hexdigest()
    assert {r["target"]: r["sha256"] for r in records} == expected
    assert {(r["channel"], r["event"]) for r in records} == {("single", "file_changed")}
    assert host.poll() == []  # once for each change


def test_files_removed_added_and_put_back(host):
    host.watched["whitelist"].unlink()
    (host.code / "sub" / "extra.py").unlink()
    (host.code / "backdoor.py").write_text("x")
    assert host.alerts() == [
        ("file_missing", "whitelist"),
        ("file_added", "code:backdoor.py"),
        ("file_missing", "code:sub/extra.py"),
    ]
    assert host.poll() == []
    host.watched["whitelist"].write_text("back")
    (host.code / "sub" / "extra.py").write_text("x = 1\n")
    assert host.alerts() == [("file_changed", "whitelist"), ("file_added", "code:sub/extra.py")]


def test_links_pipes_and_folders_in_place_of_files(host, tmp_path):
    same = tmp_path / "same"
    same.write_bytes(host.watched["whitelist"].read_bytes())
    host.watched["whitelist"].unlink()
    host.watched["whitelist"].symlink_to(same)
    host.watched["config"].unlink()
    os.mkfifo(host.watched["config"])
    host.watched["approved_passkeys"].unlink()
    host.watched["approved_passkeys"].mkdir()
    (host.code / "link.py").symlink_to(same)
    assert host.alerts() == [
        ("file_missing", "whitelist"),
        ("file_missing", "config"),
        ("file_missing", "approved_passkeys"),
        ("file_added", "code:link.py"),
    ]
    assert host.poll() == []


def test_a_missing_folder_is_one_alert(host):
    host.code.rename(host.root / "elsewhere")
    assert host.alerts() == [("file_missing", "code")]
    assert host.poll() == []
    (host.root / "elsewhere" / "front_server.py").write_text("changed meanwhile")
    (host.root / "elsewhere").rename(host.code)
    assert host.alerts() == [("file_changed", "code:front_server.py")]


def test_changes_while_the_watcher_was_stopped(host):
    host.watched["config"].write_text("changed")
    host.watcher = host.start()
    assert host.alerts() == [("file_changed", "config")]


def test_the_owners_baseline(host):
    baseline = hash_watched(host.watched)
    host.output.unlink()
    host.state.unlink()
    host.watcher = host.start(baseline=baseline)
    assert host.poll() == []

    host.output.unlink()
    host.state.unlink()
    host.watched["whitelist"].write_text("changed before the first run")
    (host.code / "new.py").write_text("x")
    host.watcher = host.start(baseline=baseline)
    assert host.alerts() == [("file_changed", "whitelist"), ("file_added", "code:new.py")]
    with pytest.raises(ValueError, match="invalid baseline"):
        host.start(baseline={"whitelist": CANARY_TEXT})
    host.watched["whitelist"].unlink()
    with pytest.raises(WatcherError):
        hash_watched(host.watched)


def test_a_file_missing_from_the_first_run_on(host):
    host.output.unlink()
    host.state.unlink()
    host.watched["config"].unlink()
    host.watcher = host.start()
    assert host.alerts() == [("file_missing", "config")]


# --- Event logs ----------------------------------------------------------------------------------


def test_an_unfinished_line_waits(host):
    host.write("front", "home_unavailable")
    line = host.logs["front"].read_bytes()
    host.logs["front"].write_bytes(b"")
    host.raw("front", line[:20])
    assert host.poll() == []
    host.raw("front", line[20:])
    assert host.alerts() == [("home_unavailable", "front")]


BAD_LINES = {
    "not_json": CANARY_TEXT.encode(),
    "not_utf8": b"\xff\xfe\x00",
    "empty": b"",
    "list": b"[]",
    "deep": b"[" * 4000,
    "unknown_event": b'{"time":"2026-12-28T00:00:00Z","event":"%s"}' % CANARY_TOKEN.encode(),
    "event_is_a_list": b'{"time":"2026-12-28T00:00:00Z","event":[]}',
    "extra_field": b'{"time":"2026-12-28T00:00:00Z","event":"home_unavailable","email":"%s"}'
    % CANARY_EMAIL.encode(),
    "bad_value": b'{"time":"2026-12-28T00:00:00Z","event":"records_unavailable","outcome":"%s"}'
    % CANARY_KEY.encode(),
    "bad_time": b'{"time":"%s","event":"home_unavailable"}' % CANARY_TEXT.encode(),
    "impossible_time": b'{"time":"2026-13-41T00:00:00Z","event":"home_unavailable"}',
    "no_time": b'{"event":"home_unavailable"}',
    "repeated_key": b'{"time":"2026-12-28T00:00:00Z","event":"x","event":"home_unavailable"}',
    "event_of_another_log": b'{"time":"2026-12-28T00:00:00Z","event":"channel_client_refused"}',
    "too_long": CANARY_TEXT.encode() * 1000,
}


@pytest.mark.parametrize("bad", BAD_LINES.values(), ids=BAD_LINES)
def test_a_bad_line_alerts_and_the_next_still_counts(host, bad):
    host.raw("front", bad + b"\n")
    host.write("front", "home_unavailable")
    assert host.alerts() == [("log_tampered", "front"), ("home_unavailable", "front")]
    assert not any(canary in host.output.read_text() for canary in CANARIES)
    assert host.poll() == []


def test_a_log_full_of_rubbish_is_one_alert_per_poll(host):
    host.raw("home", b"rubbish\n" * 100_000)
    host.write("front", "home_unavailable")
    assert host.alerts() == [("home_unavailable", "front"), ("log_tampered", "home")]


def test_an_endless_line(host):
    for _ in range(3):
        host.raw("home", b"x" * 600_000)
        host.poll()
    host.raw("home", b"x\n")
    host.write("home", "home_records_unavailable", outcome="home_records_damaged")
    assert host.alerts() == [("home_records_unavailable", "home")]
    assert [json.loads(line)["event"] for line in host.lines()].count("log_tampered") == 1


@pytest.mark.parametrize("log", ["home", "front", "owner_admin"])
def test_a_shortened_log(host, log):
    host.raw(log, b"rubbish\n")
    host.poll()
    host.logs[log].write_bytes(b"")
    assert host.alerts() == [("log_tampered", log)]
    assert host.poll() == []


def test_a_log_rewritten_in_place_and_grown(host):
    host.write("front", "home_available")
    host.poll()
    host.logs["front"].write_bytes(b"")
    host.write("front", "home_unavailable")
    host.write("front", "home_unavailable")
    assert host.alerts() == [("log_tampered", "front")] + [("home_unavailable", "front")] * 2


def test_a_replaced_or_missing_log(host):
    host.write("front", "home_available")
    host.poll()
    other = host.root / "other"
    other.write_bytes(b"")
    os.replace(other, host.logs["front"])
    host.write("front", "home_unavailable")
    assert host.alerts() == [("log_tampered", "front"), ("home_unavailable", "front")]

    host.logs["front"].unlink()
    assert host.alerts() == [("log_tampered", "front")]
    assert host.poll() == []
    host.write("front", "home_unavailable")
    assert host.alerts() == [("home_unavailable", "front")]

    host.logs["front"].unlink()
    host.logs["front"].symlink_to(host.watched["whitelist"])
    assert host.alerts() == [("log_tampered", "front")]


def test_a_rotated_log_loses_nothing_and_is_no_tampering(host):
    host.write("front", "home_unavailable")
    host.poll()
    host.write("front", "key_issued", user=USER, source=SOURCE, key_id=KEY_ID)
    host.logs["front"].rename(host.root / "front.jsonl.1")
    assert host.alerts() == [("key_issued", "front")]
    with open(host.root / "front.jsonl.1", "a", encoding="ascii") as handle:
        FrontEventLogger(handle.write).emit("home_unavailable")
    host.write("front", "passkey_waiting", user=USER, source=SOURCE)
    assert host.alerts() == [("home_unavailable", "front"), ("passkey_waiting", "front")]
    assert host.poll() == []


# --- The output ----------------------------------------------------------------------------------


def test_chain_and_heartbeats_go_on_after_a_restart(host):
    for step in range(12):
        host.now += 30
        if step == 6:
            host.watcher = host.start()
        host.watcher.poll()
    host.write("front", "home_unavailable")
    host.poll()
    lines = host.lines()
    assert_chain(lines)
    beats = [json.loads(line) for line in lines if '"heartbeat"' in line]
    assert {b["event"] for b in beats} == {"watcher_alive"}
    # At 0, 60, 120, 180, then at the restart (210) and every 60 seconds from there.
    seconds = [datetime.datetime.fromisoformat(b["time"]).timestamp() - START for b in beats]
    assert seconds == [0, 60, 120, 180, 210, 270, 330]


def test_a_crash_between_writing_and_saving(host, monkeypatch):
    host.write("front", "home_unavailable")

    def fail(*_args):
        raise OSError(CANARY_TEXT)

    with monkeypatch.context() as patch:
        patch.setattr(watcher_module, "replace_file", fail)
        with pytest.raises(WatcherError) as error:
            host.poll()
    assert CANARY_TEXT not in str(error.value)
    with open(host.output, "a", encoding="ascii") as handle:
        handle.write('{"seq":9,"torn')
    host.watcher = host.start()
    assert host.alerts() == [("home_unavailable", "front")]  # twice rather than never
    assert_chain(host.lines())


def test_changes_to_the_watchers_own_files(host):
    host.poll()
    host.output.write_bytes(host.output.read_bytes()[:-30])
    assert host.alerts() == [("log_tampered", "watcher_output")]
    with open(host.output, "a", encoding="ascii") as handle:
        handle.write("foreign\n")
    assert host.alerts() == [("log_tampered", "watcher_output")]
    host.output.unlink()
    assert host.alerts() == [("log_tampered", "watcher_output")]
    assert host.poll() == []


@pytest.mark.parametrize("damage", [None, b"{", b"[]"])
def test_a_lost_state_goes_on_with_the_chain(host, damage):
    if damage is None:
        host.state.unlink()
    else:
        host.state.write_bytes(damage)
    host.watcher = host.start()
    assert host.alerts() == [("log_tampered", "watcher_state")]
    assert_chain(host.lines())


def test_run_survives_errors_and_stops(host, monkeypatch):
    stop = threading.Event()
    calls = []

    def poll():
        calls.append(1)
        if len(calls) == 3:
            stop.set()
        raise WatcherError("no")

    monkeypatch.setattr(host.watcher, "poll", poll)
    host.watcher.run(stop, interval_s=0)
    assert len(calls) == 3


def test_configuration_is_checked(host):
    with pytest.raises(ValueError, match="unknown log"):
        Watcher({"other": "x"}, {}, host.output, host.state)
    with pytest.raises(ValueError, match="invalid label"):
        Watcher({}, {CANARY_EMAIL: "x"}, host.output, host.state)


# --- The collector -------------------------------------------------------------------------------


def test_the_mirror_is_an_exact_copy_across_restarts(host, admin):
    for _ in range(5):
        host.now += 60
        host.write("front", "home_unavailable")
        host.poll()
        admin.collector.pull_once(host.pull)
        admin.collector = admin.start()
    assert admin.mirror.read_bytes() == host.output.read_bytes()
    assert admin.events() == ["home_unavailable"] * 5
    assert admin.collector.check_prefix(host.lines())


def test_a_stopped_watcher(host, admin):
    admin.collector.pull_once(host.pull)
    host.now += 180
    assert admin.collector.check_liveness()
    host.now += 1
    admin.collector.pull_once(host.pull)  # copying still works, but nothing new comes
    assert not admin.collector.check_liveness()
    admin.collector = admin.start()
    host.now += 1000
    assert not admin.collector.check_liveness()
    assert admin.sent == [
        {"time": admin.sent[0]["time"], "channel": "single", "event": "watcher_stopped"}
    ]

    host.watcher.poll()
    admin.collector.pull_once(host.pull)
    assert admin.collector.check_liveness()
    host.now += 181
    assert not admin.collector.check_liveness()
    assert admin.events() == ["watcher_stopped"] * 2


def test_stopped_copying(host, admin):
    def refuse(_last_seq):
        raise ConnectionError(CANARY_TEXT)

    for _ in range(4):
        host.now += 60
        host.watcher.poll()
        assert admin.collector.pull_once(refuse) == 0
        admin.collector.check_liveness()
    assert admin.events() == ["watcher_stopped"]


def test_an_old_backlog_is_no_sign_of_life(host, admin):
    host.now += 1000
    admin.collector.pull_once(host.pull)
    assert admin.collector.last_seq > 0
    assert not admin.collector.check_liveness()


def test_a_future_time_hides_no_silence(host, admin):
    host.now += 10_000_000
    host.watcher.poll()
    host.now -= 10_000_000
    admin.collector.pull_once(host.pull)
    host.now += 181
    assert not admin.collector.check_liveness()


def test_setting_the_wall_clock_back_hides_no_silence(tmp_path):
    wall, mono, sent = [START], [0.0], []
    collector = WatcherCollector(
        tmp_path / "m",
        tmp_path / "s",
        sent.append,
        wall_clock=lambda: wall[0],
        clock=lambda: mono[0],
    )
    wall[0] -= 5000
    mono[0] += 181
    assert not collector.check_liveness()


def rechained(records):
    """What somebody in control of Gatehouse's machine could write."""
    lines, previous = [], FIRST_PREV_HASH
    for seq, record in enumerate(records, 1):
        line = json.dumps({**record, "seq": seq, "prev_hash": previous}, separators=(",", ":"))
        previous = hashlib.sha256(line.encode()).hexdigest()
        lines.append(line + "\n")
    return lines


@pytest.mark.parametrize("attack", ["edit", "rewrite", "remove", "shorten"])
def test_rewriting_the_past(host, admin, attack):
    host.write("front", "session_wrong_device", user=USER, source=SOURCE)
    host.poll()
    admin.collector.pull_once(host.pull)
    copy = admin.mirror.read_bytes()
    admin.sent.clear()

    host.write("front", "home_unavailable")
    host.poll()
    records = [json.loads(line) for line in host.lines()]
    assert records[1]["event"] == "session_wrong_device"
    if attack == "edit":
        lines = host.lines()
        lines[1] = lines[1].replace(USER, "u_nobody00")
    elif attack == "rewrite":
        records[1]["user"] = "u_nobody00"
        lines = rechained(records)
    elif attack == "remove":
        lines = rechained([records[0], *records[2:]])
    else:
        lines = host.lines()[:1]
    if attack == "rewrite":  # the next line no longer follows from the copy
        assert admin.collector.ingest_lines(lines[2:]) == 0
        assert admin.events() == ["copy_tampered"]
    assert not admin.collector.check_prefix(lines)
    assert admin.events() == ["copy_tampered"]
    assert admin.sent[0]["channel"] == "single"
    assert admin.mirror.read_bytes() == copy
    # The true line is still taken, and the next incident alerts again.
    assert admin.collector.pull_once(host.pull) == 1
    assert admin.collector.ingest_lines(["{}"]) == 0
    assert admin.events() == ["copy_tampered", "home_unavailable", "copy_tampered"]


def _bad_next_lines():
    head = {"seq": 2, "prev_hash": None, "time": "2027-01-15T08:00:00Z"}
    alive = {**head, "channel": "heartbeat", "event": "watcher_alive"}
    single = {**head, "channel": "single"}
    summary = {
        **head,
        "channel": "summed",
        "event": "burst_summary",
        "since": "2027-01-15T08:00:00Z",
        "count": 1,
        "counts": {"signin_refused": 1},
    }
    issued = {
        **single,
        "event": "key_issued",
        "log": "front",
        "logged_at": "2027-01-15T08:00:00Z",
        "user": USER,
        "source": SOURCE,
        "key_id": KEY_ID,
    }
    yield "good_heartbeat", alive, True
    yield "good_summary", summary, True
    yield "good_single", issued, True
    yield "skipped_seq", {**alive, "seq": 3}, False
    yield "repeated_seq", {**alive, "seq": 1}, False
    yield "seq_is_a_float", {**alive, "seq": 2.0}, False
    yield "wrong_hash", {**alive, "prev_hash": "1" * 64}, False
    yield "bad_time", {**alive, "time": "now"}, False
    yield "extra_field", {**alive, "note": CANARY_TEXT}, False
    yield "unknown_channel", {**alive, "channel": "other"}, False
    yield "channel_is_a_list", {**alive, "channel": []}, False
    yield "single_as_heartbeat", {**issued, "channel": "heartbeat"}, False
    yield "refusal_as_single", {**issued, "event": "signin_refused"}, False
    yield "wrong_log", {**issued, "log": "home"}, False
    yield "bad_user", {**issued, "user": CANARY_EMAIL}, False
    yield "bad_total", {**summary, "count": 2}, False
    yield "bad_counts", {**summary, "counts": {CANARY_EMAIL: 1}}, False
    yield "no_counts", {**summary, "counts": []}, False
    yield "forged_local_alert", {**single, "event": "watcher_stopped"}, False
    yield "event_is_a_dict", {**issued, "event": {}}, False
    yield "bad_target", {**single, "event": "file_missing", "target": CANARY_EMAIL}, False
    yield (
        "bad_digest",
        {**single, "event": "file_changed", "target": "config", "sha256": CANARY_TOKEN},
        False,
    )


@pytest.mark.parametrize(
    ("record", "good"),
    [case[1:] for case in _bad_next_lines()],
    ids=[case[0] for case in _bad_next_lines()],
)
def test_only_well_formed_next_lines_are_copied(host, admin, record, good):
    assert admin.collector.pull_once(host.pull) == 1
    copy = admin.mirror.read_bytes()
    if record["prev_hash"] is None:
        record = {**record, "prev_hash": hashlib.sha256(copy[:-1]).hexdigest()}
    line = json.dumps(record, separators=(",", ":"))
    assert admin.collector.ingest_lines([line]) == (1 if good else 0)
    assert admin.mirror.read_bytes() == copy + (line.encode() + b"\n" if good else b"")
    assert ("copy_tampered" in admin.events()) is not good
    assert not any(canary in json.dumps(admin.sent) for canary in CANARIES)


@pytest.mark.parametrize(
    "change",
    [
        lambda line: line + "\n",  # an empty second line
        lambda line: " " + line,
        lambda line: line.replace(":", ": ", 1),
        lambda line: line.replace("watcher_alive", "watcher\\u005falive"),
        lambda line: line.replace('"seq":2', '"seq":2,"seq":2'),
        lambda line: line + "é",
        lambda line: "\ud800",
        lambda line: line.encode(),
        lambda line: None,
    ],
)
def test_one_spelling_only(host, admin, change):
    host.now += 60
    host.watcher.poll()
    first, second = host.lines()
    assert admin.collector.ingest_lines([first, change(second)]) == 1
    assert admin.events() == ["copy_tampered"]
    assert admin.mirror.read_text() == first


def test_a_line_still_being_written_is_left(host, admin):
    assert admin.collector.pull_once(lambda _seq: [host.lines()[0][:-5]]) == 0
    assert admin.sent == []
    assert admin.collector.pull_once(host.pull) == 1


def test_a_sink_that_fails_loses_no_alert(host, admin):
    host.write("front", "refusal_burst", count=300)
    host.poll()
    host.now += 300
    host.write("front", "home_unavailable")
    host.write("front", "home_unavailable")
    host.poll()
    got, broken = [], [True]

    def sink(alert):
        if broken[0] and len(got) == 1:
            raise RuntimeError("phone is off")
        got.append(alert["event"])

    admin.collector = admin.start(sink)
    with pytest.raises(RuntimeError):
        admin.collector.pull_once(host.pull)
    broken[0] = False
    admin.collector = admin.start(sink)  # also after a restart
    admin.collector.check_liveness()
    assert got == ["home_unavailable", "home_unavailable", "burst_summary"]


def test_a_crash_while_copying(host, admin):
    host.write("front", "home_unavailable")
    host.poll()
    with open(admin.mirror, "a", encoding="ascii") as handle:  # copied, state not saved, and torn
        handle.write("".join(host.lines()) + '{"seq":')
    admin.collector = admin.start()
    assert admin.mirror.read_bytes() == host.output.read_bytes()
    admin.collector.check_liveness()
    assert admin.events() == ["home_unavailable"]


def test_a_damaged_mirror_is_reported_and_left_alone(host, admin):
    admin.collector.pull_once(host.pull)
    damaged = admin.mirror.read_bytes().replace(b"alive", b"ALIVE")
    admin.mirror.write_bytes(damaged)
    with pytest.raises(CollectorError):
        admin.start()
    admin.mirror.unlink()
    with pytest.raises(CollectorError):
        admin.start()
    assert admin.events() == ["copy_tampered"] * 2
    with pytest.raises(CollectorError):  # also while it runs
        host.now += 60
        host.watcher.poll()
        admin.collector.pull_once(host.pull)


def test_a_lost_collector_state(host, admin):
    host.write("front", "home_unavailable")
    host.poll()
    admin.collector.pull_once(host.pull)
    admin.sent.clear()
    admin.state.unlink()
    admin.collector = admin.start()
    admin.collector.check_liveness()
    assert admin.events() == ["copy_tampered"]
    host.now += 60
    host.watcher.poll()
    assert admin.collector.pull_once(host.pull) == 1


# --- Static checks and log hygiene ---------------------------------------------------------------


def _imports(name):
    for node in ast.walk(ast.parse((SRC / name).read_text("utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            yield node.module.split(".")[0]


def test_the_watcher_has_no_network_code():
    network = {"socket", "http", "urllib", "ssl", "httpx", "asyncio", "socketserver", "subprocess"}
    for name in ("watcher.py", "watcher_collector.py"):
        found = set(_imports(name))
        assert not found & (network | {"logging"})
        assert found <= sys.stdlib_module_names
        assert "print(" not in (SRC / name).read_text("utf-8")
    # Nor does anything that it loads.
    code = "import sys, gatehouse.watcher; print(*{m.split('.')[0] for m in sys.modules})"
    loaded = subprocess.run(
        [sys.executable, "-c", code],
        env={"PYTHONPATH": str(SRC.parent), "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split()
    assert "gatehouse" in loaded
    assert not set(loaded) & (network | {"_socket", "_ssl"})


def test_the_watcher_only_reads_what_it_watches(host):
    host.write("home", "channel_client_refused")
    host.raw("front", b"rubbish\n")
    own = (host.state, host.output)
    paths = [p for p in host.root.rglob("*") if p.is_file() and p not in own]
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in paths}
    host.poll()
    assert before == {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in paths}


def test_nothing_private_gets_out(host, admin, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    canaries = [*CANARIES, *(c.lower() for c in CANARIES)]
    for bad in BAD_LINES.values():
        host.raw("home", bad + b"\n")
    for number, canary in enumerate(CANARIES):
        host.raw("front", canary.encode() + b"\n")
        host.raw("owner_admin", json.dumps({"event": "passkey_approved", "user": canary}).encode())
        host.raw("owner_admin", b"\n")
        host.watched["whitelist"].write_text(canary)
        (host.code / "front_server.py").write_text(canary)
        (host.code / f"{canary}.py").write_text(canary)  # a file name is hostile too
        (host.code / canary).mkdir()
        (host.code / canary / f"file{number}.py").symlink_to(canary)
        host.now += 100
        host.poll()
        admin.collector.pull_once(host.pull)
    lines = host.lines()
    assert admin.collector.ingest_lines([json.dumps({"seq": CANARY_TOKEN})]) == 0
    assert "file_added" in admin.events()
    assert {"log_tampered", "file_changed", "copy_tampered"} <= set(admin.events())
    assert_chain(lines)
    captured = capsys.readouterr()
    everything = [
        *(p.read_text() for p in (host.output, host.state, admin.mirror, admin.state)),
        json.dumps(admin.sent),
        caplog.text,
        captured.out,
        captured.err,
    ]
    assert not [c for c in canaries for text in everything if c in text]
    assert captured.out == captured.err == caplog.text == ""
