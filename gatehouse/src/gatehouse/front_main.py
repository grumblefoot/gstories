"""Runs `front` as a service: the four TLS ports, the health checks and the sweep.

    python -m gatehouse.front_main --config FILE

FILE is JSON with exactly the fields of `_FIELDS`:

- `home_origin`, `confirm_origin`, `proxied_origin`: each site listens on the port in its origin.
- `api_port`, and `listen_address`: the one IP address of all four ports, so one address family.
- `rp_id`: the host name that passkeys belong to. `provider_prefix`: where a sign-in may lead.
- `tls_cert_path` (with its chain), `tls_key_path`.
- `socket_path`, and `home_user`: the account that `home` runs under.
- `whitelist_path`, `approved_passkeys_path` (the owner's), `waiting_passkeys_path`, `keys_path`,
  `source_key_path`, `known_devices_path` (made by the installer), `event_log_path`.
- `allowlist_path`: the proxied service's routes. `proxied_service`: its id in the whitelist.
- `user_upstreams`, `spm_upstreams`: user id to `{"address": IP, "port": number}`, each person's
  own SillyTavern and SPM.
"""

from __future__ import annotations

import asyncio
import functools
import ipaddress
import pwd
import ssl
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from .confirm_site import ConfirmSite
from .devices import DeviceStore
from .front_events import FrontEventLogger
from .front_server import FrontConfig, FrontHooks, FrontServer, ProxiedAllowlist
from .home_channel import (
    HealthMonitor,
    HomeChannelClient,
    check_google_client_id,
    check_provider_prefix,
)
from .key_routes import KeyRoutes
from .limits import RefusalLimiter
from .passkeys import ApprovedPasskeyStore, PasskeyManager, WaitingPasskeyStore
from .refusals import check_origin
from .sessions import SessionStore
from .spm_keys import KeyStore
from .watcher_main import (
    MAX_CONFIG_BYTES,
    STOP_SIGNALS,
    ConfigError,
    EventFile,
    absolute_path,
    exact_object,
    read_file,
    run_service,
    text_field,
)
from .whitelist import USER_ID_RE, load_whitelist

__all__ = ["FrontSettings", "load_settings", "load_tls", "main", "make_front", "run"]

STOP_TIMEOUT_S = 2.0

_PATHS = (
    "socket_path",
    "whitelist_path",
    "approved_passkeys_path",
    "waiting_passkeys_path",
    "keys_path",
    "source_key_path",
    "known_devices_path",
)
_FIELDS = (
    *_PATHS,
    "home_origin",
    "confirm_origin",
    "proxied_origin",
    "api_port",
    "listen_address",
    "rp_id",
    "provider_prefix",
    "google_client_id",
    "max_connections_per_source",
    "exempt_source_address",
    "tls_cert_path",
    "tls_key_path",
    "home_user",
    "event_log_path",
    "allowlist_path",
    "proxied_service",
    "user_upstreams",
    "spm_upstreams",
)


@dataclass(frozen=True)
class FrontSettings:
    front: FrontConfig
    ports: dict[str, int]
    listen_address: str
    rp_id: str
    provider_prefix: str
    google_client_id: str
    tls: ssl.SSLContext
    home_uid: int
    event_log: EventFile
    paths: dict[str, Path]


def _port(value: object) -> int:
    if type(value) is not int or not 1 <= value <= 65535:
        raise ConfigError("not a port")
    return value


def _origin_port(origin: str) -> int:
    return _port(int(origin.removeprefix("https://").partition(":")[2] or 443))


def _upstreams(value: object) -> dict[str, tuple[str, int]]:
    """Addresses, not names: no lookup may decide whose instance a request reaches (GH-R14)."""
    if not isinstance(value, dict):
        raise ConfigError("not a list of instances")
    found = {}
    for user_id, raw in value.items():
        if USER_ID_RE.fullmatch(user_id) is None:
            raise ConfigError("not a user id")
        place = exact_object(raw, ("address", "port"))
        address = ipaddress.ip_address(text_field(place["address"]))
        found[user_id] = (str(address), _port(place["port"]))
    return found


def load_tls(cert_path: Path, key_path: Path) -> ssl.SSLContext:
    read_file(cert_path, MAX_CONFIG_BYTES, forbidden_mode=0o022)
    read_file(key_path, MAX_CONFIG_BYTES, forbidden_mode=0o007)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    # The empty password makes a locked key fail, where OpenSSL would ask for one on a terminal.
    context.load_cert_chain(cert_path, key_path, password="")  # noqa: S106
    return context


