"""The person's own SPM key: its state on the home site, and the pages of the confirm site that
make, renew, replace and revoke it (CONTRACT.md sections 3.3, 3.4 and 5.4 to 5.7).

`home` never sees any of this. Making, renewing and replacing take a passkey each time (GH-R30).

To plug it in: make a KeyRoutes, give its `home_routes` to FrontHooks, its `handle` to ConfirmSite
as `key_routes_handler`, and the KeyStore to FrontServer as `keys`. Then `attach` the FrontServer.
"""

from __future__ import annotations

import html
import re
from collections.abc import Callable, Collection, Mapping
from types import MappingProxyType

from .front_events import FrontEventLogger
from .front_server import AnswerError, Exchange, FrontServer, Handler, has_keyed_service
from .front_session_api import PostRefusedError, check_site_post
from .passkeys import (
    ChallengeInvalidError,
    PasskeyInvalidError,
    PasskeyManager,
    PasskeyRecordsError,
    TooManyBeginsError,
)
from .refusals import FrontResponse, check_origin, json_response, protective_headers
from .sessions import AccessRefusedError, SessionRecord
from .spm_keys import KeyConflictError, KeyRecord, KeyStore

__all__ = ["KEY_JS", "KeyRoutes"]

_PAGE_RE = re.compile(r"^/key\?action=(issue|renew|replace|revoke)\Z")
_PASSKEY_ACTIONS = frozenset({"issue", "renew", "replace"})
_FINISH_FIELDS = ("ceremony_id", "credential")


