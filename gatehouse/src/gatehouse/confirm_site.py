"""The confirm site: sign in with a passkey, or set up a new one (CONTRACT.md section 3.4).

`home` never sees any of this. The server around it has checked framing, the records and `Host`.
A finish that fails leaves the ticket alone, so that the person can press again.

To plug it in: make a ConfirmSite, give its `handle` to FrontHooks.confirm_site and the passkey
manager's `check_records` to FrontHooks.record_checks["passkeys"], and `attach` the FrontServer.
"""

from __future__ import annotations

import contextlib
import html
import re
from collections.abc import Callable, Collection
from types import MappingProxyType

from .front_events import FrontEventLogger
from .front_server import AnswerError, Exchange, FrontServer, Handler
from .front_session_api import PostRefusedError, check_site_post
from .key_routes import KEY_JS
from .passkeys import (
    ChallengeInvalidError,
    PasskeyInvalidError,
    PasskeyManager,
    PasskeyRecordsError,
    TooManyBeginsError,
)
from .refusals import FrontResponse, check_origin, json_response, protective_headers
from .sessions import (
    SESSION_COOKIE,
    TICKET_COOKIE,
    AccessRefusedError,
    SessionStore,
    TicketRecord,
    expire_ticket_cookie,
    extract_single_cookie,
    format_session_cookie,
)

__all__ = ["ConfirmSite"]

_STATIC_RE = re.compile(r"^/static/([a-z][a-z0-9_-]*\.(?:css|js|svg|png))\Z")
_KEY_PATHS = frozenset({"/key", "/key/begin", "/key/finish", "/key/revoke"})
_FINISH_FIELDS = ("ceremony_id", "credential")


