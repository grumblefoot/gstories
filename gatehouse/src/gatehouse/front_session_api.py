"""`front`'s session routes on the home site, and the checks on every POST of the two sites.

A pure handler: request parts in, reply out (CONTRACT.md sections 3.1, 3.3, 5.8 and 5.9). Framing,
`home`'s health and the `Host` check come before it, and belong to the server around it.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from types import MappingProxyType

from .front_events import FrontEventLogger
from .refusals import (
    FrontResponse,
    Headers,
    build_refusal,
    check_origin,
    header_values,
    json_response,
)
from .sessions import (
    SESSION_COOKIE,
    AccessRefusedError,
    SessionStore,
    expire_session_cookie,
    extract_single_cookie,
    verify_csrf,
)
from .whitelist import Whitelist, WhitelistError, strict_json

__all__ = ["SESSION_ROUTES", "FrontSessionApi", "PostRefusedError", "check_site_post"]

# Method and raw target, matched exactly: no decoding, no query. The value is the route id.
SESSION_ROUTES = MappingProxyType(
    {
        ("GET", "/api/session"): "api_session",
        ("POST", "/api/session/end"): "api_session_end",
        ("POST", "/api/session/end-all"): "api_session_end_all",
    }
)


class PostRefusedError(Exception):
    """A POST failed a check. `outcome` is an internal code."""

    def __init__(self, outcome: str) -> None:
        super().__init__(outcome)
        self.outcome = outcome


def check_site_post(
    headers: Headers,
    body: bytes,
    expected_origin: str,
    expected_csrf: str,
    expected_keys: Collection[str],
) -> dict[str, object]:
    """The checks on every POST of the two sites, in the contract's order. Returns the fields.

    Only the names of the fields are checked here. Their values are the route's own business.
    """
    if header_values(headers, "Origin") != [expected_origin]:
        raise PostRefusedError("wrong_origin")
    tokens = header_values(headers, "Gatehouse-CSRF")
    if len(tokens) != 1 or not verify_csrf(tokens[0], expected_csrf):
        raise PostRefusedError("wrong_token")
    if header_values(headers, "Content-Type") != ["application/json"]:
        raise PostRefusedError("bad_body")
    try:
        fields = strict_json(body)
    except ValueError:
        raise PostRefusedError("bad_body") from None
    if not isinstance(fields, dict) or fields.keys() != set(expected_keys):
        raise PostRefusedError("bad_body")
    return fields


class FrontSessionApi:
    def __init__(
        self,
        home_origin: str,
        confirm_origin: str,
        sessions: SessionStore,
        whitelist_loader: Callable[[], Whitelist],
        events: FrontEventLogger,
        *,
        on_sessions_ended: Callable[[list[str]], object] = lambda _ended: None,
    ) -> None:
        """`on_sessions_ended` gets the ids of ended sessions, to cut the replies open on them."""
        self._home_origin = check_origin(home_origin)
        if check_origin(confirm_origin) == home_origin:
            raise ValueError("the two sites need separate origins")
        self._sessions = sessions
        self._load_whitelist = whitelist_loader
        self._events = events
        self._on_sessions_ended = on_sessions_ended
        self._whitelist_down = False

    def handle(
        self, method: str, target: str, headers: Headers, body: bytes, source: str
    ) -> FrontResponse:
        """Answer one request. `target` is the raw path with any query; `source` is the device."""
        try:
            whitelist = self._load_whitelist()
        except WhitelistError:
            if not self._whitelist_down:
                self._whitelist_down = True
                self._events.emit("records_unavailable", outcome="whitelist")
            return self._refusal("unavailable", headers)
        self._whitelist_down = False

        route = SESSION_ROUTES.get((method, target), "none")
        try:
            if route == "none":
                raise AccessRefusedError("wrong_route")
            return self._answer(route, headers, body, source, whitelist)
        except AccessRefusedError as refusal:
            self._events.emit(
                "request_refused",
                user=refusal.user_id,
                source=source,
                route=route,
                outcome=refusal.outcome,
            )
            return self._refusal("refused", headers)
        finally:
            # Whoever left the whitelist loses everything now, not only when they come back.
            self._report(self._sessions.reconcile_whitelist(whitelist))

    def _answer(
        self, route: str, headers: Headers, body: bytes, source: str, whitelist: Whitelist
    ) -> FrontResponse:
        cookie = extract_single_cookie(headers, SESSION_COOKIE)
        if route == "api_session":
            session = self._sessions.check_session(cookie, source, whitelist)
            return json_response(200, {"csrf": session.csrf_token}, "home")

        # Not use yet: only an accepted request keeps a session alive, and these end it.
        session = self._sessions.check_session(cookie, source, whitelist, touch=False)
        try:
            check_site_post(headers, body, self._home_origin, session.csrf_token, ())
        except PostRefusedError as refusal:
            raise AccessRefusedError(refusal.outcome, session.user_id) from None
        if route == "api_session_end":
            self._sessions.end_session(session.session_id)
            self._report([session.session_id])
        else:
            self._report(self._sessions.end_all_sessions(session.user_id, source))
        expired = [("Set-Cookie", expire_session_cookie())]
        return json_response(200, {"ok": True}, "home", extra=expired)

    def _report(self, ended: list[str]) -> None:
        if ended:
            self._on_sessions_ended(ended)

    def _refusal(self, code: str, headers: Headers) -> FrontResponse:
        return build_refusal(
            code, port="home", request_headers=headers, home_origin=self._home_origin
        )