class KeyRoutes:
    def __init__(
        self,
        home_origin: str,
        confirm_origin: str,
        *,
        keys: KeyStore,
        passkeys: PasskeyManager,
        events: FrontEventLogger,
    ) -> None:
        self._home_origin = check_origin(home_origin)
        self._confirm_origin = check_origin(confirm_origin)
        self._keys = keys
        self._passkeys = passkeys
        self._events = events
        self._front: FrontServer | None = None
        self._posts: dict[
            tuple[str, str], tuple[str, Callable[[Exchange, SessionRecord], FrontResponse]]
        ] = {
            ("POST", "/key/begin"): ("key_begin", self._key_begin),
            ("POST", "/key/finish"): ("key_finish", self._key_finish),
            ("POST", "/key/revoke"): ("key_revoke", self._key_revoke),
        }

    @property
    def home_routes(self) -> Mapping[tuple[str, str], tuple[str, Handler]]:
        """For FrontHooks.home_routes."""
        return MappingProxyType({("GET", "/api/key"): ("api_key", self.api_key)})

    def attach(self, front: FrontServer) -> None:
        """The server that knows the sessions. It is made after this, as its hooks name this."""
        self._front = front

    async def api_key(self, exchange: Exchange) -> FrontResponse:
        """`GET /api/key` on the home site."""
        session = self._signed_in(exchange)
        self._server.check_signed_in(exchange)  # accepted, so it counts as use
        state, record = self._keys.state(session.user_id)
        fields = {
            "state": state,
            "last_four": record.last_four if record else None,
            "expires": record.expires_at if record else None,
            "last_used_day": record.last_used_day if record else None,
        }
        return json_response(200, fields, "home")

    async def handle(self, exchange: Exchange) -> FrontResponse:
        """Every request for one of the `/key` paths of the confirm site."""
        head = exchange.head
        page = _PAGE_RE.fullmatch(head.target) if head.method == "GET" else None
        if page is not None:
            exchange.route = "key_page"
            session = self._signed_in(exchange)
            return self._answer(
                lambda *args: self._key_page(*args, page[1]), exchange, session
            )
        if (head.method, head.target) not in self._posts:
            raise AccessRefusedError("wrong_route")
        exchange.route, answer = self._posts[head.method, head.target]
        return self._answer(answer, exchange, self._signed_in(exchange))

    # The checks

    @property
    def _server(self) -> FrontServer:
        if self._front is None:
            raise RuntimeError("no server is attached")
        return self._front

    def _signed_in(self, exchange: Exchange) -> SessionRecord:
        """The contract's words "signed in" and "+ key service". Not use of the session yet."""
        session = self._server.check_signed_in(exchange, touch=False)
        if not has_keyed_service(exchange.whitelist, session.user_id):
            raise AccessRefusedError("no_service", session.user_id)
        return session

    def _answer(
        self,
        answer: Callable[[Exchange, SessionRecord], FrontResponse],
        exchange: Exchange,
        session: SessionRecord,
    ) -> FrontResponse:
        """Runs without a break, so nothing changes between the checks and what follows them.

        A KeyRecordsError is the server's to answer.
        """
        user_id = session.user_id
        try:
            return answer(exchange, session)
        except PostRefusedError as refusal:
            raise AccessRefusedError(refusal.outcome, user_id) from None
        except KeyConflictError:
            raise AnswerError("conflict", "wrong_key_state", user_id) from None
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
            raise AnswerError("unavailable", "records_damaged", user_id) from None

    def _post(
        self, exchange: Exchange, session: SessionRecord, names: Collection[str] = ()
    ) -> dict[str, object]:
        fields = check_site_post(
            exchange.headers,
            exchange.body,
            self._confirm_origin,
            session.confirm_csrf_token,
            names,
        )
        self._server.check_signed_in(exchange)  # accepted, so it counts as use
        return fields

    # The routes

    def _key_page(
        self, exchange: Exchange, session: SessionRecord, action: str
    ) -> FrontResponse:
        self._server.check_signed_in(exchange)
        self._keys.require(session.user_id, action)
        title, text, button = _TEXTS[action]
        page = _PAGE.format(
            csrf=html.escape(session.confirm_csrf_token),
            home=html.escape(self._home_origin),
            action=action,
            title=title,
            text=text,
            notice=_NOTICE if action == "issue" else "",
            button=button,
        )
        body = page.encode("utf-8")
        headers = [
            ("Content-Type", "text/html; charset=utf-8"),
            ("Content-Length", str(len(body))),
            *protective_headers("confirm"),
        ]
        return FrontResponse(200, headers, body)

    def _key_begin(self, exchange: Exchange, session: SessionRecord) -> FrontResponse:
        action = self._post(exchange, session, ("action",))["action"]
        if not isinstance(action, str) or action not in _PASSKEY_ACTIONS:
            raise PostRefusedError("bad_body")
        # This also checks the limit, which comes before the state of the key (3.4).
        options = self._passkeys.begin_authentication(
            session.session_id, session.user_id, action, exchange.source
        )
        try:
            self._keys.require(session.user_id, action)
        except BaseException:
            self._passkeys.discard(session.session_id)
            raise
        return json_response(200, options, "confirm")

    def _key_finish(self, exchange: Exchange, session: SessionRecord) -> FrontResponse:
        try:
            fields = self._post(exchange, session, _FINISH_FIELDS)
        except PostRefusedError as refusal:
            # Its origin and token were right, so it uses the challenge up all the same (3.5).
            if refusal.outcome == "bad_body":
                self._passkeys.discard(session.session_id)
            raise
        user_id, source = session.user_id, exchange.source
        action = self._passkeys.finish_authentication(
            session.session_id,
            _PASSKEY_ACTIONS,
            user_id,
            source,
            fields["ceremony_id"],
            fields["credential"],
        )
        # Each of these checks the state of the key again.
        if action == "renew":
            return self._active(self._keys.renew(user_id, source))
        if action == "issue":
            raw, record = self._keys.issue(user_id, source)
        else:
            raw, record, old_key_id = self._keys.replace(user_id, source)
            self._server.open_replies.cut([old_key_id])
        return self._active(record, {"key": raw})

    @staticmethod
    def _active(
        record: KeyRecord, extra: Mapping[str, str] = MappingProxyType({})
    ) -> FrontResponse:
        fields = {"state": "active", "last_four": record.last_four, "expires": record.expires_at}
        return json_response(200, {**fields, **extra}, "confirm")

    def _key_revoke(self, exchange: Exchange, session: SessionRecord) -> FrontResponse:
        self._post(exchange, session)
        old_key_id = self._keys.revoke(session.user_id, exchange.source)
        self._server.open_replies.cut([old_key_id])
        return json_response(200, {"state": "none"}, "confirm")


# --- The page and its script ---------------------------------------------------------------------