class ConfirmSite:
    def __init__(
        self,
        home_origin: str,
        confirm_origin: str,
        *,
        sessions: SessionStore,
        passkeys: PasskeyManager,
        events: FrontEventLogger,
        key_routes_handler: Handler | None = None,
    ) -> None:
        """`key_routes_handler` is KeyRoutes.handle. It gets every request for one of the `/key`
        paths, whatever its method and query, and sets the route id and makes all further checks
        itself."""
        self._home_origin = check_origin(home_origin)
        self._confirm_origin = check_origin(confirm_origin)
        self._sessions = sessions
        self._passkeys = passkeys
        self._events = events
        self._key_routes = key_routes_handler
        self._front: FrontServer | None = None
        self._routes: dict[
            tuple[str, str], tuple[str, Callable[[Exchange, TicketRecord], FrontResponse]]
        ] = {
            ("GET", "/signin"): ("signin_page", self._signin_page),
            ("POST", "/signin/begin"): ("signin_begin", self._signin_begin),
            ("POST", "/signin/finish"): ("signin_finish", self._signin_finish),
            ("POST", "/register/begin"): ("register_begin", self._register_begin),
            ("POST", "/register/finish"): ("register_finish", self._register_finish),
        }

    def attach(self, front: FrontServer) -> None:
        """The server that starts the sessions. It is made after this, as its hooks name this."""
        self._front = front

    async def handle(self, exchange: Exchange) -> FrontResponse | None:
        head = exchange.head
        if head.path in _KEY_PATHS and self._key_routes is not None:
            return await self._key_routes(exchange)
        if (head.method, head.target) in self._routes:
            exchange.route, answer = self._routes[head.method, head.target]
            ticket = self._sessions.check_ticket(
                extract_single_cookie(exchange.headers, TICKET_COOKIE),
                exchange.source,
                exchange.whitelist,
            )
            return self._answer(answer, exchange, ticket)
        static = _STATIC_RE.fullmatch(head.target)
        if head.method == "GET" and static is not None and len(static[1]) <= 64:
            exchange.route = "confirm_static"
            return self._static(exchange, static[1])
        raise AccessRefusedError("wrong_route")

    def _answer(
        self,
        answer: Callable[[Exchange, TicketRecord], FrontResponse],
        exchange: Exchange,
        ticket: TicketRecord,
    ) -> FrontResponse:
        """Runs without a break, so nothing changes between the checks and what follows them."""
        user_id = ticket.user_id
        try:
            return answer(exchange, ticket)
        except PostRefusedError as refusal:
            raise AccessRefusedError(refusal.outcome, user_id) from None
        except TooManyBeginsError:
            self._events.emit(
                "begins_limited", user=user_id, source=exchange.source, route=exchange.route
            )
            raise AnswerError("try_later", "too_many_begins", user_id) from None
        except ChallengeInvalidError:
            raise AnswerError("start_again", "challenge_invalid", user_id) from None
        except PasskeyInvalidError:
            raise AnswerError("start_again", "passkey_invalid", user_id) from None
        except PasskeyRecordsError:
            # The server's own check of the records writes the event.
            raise AnswerError("unavailable", "records_damaged", user_id) from None

    def _post(
        self, exchange: Exchange, ticket: TicketRecord, keys: Collection[str] = ()
    ) -> dict[str, object]:
        return check_site_post(
            exchange.headers, exchange.body, self._confirm_origin, ticket.csrf_token, keys
        )

    def _finish_fields(self, exchange: Exchange, ticket: TicketRecord) -> tuple[object, object]:
        try:
            fields = self._post(exchange, ticket, _FINISH_FIELDS)
        except PostRefusedError as refusal:
            # Its origin and token were right, so it uses the challenge up all the same (3.5).
            if refusal.outcome == "bad_body":
                self._passkeys.discard(ticket.ticket_id)
            raise
        return fields["ceremony_id"], fields["credential"]

    # The routes

    def _signin_page(self, _exchange: Exchange, ticket: TicketRecord) -> FrontResponse:
        page = _PAGE.format(
            csrf=html.escape(ticket.csrf_token), home=html.escape(self._home_origin)
        )
        return _file(page.encode("utf-8"), "text/html; charset=utf-8")

    def _signin_begin(self, exchange: Exchange, ticket: TicketRecord) -> FrontResponse:
        self._post(exchange, ticket)
        options = self._passkeys.begin_authentication(
            ticket.ticket_id, ticket.user_id, "signin", exchange.source
        )
        return json_response(200, options, "confirm")

    def _signin_finish(self, exchange: Exchange, ticket: TicketRecord) -> FrontResponse:
        ceremony_id, credential = self._finish_fields(exchange, ticket)
        self._passkeys.finish_authentication(
            ticket.ticket_id,
            {"signin"},
            ticket.user_id,
            exchange.source,
            ceremony_id,
            credential,
        )
        if self._front is None:
            raise RuntimeError("no server is attached")
        # The session first: if the device can't be recorded, the ticket is still there.
        raw, _session = self._front.start_session(
            ticket.user_id,
            exchange.source,
            replace_cookie=extract_single_cookie(exchange.headers, SESSION_COOKIE),
        )
        self._sessions.consume_ticket(ticket.ticket_id)
        cookies = [
            ("Set-Cookie", format_session_cookie(raw)),
            ("Set-Cookie", expire_ticket_cookie()),
        ]
        return json_response(200, {"next": f"{self._home_origin}/"}, "confirm", extra=cookies)

    def _register_begin(self, exchange: Exchange, ticket: TicketRecord) -> FrontResponse:
        self._post(exchange, ticket)
        name = exchange.whitelist.users[ticket.user_id].name
        options = self._passkeys.begin_registration(
            ticket.ticket_id, ticket.user_id, name, exchange.source
        )
        return json_response(200, options, "confirm")

    def _register_finish(self, exchange: Exchange, ticket: TicketRecord) -> FrontResponse:
        ceremony_id, credential = self._finish_fields(exchange, ticket)
        result = self._passkeys.finish_registration(
            ticket.ticket_id,
            ticket.user_id,
            exchange.source,
            exchange.client.get_extra_info("peername")[0],  # for the owner, never for a log
            ceremony_id,
            credential,
        )
        self._sessions.consume_ticket(ticket.ticket_id)
        expired = [("Set-Cookie", expire_ticket_cookie())]
        return json_response(200, result, "confirm", extra=expired)

    def _static(self, exchange: Exchange, name: str) -> FrontResponse:
        # Open to anyone, but a session used from another device still alerts (section 3.1).
        if self._front is not None:
            with contextlib.suppress(AccessRefusedError):
                self._front.check_signed_in(exchange, touch=name in _FILES)
        if name not in _FILES:
            raise AccessRefusedError("wrong_route")
        content_type, text = _FILES[name]
        return _file(text.encode("utf-8"), content_type)


