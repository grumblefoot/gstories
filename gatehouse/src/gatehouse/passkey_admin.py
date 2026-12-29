"""The owner's tool for passkeys, run on the machine by hand (GH-R31, CONTRACT.md section 3.5).

    python -m gatehouse.passkey_admin list-waiting --waiting FILE
    python -m gatehouse.passkey_admin approve --waiting FILE --approved FILE --audit FILE
        --user ID --code CODE --device ADDRESS
    python -m gatehouse.passkey_admin list-approved --approved FILE
    python -m gatehouse.passkey_admin remove --approved FILE --audit FILE
        --user ID --credential=ID

CODE is what the person read out, and ADDRESS is that person's own device. Take neither from
`list-waiting`: the point is to compare them with it. Never run this under `front`'s account.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .passkeys import (
    MAX_RECORD_BYTES,
    ApprovedPasskey,
    PasskeyRecordsError,
    WaitingPasskeyStore,
    approved_document,
    format_utc,
    parse_approved,
    replace_file,
)
from .whitelist import USER_ID_RE, UnsafeFileError, lstat_regular, read_checked

__all__ = [
    "MAX_APPROVED_PER_USER",
    "PasskeyAdminError",
    "WaitingEntry",
    "approve_passkey",
    "list_approved",
    "list_waiting",
    "main",
    "remove_passkey",
]

MAX_APPROVED_PER_USER = 5

FilePath = str | os.PathLike[str]
AuditWrite = Callable[[str], object]


class PasskeyAdminError(Exception):
    """Not done. The text is fixed and says why, for the owner."""


@dataclass(frozen=True)
class WaitingEntry:
    user_id: str
    code: str = field(repr=False)
    device_address: str = field(repr=False)
    expires_at: str


def _load_approved(path: FilePath) -> tuple[ApprovedPasskey, ...]:
    """As `front` reads it, but the owner may of course write it."""
    file = Path(path)
    try:
        return parse_approved(read_checked(file, lstat_regular(file), MAX_RECORD_BYTES))
    except UnsafeFileError:
        raise PasskeyRecordsError("the approved passkeys are missing or unsafe") from None


def _audit(write: AuditWrite | None, event: str, user_id: str, now: float) -> None:
    if write is not None:
        line = {"time": format_utc(now), "event": event, "user": user_id}
        write(json.dumps(line, separators=(",", ":")) + "\n")


def list_waiting(waiting_path: FilePath, now_wall: float | None = None) -> list[WaitingEntry]:
    """Those that haven't lapsed."""
    now = time.time() if now_wall is None else now_wall
    return [
        WaitingEntry(user_id, item.code, item.device_address, item.expires_at)
        for user_id, item in sorted(WaitingPasskeyStore(waiting_path).load().items())
        if not item.expired(now)
    ]


def list_approved(approved_path: FilePath) -> tuple[ApprovedPasskey, ...]:
    return _load_approved(approved_path)


def approve_passkey(
    waiting_path: FilePath,
    approved_path: FilePath,
    user_id: str,
    *,
    code: str,
    device_address: str,
    audit_write: AuditWrite | None = None,
    now_wall: float | None = None,
) -> ApprovedPasskey:
    """Let a waiting passkey in. Raises PasskeyAdminError, or PasskeyRecordsError for a file."""
    now = time.time() if now_wall is None else now_wall
    store = WaitingPasskeyStore(waiting_path)
    waiting = store.load().get(user_id)
    if waiting is None:
        raise PasskeyAdminError("no passkey is waiting for this person")
    if waiting.expired(now):
        raise PasskeyAdminError("the waiting passkey has lapsed; the person has to set it up again")
    if not hmac.compare_digest(code.encode("utf-8"), waiting.code.encode("ascii")):
        raise PasskeyAdminError("the code is wrong; don't approve it")
    if device_address != waiting.device_address:
        raise PasskeyAdminError("it came from another device; don't approve it")

    approved = _load_approved(approved_path)
    if sum(record.user_id == user_id for record in approved) >= MAX_APPROVED_PER_USER:
        raise PasskeyAdminError("this person has 5 approved passkeys; remove one first")
    if any(record.credential_id == waiting.credential_id for record in approved):
        raise PasskeyAdminError("this passkey is approved already")

    record = ApprovedPasskey(
        user_id=user_id,
        credential_id=waiting.credential_id,
        user_handle=waiting.user_handle,
        alg=waiting.alg,
        public_key_spki=waiting.public_key_spki,
        approved_at=format_utc(now),
    )
    replace_file(Path(approved_path), approved_document([*approved, record]))
    # Approved from here on, whatever else fails, so the record of it comes next.
    try:
        _audit(audit_write, "passkey_approved", user_id, now)
    finally:
        try:
            store.remove(user_id, waiting.credential_id)
        except PasskeyRecordsError:
            raise PasskeyAdminError(
                "the passkey IS approved, but it couldn't be taken off the waiting list"
            ) from None
    return record