# Title, what will happen, and the button. Fixed text, already HTML.
_TEXTS = MappingProxyType(
    {
        "issue": (
            "Create your SPM key",
            "This makes a key that lets your own apps chat through your SPM for 30 days. The key "
            "is shown once, on this page. You confirm with your passkey.",
            "Create my key",
        ),
        "renew": (
            "Renew your SPM key",
            "Your key stays the same and works for another 30 days from now. Your apps need no "
            "change. You confirm with your passkey.",
            "Renew my key",
        ),
        "replace": (
            "Replace your SPM key",
            "This makes a new key and stops the old one at once. A reply still arriving on the "
            "old key ends, and every app that uses it needs the new one. The new key is shown "
            "once, on this page. Your stories and memories stay as they are. You confirm with "
            "your passkey.",
            "Replace my key",
        ),
        "revoke": (
            "Revoke your SPM key",
            "This stops your key at once. A reply still arriving on it ends, and your apps can’t "
            "use SPM until you create a new key. Your stories and memories stay as they are.",
            "Revoke my key",
        ),
    }
)

# GH-R12.
_NOTICE = (
    '<p id="notice"><strong>This is an alpha.</strong> Chats are logged and may be read for '
    "development, and they may be wiped.</p>\n"
)

_PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width">
<meta name="gatehouse_csrf" content="{csrf}">
<link rel="icon" href="/static/icon.svg">
<link rel="stylesheet" href="/static/confirm.css">
<script src="/static/key.js" defer></script>
<title>{title} - Gatehouse</title>
</head>
<body>
<main>
<section id="ask">
<h1>{title}</h1>
<p>{text}</p>
{notice}<p><button type="button" id="act" data-action="{action}">{button}</button></p>
</section>
<section id="done" hidden>
<h1 id="done-title" tabindex="-1">Done</h1>
<div id="new-key" hidden>
<p>This is your new key. Copy it now: it is never shown again.</p>
<p><code id="key"></code></p>
<p><button type="button" id="copy">Copy the key</button></p>
</div>
<p id="result"></p>
</section>
<p id="status" role="status"></p>
<noscript><p>This page needs JavaScript.</p></noscript>
<p><a href="{home}/">Home page</a></p>
</main>
</body>
</html>
"""

KEY_JS = """"use strict";

const byId = (id) => document.getElementById(id);
const csrf = document.querySelector('meta[name="gatehouse_csrf"]').content;
const button = byId("act");
const action = button.dataset.action;

const TEXTS = {
  refused: "This page has run out. Go to the home page and sign in again.",
  try_later: "Too many attempts. Try again later.",
  unavailable: "Gatehouse is unavailable right now.",
  start_again: "That step didn't work. Try again.",
  conflict: "Your key has changed. Go back to the home page.",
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

const withPasskey = async () => {
  const begun = await post("/key/begin", { action });
  const options = begun.public_key;
  byId("status").textContent = "Follow the steps on your device.";
  const credential = await navigator.credentials.get({
    publicKey: { ...options, challenge: toBytes(options.challenge) },
  });
  const { clientDataJSON, authenticatorData, signature, userHandle } = credential.response;
  return post("/key/finish", {
    ceremony_id: begun.ceremony_id,
    credential: {
      id: credential.id,
      rawId: toText(credential.rawId),
      type: credential.type,
      response: {
        clientDataJSON: toText(clientDataJSON),
        authenticatorData: toText(authenticatorData),
        signature: toText(signature),
        userHandle: userHandle && userHandle.byteLength ? toText(userHandle) : null,
      },
      clientExtensionResults: {},
    },
  });
};

const show = (done) => {
  if (done.key) {
    byId("key").textContent = done.key;
    byId("new-key").hidden = false;
  }
  byId("result").textContent =
    done.state === "active"
      ? `Your key works until ${new Date(done.expires).toLocaleString()}.`
      : "Your key no longer works.";
  byId("ask").hidden = true;
  byId("done").hidden = false;
  byId("done-title").focus();
};

button.addEventListener("click", async () => {
  button.disabled = true;
  byId("status").textContent = "One moment.";
  try {
    show(await (action === "revoke" ? post("/key/revoke", {}) : withPasskey()));
    byId("status").textContent = "";
  } catch (error) {
    byId("status").textContent =
      error instanceof AnswerError ? error.message : "That didn't work. Try again.";
  } finally {
    button.disabled = false;
  }
});

byId("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(byId("key").textContent);
    byId("status").textContent = "Copied.";
  } catch {
    byId("status").textContent = "Select the key and copy it by hand.";
  }
});

if (action !== "revoke" && !window.PublicKeyCredential) {
  button.disabled = true;
  byId("status").textContent = "This browser can't use passkeys. Try another one.";
}
"""
