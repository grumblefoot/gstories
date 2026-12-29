"""Runs `home` as a service: one process, one Unix socket.

    python -m gatehouse.home_main --config FILE

FILE is JSON with exactly these fields: `home_origin`, `confirm_origin`, `client_id`,
`client_secret_file` (a path, or null for `google_client_secret` in systemd's credentials folder),
`socket_path`, `front_user` (the account that `front` runs under), `whitelist_path`,
`google_ids_path` and `event_log_path`.

Google's client secret comes from that file only, never from FILE or the command line. Unfinished
sign-ins and their limits are in this process's memory, so there must never be a second one.
"""

from __future__ import annotations

import asyncio
import functools
import os
import pwd
import sys
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from .events import EventLogger
from .google_ids import GoogleIdStore
from .google_oidc import GoogleOidcConfig, GoogleOidcProvider
from .home_auth import HomeAuthHandler
from .home_server import HomeServer
from .refusals import check_origin
from .watcher_main import (
    STOP_SIGNALS,
    ConfigError,
    EventFile,
    absolute_path,
    exact_object,
    read_file,
    run_service,
    text_field,
)
from .whitelist import load_whitelist

__all__ = ["HomeSettings", "load_settings", "main", "run"]

SECRET_NAME = "google_client_secret"  # noqa: S105 - the name of the file
MAX_SECRET_BYTES = 4096
STOP_TIMEOUT_S = 2.0

_FIELDS = (
    "home_origin",
    "confirm_origin",
    "client_id",
    "client_secret_file",
    "socket_path",
    "front_user",
    "whitelist_path",
    "google_ids_path",
    "event_log_path",
)


@dataclass(frozen=True)
class HomeSettings:
    confirm_origin: str
    oidc: GoogleOidcConfig = field(repr=False)
    socket_path: Path
    front_uid: int
    whitelist_path: Path
    google_ids_path: Path
    event_log: EventFile


def _read_secret(configured: object) -> str:
    if configured is not None:
        path = absolute_path(configured)
    else:
        path = absolute_path(os.environ.get("CREDENTIALS_DIRECTORY")) / SECRET_NAME
    # systemd gives a credential to the service's group too, so only "others" are refused.
    data = read_file(path, MAX_SECRET_BYTES, forbidden_mode=0o007)
    return data.removesuffix(b"\n").decode("ascii")


def load_settings(document: object) -> HomeSettings:
    fields = exact_object(document, _FIELDS)
    home_origin = check_origin(text_field(fields["home_origin"]))
    confirm_origin = check_origin(text_field(fields["confirm_origin"]))
    if home_origin == confirm_origin:
        raise ConfigError("the two sites need separate origins")
    return HomeSettings(
        confirm_origin=confirm_origin,
        oidc=GoogleOidcConfig(
            client_id=text_field(fields["client_id"]),
            client_secret=_read_secret(fields["client_secret_file"]),
            redirect_uri=f"{home_origin}/auth/callback",
        ),
        socket_path=absolute_path(fields["socket_path"]),
        front_uid=pwd.getpwnam(text_field(fields["front_user"])).pw_uid,
        whitelist_path=absolute_path(fields["whitelist_path"]),
        google_ids_path=absolute_path(fields["google_ids_path"]),
        event_log=EventFile(absolute_path(fields["event_log_path"])),
    )


async def run(settings: HomeSettings, stop: asyncio.Event) -> None:
    """Serve until `stop` is set."""
    events = EventLogger(settings.event_log)
    auth = HomeAuthHandler(
        provider=GoogleOidcProvider(settings.oidc),
        whitelist_path=settings.whitelist_path,
        google_ids=GoogleIdStore(settings.google_ids_path),
        events=events,
    )
    server = HomeServer(
        settings.socket_path,
        settings.front_uid,
        settings.confirm_origin,
        functools.partial(load_whitelist, settings.whitelist_path),
        auth,
        events,
    )
    await server.start()
    try:
        await stop.wait()
    finally:
        try:
            async with asyncio.timeout(STOP_TIMEOUT_S):
                await server.stop()
        except TimeoutError:
            # A connection that came in the same instant wasn't known yet. Now it is.
            await server.stop()


async def _until_signal(settings: HomeSettings) -> None:
    loop = asyncio.get_running_loop()
    loop.set_exception_handler(lambda _loop, _context: None)  # else asyncio would log it
    stop = asyncio.Event()
    for number in STOP_SIGNALS:
        loop.add_signal_handler(number, stop.set)
    await run(settings, stop)


def main(argv: Sequence[str] | None = None) -> int:
    return run_service(argv, load_settings, lambda settings: asyncio.run(_until_signal(settings)))


if __name__ == "__main__":
    sys.exit(main())