def load_settings(document: object) -> FrontSettings:
    fields = exact_object(document, _FIELDS)
    origins = {
        name: check_origin(text_field(fields[f"{name}_origin"]))
        for name in ("home", "confirm", "proxied")
    }
    ports = {name: _origin_port(origin) for name, origin in origins.items()}
    ports["api"] = _port(fields["api_port"])
    if len(set(ports.values())) != len(ports):
        raise ConfigError("two of the four share a port")
    address = ipaddress.ip_address(text_field(fields["listen_address"]))
    if address.is_unspecified:
        raise ConfigError("name the one address to listen on")
    allowlist = read_file(
        absolute_path(fields["allowlist_path"]), MAX_CONFIG_BYTES, forbidden_mode=0o022
    )
    exempt_raw = fields["exempt_source_address"]
    exempt_source = (
        None if exempt_raw is None else str(ipaddress.ip_address(text_field(exempt_raw)))
    )
    max_per_source = fields["max_connections_per_source"]
    if type(max_per_source) is not int:
        raise ConfigError("not a connection cap")
    paths = {name: absolute_path(fields[name]) for name in _PATHS}
    settings = FrontSettings(
        front=FrontConfig(
            home_origin=origins["home"],
            confirm_origin=origins["confirm"],
            proxied_origin=origins["proxied"],
            proxied_service=text_field(fields["proxied_service"]),
            user_upstreams=_upstreams(fields["user_upstreams"]),
            spm_upstreams=_upstreams(fields["spm_upstreams"]),
            allowlist=ProxiedAllowlist.from_json(allowlist),
            max_connections_per_source=max_per_source,
            exempt_source_address=exempt_source,
        ),
        ports=ports,
        listen_address=str(address),
        rp_id=text_field(fields["rp_id"]),
        provider_prefix=check_provider_prefix(text_field(fields["provider_prefix"])),
        google_client_id=check_google_client_id(text_field(fields["google_client_id"])),
        tls=load_tls(
            absolute_path(fields["tls_cert_path"]), absolute_path(fields["tls_key_path"])
        ),
        home_uid=pwd.getpwnam(text_field(fields["home_user"])).pw_uid,
        event_log=EventFile(absolute_path(fields["event_log_path"])),
        paths=paths,
    )
    make_front(settings)  # what it refuses, such as an rp_id of another host, is a bad file too
    return settings


def make_front(settings: FrontSettings) -> FrontServer:
    """Every part of `front`, put together. Opens nothing."""
    config, paths = settings.front, settings.paths
    events = FrontEventLogger(settings.event_log)
    sessions = SessionStore(events)
    passkeys = PasskeyManager(
        ApprovedPasskeyStore(paths["approved_passkeys_path"]),
        WaitingPasskeyStore(paths["waiting_passkeys_path"]),
        events,
        rp_id=settings.rp_id,
        confirm_origin=config.confirm_origin,
    )
    keys = KeyStore(paths["keys_path"], events)
    key_routes = KeyRoutes(
        config.home_origin, config.confirm_origin, keys=keys, passkeys=passkeys, events=events
    )
    confirm_site = ConfirmSite(
        config.home_origin,
        config.confirm_origin,
        sessions=sessions,
        passkeys=passkeys,
        events=events,
        key_routes_handler=key_routes.handle,
    )
    home = HomeChannelClient(
        paths["socket_path"],
        settings.home_uid,
        config.home_origin.removeprefix("https://"),
        settings.provider_prefix,
        events,
        google_client_id=settings.google_client_id,
    )
    front = FrontServer(
        config,
        sessions=sessions,
        whitelist_loader=functools.partial(load_whitelist, paths["whitelist_path"]),
        devices=DeviceStore(paths["source_key_path"], paths["known_devices_path"], events),
        limiter=RefusalLimiter(events),
        home=home,
        health=HealthMonitor(home.is_healthy, events),
        events=events,
        hooks=FrontHooks(
            confirm_site=confirm_site.handle,
            home_routes=key_routes.home_routes,
            record_checks={"passkeys": passkeys.check_records},
        ),
        keys=keys,
    )
    confirm_site.attach(front)
    key_routes.attach(front)
    return front


async def run(settings: FrontSettings, stop: asyncio.Event) -> None:
    """Serve until `stop` is set."""
    front = make_front(settings)
    try:
        for name in ("home", "confirm", "proxied", "api"):
            await front.listen(
                name, settings.listen_address, settings.ports[name], tls=settings.tls
            )
        front.start_background()
        await stop.wait()
    finally:
        try:
            async with asyncio.timeout(STOP_TIMEOUT_S):
                await front.stop()
        except TimeoutError:
            # A connection that came in the same instant wasn't known yet. Now it is.
            await front.stop()


async def _until_signal(settings: FrontSettings) -> None:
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