def remove_passkey(
    approved_path: FilePath,
    user_id: str,
    credential_id: str,
    *,
    audit_write: AuditWrite | None = None,
    now_wall: float | None = None,
) -> None:
    """Take one approved passkey away. It stops working at once."""
    now = time.time() if now_wall is None else now_wall
    approved = _load_approved(approved_path)
    kept = [
        record
        for record in approved
        if (record.user_id, record.credential_id) != (user_id, credential_id)
    ]
    if len(kept) == len(approved):
        raise PasskeyAdminError("this person has no such approved passkey")
    replace_file(Path(approved_path), approved_document(kept))
    _audit(audit_write, "passkey_removed", user_id, now)


# --- The command line ----------------------------------------------------------------------------


def _user_id(text: str) -> str:
    if USER_ID_RE.fullmatch(text) is None:
        raise argparse.ArgumentTypeError("not a user id")
    return text


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="gatehouse-passkeys", description="Approve and remove passkeys."
    )
    commands = parser.add_subparsers(dest="command", required=True)

    waiting = commands.add_parser("list-waiting", help="show the passkeys waiting for approval")
    waiting.add_argument("--waiting", required=True, metavar="FILE")

    approve = commands.add_parser("approve", help="approve a person's waiting passkey")
    approve.add_argument("--waiting", required=True, metavar="FILE")
    approve.add_argument("--code", required=True, help="the code the person read out to you")
    approve.add_argument("--device", required=True, help="the address of that person's device")

    remove = commands.add_parser("remove", help="remove an approved passkey")
    remove.add_argument(
        "--credential",
        required=True,
        metavar="ID",
        help="its id, from list-approved. Write --credential=ID, as an id may begin with a dash",
    )

    approved = commands.add_parser("list-approved", help="show the approved passkeys")
    for command in (approve, remove, approved):
        command.add_argument("--approved", required=True, metavar="FILE")
    for command in (approve, remove):
        command.add_argument("--user", required=True, type=_user_id, metavar="ID")
        command.add_argument("--audit", required=True, metavar="FILE", help="log to add a line to")
    return parser


def _run(args: argparse.Namespace) -> None:
    if args.command == "list-waiting":
        entries = list_waiting(args.waiting)
        for entry in entries:
            print(
                f"{entry.user_id}  code {entry.code}  device {entry.device_address}  "
                f"until {entry.expires_at}"
            )
        if not entries:
            print("No passkey is waiting.")
        return
    if args.command == "list-approved":
        records = list_approved(args.approved)
        for record in records:
            print(f"{record.user_id}  approved {record.approved_at}  {record.credential_id}")
        if not records:
            print("No passkey is approved.")
        return

    # Opened first: without a place to record it, nothing is changed.
    flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    with open(os.open(args.audit, flags, 0o600), "a", encoding="ascii") as audit:
        if args.command == "approve":
            approve_passkey(
                args.waiting,
                args.approved,
                args.user,
                code=args.code,
                device_address=args.device,
                audit_write=audit.write,
            )
            print("Approved. The person can sign in with this passkey now.")
        else:
            remove_passkey(args.approved, args.user, args.credential, audit_write=audit.write)
            print("Removed. Sessions that are already open go on until they end or are ended.")


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        _run(args)
    except (PasskeyAdminError, PasskeyRecordsError) as error:
        print(f"Stopped: {error}.")
        return 1
    except OSError:
        print("Stopped: the audit log can't be written. Check with list-approved what was done.")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