def _file(body: bytes, content_type: str) -> FrontResponse:
    headers = [("Content-Type", content_type), ("Content-Length", str(len(body)))]
    return FrontResponse(200, [*headers, *protective_headers("confirm")], body)


# --- The page and its files ----------------------------------------------------------------------

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta name="gatehouse_csrf" content="{csrf}">
<link rel="icon" href="/static/icon.svg">
<link rel="stylesheet" href="/static/confirm.css">
<script src="/static/confirm.js" defer></script>
<title>Confirm it’s you - Gatehouse</title>
</head>
<body>
<main>
<section id="choose">
<h1>Confirm it’s you</h1>
<p>You are signing in to Gatehouse. Use your passkey: your fingerprint, face or device PIN.</p>
<p><button type="button" id="use">Use my passkey</button></p>
<h2>First time on this device?</h2>
<p>Set up a passkey. The person who invited you has to approve it before it works.</p>
<p><button type="button" id="setup" class="alt">Set up a passkey on this device</button></p>
</section>
<section id="waiting" hidden>
<h1 id="waiting-title" tabindex="-1">One last check</h1>
<p>Call the person who invited you, or speak to them face to face, and read them this code:</p>
<p id="code"></p>
<p>Once they approve your passkey, sign in again.
The code works until <span id="expires"></span>.</p>
</section>
<p id="status" role="status"></p>
<noscript><p>This page needs JavaScript to reach your passkey.</p></noscript>
<p><a href="{home}/">Home page</a></p>
</main>
</body>
</html>
"""

_CSS = """:root {
  color-scheme: light dark;
  --bg: light-dark(#fff, #0d1f22);
  --ink: light-dark(#11292c, #eaf3f2);
  --line: light-dark(#6b8487, #6b8a8d);
  --act: light-dark(#0f4c52, #ffc93c);
  --act-ink: light-dark(#fff, #11292c);
}
* { box-sizing: border-box; }
body {
  margin: 0;
  background: var(--bg);
  color: var(--ink);
  font: 16px/1.55 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
}
main { max-width: 620px; margin: 0 auto; padding: 36px 20px; }
h1 { font-size: 32px; line-height: 1.1; margin: 0 0 14px; }
h2 { font-size: 21px; margin: 32px 0 6px; }
a { color: inherit; }
button {
  font: inherit;
  font-weight: 650;
  min-height: 46px;
  padding: 9px 18px;
  border: 2px solid var(--act);
  border-radius: 9px;
  background: var(--act);
  color: var(--act-ink);
  cursor: pointer;
}
button.alt { background: transparent; color: var(--ink); border-color: var(--line); }
button:disabled { opacity: 0.6; cursor: default; }
:focus-visible { outline: 3px solid var(--act); outline-offset: 3px; }
[hidden] { display: none; }
#code { font: 700 34px/1.2 ui-monospace, Consolas, monospace; letter-spacing: 0.08em; }
#key { font: 700 17px/1.4 ui-monospace, Consolas, monospace; overflow-wrap: anywhere; }
#status { min-height: 1.55em; font-weight: 650; }
"""

_JS = """"use strict";

const byId = (id) => document.getElementById(id);
const csrf = document.querySelector('meta[name="gatehouse_csrf"]').content;
const buttons = [byId("use"), byId("setup")];

const TEXTS = {
  refused: "This page has run out. Go to the home page and sign in again.",
  try_later: "Too many attempts. Try again later.",
  unavailable: "Gatehouse is unavailable right now.",
  start_again: "That step didn't work. Try again.",
};

class AnswerError extends Error {}

const toBytes = (text) => {
  const binary = atob(text.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(binary, (char) => char.charCodeAt(0));
};

const toText = (buffer) => {
  let binary = "";
  for (const byte of new Uint8Array(buffer)) binary += String.fromCharCode(byte);
  return btoa(binary).replace(/\\+/g, "-").replace(/\\//g, "_").replace(/=+$/, "");
};

const post = async (path, fields) => {
  const reply = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "Gatehouse-CSRF": csrf },
    body: JSON.stringify(fields),
  });
  const answer = await reply.json();
  if (!reply.ok) throw new AnswerError(TEXTS[answer.error] || TEXTS.unavailable);
  return answer;
};

const describe = (credential, response) => ({
  id: credential.id,
  rawId: toText(credential.rawId),
  type: credential.type,
  response,
  clientExtensionResults: {},
});

const usePasskey = async () => {
  const begun = await post("/signin/begin", {});
  const options = begun.public_key;
  const credential = await navigator.credentials.get({
    publicKey: { ...options, challenge: toBytes(options.challenge) },
  });
  const { clientDataJSON, authenticatorData, signature, userHandle } = credential.response;
  const done = await post("/signin/finish", {
    ceremony_id: begun.ceremony_id,
    credential: describe(credential, {
      clientDataJSON: toText(clientDataJSON),
      authenticatorData: toText(authenticatorData),
      signature: toText(signature),
      userHandle: userHandle && userHandle.byteLength ? toText(userHandle) : null,
    }),
  });
  location.replace(done.next);
};

const setUpPasskey = async () => {
  const begun = await post("/register/begin", {});
  const options = begun.public_key;
  const credential = await navigator.credentials.create({
    publicKey: {
      ...options,
      challenge: toBytes(options.challenge),
      user: { ...options.user, id: toBytes(options.user.id) },
    },
  });
  const { clientDataJSON, attestationObject } = credential.response;
  const done = await post("/register/finish", {
    ceremony_id: begun.ceremony_id,
    credential: describe(credential, {
      clientDataJSON: toText(clientDataJSON),
      attestationObject: toText(attestationObject),
    }),
  });
  byId("code").textContent = done.code;
  byId("expires").textContent = new Date(done.expires).toLocaleString();
  byId("choose").hidden = true;
  byId("waiting").hidden = false;
  byId("waiting-title").focus();
};

const onPress = (step) => async () => {
  for (const button of buttons) button.disabled = true;
  byId("status").textContent = "Follow the steps on your device.";
  try {
    await step();
    byId("status").textContent = "";
  } catch (error) {
    byId("status").textContent =
      error instanceof AnswerError ? error.message : "The passkey wasn't used. Try again.";
  } finally {
    for (const button of buttons) button.disabled = false;
  }
};

if (window.PublicKeyCredential) {
  byId("use").addEventListener("click", onPress(usePasskey));
  byId("setup").addEventListener("click", onPress(setUpPasskey));
} else {
  for (const button of buttons) button.disabled = true;
  byId("status").textContent = "This browser can't use passkeys. Try another one.";
}
"""

_ICON = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="6" fill="#0f4c52"/>'
    '<path fill="#ffc93c" d="M8 27V15a8 8 0 0 1 16 0v12z"/></svg>'
)

_FILES = MappingProxyType(
    {
        "confirm.js": ("text/javascript; charset=utf-8", _JS),
        "key.js": ("text/javascript; charset=utf-8", KEY_JS),
        "confirm.css": ("text/css; charset=utf-8", _CSS),
        "icon.svg": ("image/svg+xml", _ICON),
    }
)
