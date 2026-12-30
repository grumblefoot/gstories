# Gatehouse contract between `home` and `front`
Version 1.1, 2026-12-29. **Frozen by the owner 2026-12-30** after cross-family review (Claude, slice 9 R1–R3, `VERDICT: LGTM`). `SPEC.md` governs; this file fills it in. "MUST" marks what a program has to do. Sample messages are in `contract/examples.json`. There, headers are lists of name and value, bodies are exact strings, `route` is a route id, and the protective headers (4.4) and `Connection: close` are left out.

| Word | Meaning |
|---|---|
| `home` | Checks people with Google, serves the home page. Has internet access, so it is the part most likely to be taken over |
| `front` | The only program the network can reach. Holds sessions, passkeys and SPM keys, serves the confirm site, sends each request to the right place. No internet |
| home site, confirm site | The two web origins `front` serves. In the MVP: one host name, two ports. Each program has both origins in its configuration |
| API port, proxied port | The service ports `front` serves for the `keyed_api` and `proxied` kinds of service |
| device | One client address, as `front` sees it on the connection. Never taken from a header |
| listed | Has an entry in the whitelist as it is now |
| random token | 32 random bytes as base64url without padding: `^[A-Za-z0-9_-]{43}$` |
| UTC time | `YYYY-MM-DDThh:mm:ssZ` |
| window | "n in m minutes" always means the m minutes up to now |
## 1. Purpose and trust
**The rule:** `front` doesn't believe `home` about who is present. `home` can say one thing only: "Google verified this person in this browser request". That lets the browser try that person's passkey, or offer a new passkey for the owner to approve. Nothing more.

| Who | Believes | About |
|---|---|---|
| `front` | nobody | who is present: only a valid ticket, session, passkey answer or key that it checked itself |
| `front` | `home` | that Google verified a person, for a ticket only |
| `front` | the owner's files | the whitelist and the approved passkeys |
| `home` | `front` | the `source` and `user` in `Gatehouse-Context` |
| `home` | Google | the ID token, after every check in GH-R2 |
| either | the browser | nothing until checked. All of it is hostile text (GH-R28) |
## 2. The channel
### 2.1 Transport
- One Unix socket, path from configuration. `home` listens, `front` connects. `home` has no way to start a message.
- HTTP/1.1, one request per connection. Both sides send `Connection: close`. A request has no body.
- `front` waits 30 seconds for the whole reply and reads 1 MiB of body at most.
- Each side MUST read the other's account from the socket (`SO_PEERCRED`) and refuse any but the configured one. `home` closes the connection unread and writes `channel_client_refused`. `front` sends nothing, writes `channel_server_refused`, and treats it as no answer (`home_down`).
- `home` MUST create the socket itself. With a socket made by another process, `SO_PEERCRED` shows that process.
### 2.2 From `front` to `home`
`front` builds a new request. It holds only:

| Part | Value |
|---|---|
| Method, path | As matched in section 3.2 |
| Query | On `/auth/callback` only: unchanged, at most 4096 bytes, characters 0x21 to 0x7E |
| `Host`, `Connection` | The home site's, already checked; `close` |
| `Cookie` | On `/auth/start` and `/auth/callback` only: `__Host-gh_attempt=<value>`, if the browser sent exactly one and it is a random token. Otherwise no `Cookie` header |
| `Gatehouse-Context` | base64url without padding of a JSON object with exactly two fields, `source` and `user` |
| its field `source` | `^[0-9a-f]{64}$`: HMAC-SHA-256 of the device address under the source key |
| its field `user` | The internal user id if the request has a valid session, otherwise `null` |
- No other header or cookie from the browser reaches `home`. A `Gatehouse-*` header from a browser is dropped.
- The source key is random and made once, at installation. Only `front` can read it. It is stored with the list of known devices and stays the same across restarts. If either is missing or damaged, `front` never makes a new one: 2.5 applies.
- `front` MUST listen on one address family only, so that a device has one address.
- `home` MUST refuse a request without exactly one well-formed `Gatehouse-Context`, or for a route not in 3.2, with 400 and an empty body. `/internal/health` is the exception: it has no context.
- `home` MUST build addresses from its configuration, never from `Host`.
### 2.3 From `home` to `front`
This table is everything `front` accepts.

| Route | Reply accepted | The browser gets | What a taken-over `home` could do with it | What stops it |
|---|---|---|---|---|
| `/` | 200 with a body | The body | Show a false page | It stays on the home site: no passkey use there, and the confirm site refuses its origin |
| `/static/<name>` | 200 with a body | The body | Run its own script on the home site | As above. The script can end that person's sessions (section 10) |
| `/api/me` | 200 with a body | The body | Show false services or links | `front` decides from its own copy of the whitelist who reaches what |
| `/static/<name>`, `/api/me` | 404, empty body: unknown name, or person no longer listed | `refused` (`home_not_found`) | Break its own page | Nothing to gain |
| `/auth/start` | 303, one `Location`, at most one `Set-Cookie`, empty body | The same redirect and cookie | Start a sign-in of its own choosing | `Location` is parsed in full (`client_id`, `redirect_uri`, `scope`, path and parameters); the result is a ticket at most |
| `/auth/start` | 429, empty body | `try_later` (`too_many_starts`) | Stop sign-in | Accepted (section 10) |
| `/auth/callback` | 200, one `Gatehouse-Verified: <user id>`, empty body | `front`'s 303 to the confirm site | Claim that Google verified a listed person | A ticket starts no session. It takes the person's own passkey, or the owner's approval of a new one |
| `/auth/callback` | 403, empty body: no, for any reason | `refused` (`home_refused`) | Stop sign-in | Accepted (section 10) |
| `/internal/health` (route id `internal_health`) | 200 with body exactly `{"ok":true}`, or 503 with an empty body | Never reaches a browser | Say it is well when it isn't | `front` checks its own files itself |
- `home` MUST send 403 on `/auth/callback` for every failure, a failed token exchange or key fetch at Google included.
- Every reply has exactly one `Content-Length`, of plain digits, and no `Transfer-Encoding`. `home` MUST NOT compress.
- A 200 with a body has exactly one `Content-Type`: `text/html; charset=utf-8` for `/`; `application/json` for `/api/me` and `/internal/health`; for static files, the type matching the extension: `text/css; charset=utf-8` (`.css`), `text/javascript; charset=utf-8` (`.js`), `image/svg+xml` (`.svg`) or `image/png` (`.png`).
- `Location` begins with the provider prefix in `front`'s configuration (`https://accounts.google.com/`, final slash included), is at most 4096 characters (each 0x21 to 0x7E), and has no fragment. A configured prefix without a slash after the host is invalid, and `front` MUST NOT start with it. `front` parses `Location` and requires: scheme and host `https://accounts.google.com`, path exactly `/o/oauth2/v2/auth`, and exactly these nine query parameters (each once, plain ASCII parameter names, in any order): `response_type=code`, `client_id` equal to `front`'s configured `google_client_id`, `redirect_uri` equal to `<home origin>/auth/callback`, `scope` equal to `openid email profile`, `state`, `nonce` and `code_challenge` (each a random token, `^[A-Za-z0-9_-]{43}$`), `code_challenge_method=S256`, and `prompt=select_account`. Anything else is `home_reply_invalid`.
- `Set-Cookie` is exactly this string, with nothing added, left out or reordered. `<value>` is a random token and `<n>` is 1 to 600 in plain digits without a leading zero: `__Host-gh_attempt=<value>; Path=/; Max-Age=<n>; Secure; HttpOnly; SameSite=Lax`
- `Gatehouse-Verified` is one user id (`^u_[a-z0-9]{8}$`). `home` MUST send it only after every check in GH-R2 and GH-R3 has passed and the Google id is recorded.
- **Anything else fails the whole reply.** That includes: any other status, 1xx included; a `Location`, `Set-Cookie` or `Gatehouse-*` header where the table has none, or one that breaks its rule; a required header missing or repeated; a `Content-Length` that differs from the body bytes `front` actually read; a body where the table says empty; a body over 1 MiB; malformed HTTP. Nothing of it reaches the browser. `front` writes `home_reply_invalid` and answers `unavailable` (`bad_home_reply`).
- From an accepted reply `front` keeps the body, `Content-Type`, and the `Location` and `Set-Cookie` of `/auth/start`. It sends the `Content-Length` it counted itself. `Connection` is optional in `home`'s reply and dropped by `front`, as is every other remaining header, and `front` adds its own headers (4.4) and `Connection: close`.
### 2.4 What `front` does with `Gatehouse-Verified`
1. Reads the whitelist. If the user isn't listed, the browser gets `refused` (`not_listed`).
2. Makes a ticket for that user and this device.
3. Answers 303, empty body, `Location: <confirm origin>/signin`, with the ticket cookie.

On every answer to `GET /auth/callback`, refusals included, `front` expires the attempt cookie.
### 2.5 Health, and when something is missing
- `front` sends `GET /internal/health` every 5 seconds and gives up on each after 5 seconds. The only good answer is 200 with the body `{"ok":true}`. `home` MUST give it only while its whitelist and its record of Google ids load, and otherwise answers 503 with an empty body and writes `home_records_unavailable` when this begins.
- With no good answer in the last 10 seconds, and before the first one, `front` answers `unavailable` on every port (`home_down`).
- The same applies if `front` finds the whitelist, the approved or waiting passkeys, the key records or the device records (source key and known devices) missing or damaged (`records_damaged`).
- Installation makes the empty records and the source key. A running program MUST NOT.
- Replies already open go on while only `home` is down. If the whitelist can't be read, all open replies end within one minute; if the key records can't be read, open API replies end within one minute.
- After a restart of `front`, sessions, tickets, challenges and counts are gone. Keys, known devices, waiting and approved passkeys remain. After a restart of `home`, unfinished attempts and counts are gone; Google ids remain.
### 2.6 The service ports
`home` plays no part in these.

| | API port | Proxied port |
|---|---|---|
| Removed from the request | `Authorization`, all cookies, `Gatehouse-*` | Cookies named `__Host-gh_…`, `Authorization`, `Remote-User`, `Gatehouse-*` |
| Added | `X-SPM-User: <user id>`, replacing any sent | nothing |
| Sent to | The SPM of the key's person | The instance of the session's person |
| Removed from the reply | Any `Set-Cookie` for a name beginning `__Host-gh_`; any `Gatehouse-*` header | the same |

As `stfront` does, `front` also removes `X-Forwarded-For`, `X-Real-IP`, `Forwarded` and the hop-by-hop headers from requests on both ports (not from replies, where `Transfer-Encoding` passes through for streaming, and `front` sets `Connection: close`). The matched path is forwarded unchanged. Exactly the declared body is forwarded. Replies stream as they arrive. An instance that can't be reached within 10 seconds gives `unavailable` (`service_down`); a reply silent for 600 seconds is cut.
## 3. Routes
### 3.1 Checks on every request, in this order
1. Framing, below: `refused` (`bad_framing`). If the source key (2.2) can't be read, `front` instead answers `unavailable` (`records_damaged`) without writing `request_refused` (closing unparseable connections).
2. Nothing is missing (2.5): `unavailable`.
3. Home and confirm site only: `Host` is that site's own. Otherwise `refused` (`wrong_host`).
4. Route: raw path, method and query match a row in this section exactly. Otherwise `refused` (`wrong_route`).
5. The route's own checks, in the order given with it.

Framing (GH-R15, S3-R20) applies on every port. One request per connection. Refused are: any `Transfer-Encoding` or `Expect`; more than one `Content-Length`, `Content-Type` or `Host`, or no `Host`; a `Content-Length` that isn't 1 to 10 plain digits or is over the limit; a body on `GET` or `HEAD`; folded or malformed header lines, bare CR or LF; control characters in the request line or a header value; bytes beyond the declared body; `multipart/*`; a version other than HTTP/1.0 or 1.1. The head is at most 65536 bytes and arrives within 15 seconds; a body never pauses for more than 30 seconds; on the home and confirm site ports, head and body together MUST finish within 30 seconds. A stalled one is closed. A body is at most 65536 bytes on the two sites and 32 MiB on the service ports. At most 64 connections are open per port, and at most 8 per source address (configurable, with one configurable exempt source address for step 9c), and any more are closed.
- On the two sites and the API port, paths match without decoding: an escape, a backslash, a dot segment, a doubled slash, a final slash on a path longer than `/`, or another case doesn't match.
- On the two sites, only `/auth/callback` and `/key` may have a query (a bare `?` counts as one); the API port allows none; the proxied port follows its allowlist (3.7). `HEAD` and `OPTIONS` are never routes.
- `/internal/health` from a browser is a wrong path like any other.
- `<name>` in `/static/<name>` matches `^[a-z][a-z0-9_-]*\.(css|js|svg|png)$` and is at most 64 characters.

**Who may call,** as used below. `front` checks this before `home` hears of the request.

| Word | Checks, in this order | On failure, always `refused` |
|---|---|---|
| anyone | none. A valid session sets `user` in the context; a bad one gives `null`. One from another device also writes `session_wrong_device` | |
| ticket | exactly one ticket cookie naming a live ticket; same device; person listed | `no_ticket`; `ticket_other_device`; `not_listed` |
| signed in | exactly one session cookie naming a live session; same device; person listed | `no_session`; `session_other_device`; `not_listed` |
| + key service | also: the person's entry has a `keyed_api` service | `no_service` |
- **Every `POST` on the two sites** then has these checks, in this order: `Origin` is the origin of the site it was sent to (`wrong_origin`); exactly one `Gatehouse-CSRF` header with the right request token, 4.2 (`wrong_token`); body (`bad_body`). A failure of any is `refused`. The body MUST be `Content-Type: application/json` and one JSON object with exactly the fields named, or `{}` where none are. Pages MUST send it with `fetch` in its default `cors` mode. With `Referrer-Policy: no-referrer`, a form or another mode sends `Origin: null` and is refused.
- **Every route can answer `refused` and `unavailable`.** The tables name further refusals only.
### 3.2 Home site, answered by `home`
| Route id | Method and path | Who | `front` also checks | `home` replies (2.3) | Further refusals |
|---|---|---|---|---|---|
| `home_page` | `GET /` | anyone | | The page, the same for everybody. `home` MUST NOT vary it by `user` | |
| `home_static` | `GET /static/<name>` | anyone | | A fixed file | |
| `auth_start` | `GET /auth/start` | anyone | `Sec-Fetch-Mode` is `navigate` and `Sec-Fetch-Site` is `none` or `same-origin` (`wrong_fetch`); the device limit (4.5) | Redirect to Google | `try_later` |
| `auth_callback` | `GET /auth/callback?<query>` | anyone | the query has 1 to 4096 bytes, each 0x21 to 0x7E (`wrong_route`); the device limit (4.5) | Verified or 403 | |
| `api_me` | `GET /api/me` | signed in | | JSON below | |

`/api/me` body: `name` (string, from the whitelist) and `services`, a list in the order of the person's entry. Each has `id`, `name`, `kind` and `url`, as in section 8. `home` MUST look the person up by the context's `user`.

The home page MUST:
- ask `/api/me` whether to show sign-in or home. The browser withholds the session cookie when someone arrives from another site;
- always show the notice in GH-R12, whether or not the person is signed in or has a key;
- only link to `<confirm origin>/key?action=<action>`, never carry out a key action;
- name its icon under `/static/`, as MUST the confirm pages. Otherwise browsers ask for `/favicon.ico`, which counts as a refusal.
### 3.3 Home site, answered by `front`
| Route id | Method and path | Who | Request fields | Reply, 200 `application/json` | Further refusals |
|---|---|---|---|---|---|
| `api_session` | `GET /api/session` | signed in | | `csrf`: the session's home-site request token (never the confirm-site token) | |
| `api_key` | `GET /api/key` | signed in + key service | | `state`, `last_four`, `expires`, `last_used_day` (below) | |
| `api_session_end` | `POST /api/session/end` | signed in | none, `{}` | `{"ok":true}`; session cookie expired | |
| `api_session_end_all` | `POST /api/session/end-all` | signed in | none, `{}` | `{"ok":true}`; session cookie expired. The person's key keeps working | |

Key fields: `state` is `none`, `active` or `expired`, and a revoked key counts as `none`. `last_four` is the key's last four characters, `^[A-Za-z0-9_-]{4}$`. `expires` is a UTC time. `last_used_day` is `YYYY-MM-DD` in UTC, or `null` if never used. With `none` the other three are `null`.
### 3.4 Confirm site
All answered by `front` alone. `home` never sees its requests, passkeys, codes or keys.

| Route id | Method and path | Who | Request fields | Reply (200) | Further refusals |
|---|---|---|---|---|---|
| `signin_page` | `GET /signin` | ticket | | Page: use my passkey, or set up a passkey on this device. Carries the ticket's request token | |
| `signin_begin` | `POST /signin/begin` | ticket | none, `{}` | `ceremony_id`, `public_key` (request options) | `try_later` |
| `signin_finish` | `POST /signin/finish` | ticket | `ceremony_id`, `credential` | `next`: `<home origin>/`. Session cookie set, ticket cookie expired | `start_again` |
| `register_begin` | `POST /register/begin` | ticket | none, `{}` | `ceremony_id`, `public_key` (creation options) | `try_later` |
| `register_finish` | `POST /register/finish` | ticket | `ceremony_id`, `credential` | `code`: `^[0-9]{6}$`; `expires`: UTC time. Ticket cookie expired | `start_again` |
| `key_page` | `GET /key?action=<action>` | signed in + key service | `action`: `issue`, `renew`, `replace` or `revoke`; the query has nothing else (`wrong_route`) | Page saying in words what the action will do. `issue` also shows the GH-R12 notice. Carries the session's confirm-site request token | `conflict` |
| `key_begin` | `POST /key/begin` | signed in + key service | `action`: `issue`, `renew` or `replace` | `ceremony_id`, `public_key` (request options) | `try_later`, `conflict` |
| `key_finish` | `POST /key/finish` | signed in + key service | `ceremony_id`, `credential` | `state` (`active`), `last_four`, `expires`; for `issue` and `replace` also `key`, this once only | `start_again`, `conflict` |
| `key_revoke` | `POST /key/revoke` | signed in + key service | none, `{}` | `state`: `none` | `conflict` |
| `confirm_static` | `GET /static/<name>` | anyone | | `front`'s own fixed file, types as in 2.3 | |
- After the checks in 3.1, a begin checks the limit of 20 (4.5, `too_many_begins`), then the key state. A finish checks the challenge, then the passkey, then the key state. `/key` and `/key/revoke` check the key state.
- Key states: `issue` needs `none` or `expired`; `renew` and `replace` need `active`; `revoke` needs `active` or `expired`. Otherwise `conflict` (`wrong_key_state`).
- A page carries its token in `<meta name="gatehouse_csrf" content="<token>">`.
- Opening a page changes nothing. Each step needs a press. What a finish does is the action recorded at its begin.
- `/signin/finish` also ends the session named by this request's session cookie, if any.
### 3.5 Passkey messages
`ceremony_id` is a random token. `public_key` and `credential` use the WebAuthn Level 3 JSON forms, with their standard names.

| Message | Standard form | Values |
|---|---|---|
| Request options | `PublicKeyCredentialRequestOptionsJSON` | `challenge` (random token), `rpId`, `timeout` 120000, `userVerification` `required`, `allowCredentials` `[]` |
| Creation options | `PublicKeyCredentialCreationOptionsJSON` | `rp` (`id`, `name` `Gatehouse`); `user` (`id` a new random token each time, `name` and `displayName` the whitelist `name`); `challenge`; `pubKeyCredParams` with type `public-key` and `alg` -7 (ES256), -8 (EdDSA), -257 (RS256); `timeout` 120000; `excludeCredentials` `[]`; `authenticatorSelection` (`residentKey` `required`, `requireResidentKey` `true`, `userVerification` `required`); `attestation` `none` |
| Sign-in or key answer | `AuthenticationResponseJSON` | used: `id`, `rawId`, `type`, `response.clientDataJSON`, `response.authenticatorData`, `response.signature`, `response.userHandle` |
| New passkey | `RegistrationResponseJSON` | used: `id`, `rawId`, `type`, `response.clientDataJSON`, `response.attestationObject` |
- Both lists are empty on purpose. The reply is the same for a person with and without passkeys, so a false claim from `home` learns nothing. A new `user.id` each time keeps a new passkey from overwriting an approved one on the same device.
- Passkeys on the device, on a phone, and on a USB or NFC security key are accepted. Options MUST NOT ask for one kind.
- Inside `credential` and `credential.response`, other standard fields may be present and are ignored. The binary fields (`id`, `rawId`, `clientDataJSON`, `authenticatorData`, `signature`, `userHandle` when non-null, `attestationObject`) are base64url without padding.

**The challenge.** For each begin `front` makes a random 32-byte challenge and a `ceremony_id`, and records the user, the action (`signin`, `register`, `issue`, `renew`, `replace`), the ticket or session, the device, the time, and for `register` the generated `user.id`. The finish MUST match all of them and arrive within 120 seconds. Each ticket or session has one open challenge at most; a new begin replaces it. Any finish that passes the ticket or session, `Origin` and token checks uses the challenge up, even if it then fails. A failure is `start_again` (`challenge_invalid`). The ticket stays, so the person can press again.

**Checks on the answer.** Any failure is `start_again` (`passkey_invalid`).

| Check | Sign-in and key actions | New passkey |
|---|---|---|
| `type` in the client data | `webauthn.get` | `webauthn.create` |
| `challenge` | the recorded one | the recorded one |
| `origin` | exactly the confirm site's | exactly the confirm site's |
| `crossOrigin`, `topOrigin` | `false` or absent; absent | the same |
| Relying-party id hash | of the id in `front`'s configuration (the shared host name) | the same |
| Flags | user present and user verified | those two, and credential data attached |
| Credential | `type` is `public-key`; `id` equals `rawId` and is one of this user's approved passkeys, read afresh | `type` is `public-key`; `id` equals `rawId` and the attached id, at most 1023 bytes, held by nobody yet |
| `userHandle` | if present and not `null`, the `user.id` stored with the passkey | |
| Key and signature | signature valid under the stored key | algorithm is one of the three; key well formed. The attestation is ignored |
- The signature counter isn't checked: `front` can't write the approved records, and synced passkeys send 0.
- **A new passkey waits for the owner.** `front` stores it as waiting, with its generated `user.id`, the device address it came from and the code, and writes `passkey_waiting`. The code is six random digits, not calculated from the passkey. A person has one waiting passkey at most: a new one replaces it and gets a new code. It lapses after 24 hours. Registering is allowed at any number of approved passkeys; the limit of five is checked when the owner approves.
- **Approval** is the owner's tool's work, outside this contract. The tool shows the code and the device, and the owner approves only if both are right. It writes the approved records. `front` can read them, can't write them, and reads them afresh at each begin and finish. Nothing else turns a waiting passkey into an approved one.
### 3.6 SPM keys
- A key is `gst_` and 43 base64url characters (32 random bytes), made by `front`. One per person.
- `front` stores its SHA-256 hash, last four characters, times (made, expires, last used) and `key_id`. Never the key.
- `key_id` matches `^k_[a-z0-9]{8}$`, is random and isn't secret. It is the only form of a key that appears in events.
- A key is valid for 30 days. `renew` sets 30 days from now and keeps the key and `key_id`; the key isn't shown again. `issue` and `replace` make a new key and `key_id`. `replace` stops the old key at once.
- Checking a key MUST take the same time whether or not it exists. `front` hashes whatever was sent, compares in constant time, and does the same work for an unknown, expired, revoked or malformed key.
### 3.7 Service ports
| Route id | Port, method and path | Who | Checks after 3.1 steps 1 and 2, in this order | Refusals |
|---|---|---|---|---|
| `chat_completions` | API: `POST /v1/chat/completions` | holder of a valid key | route, no query (`wrong_route`); key (`bad_key`); person listed (`not_listed`) with a `keyed_api` service (`no_service`); no other chat in progress for this key (`key_in_use`) | `refused`, `busy`, `unavailable` |
| `models` | API: `GET /v1/models` | the same | the same, without the last. It never takes the one-in-progress slot | `refused`, `unavailable` |
| `proxied` | Proxied: every route on the service's own list | signed in | route on the list (`wrong_route`); session, same device, person listed (3.1); that service in the person's entry (`no_service`); on any method but `GET`, `Origin` is this port's own, and a missing one is wrong (`wrong_origin`) | `refused`, `unavailable` |
- The key comes from exactly one `Authorization` header matching `^Bearer gst_[A-Za-z0-9_-]{43}$`: exact scheme, single space. `front` looks nowhere else. The API port ignores `Origin` and the request token isn't used on either port.
- The one-in-progress slot is free again when the reply ends, the client leaves, or the reply is cut.
- The list of proxied routes, with its rules for query strings (passed on unchanged), is in `front`'s allowlist file (slice 3). It isn't part of this contract.
- When a session ends, a key is replaced, revoked or expires, or a person is removed from the whitelist or loses that service in their entry, replies still open on it MUST be cut within one minute.
## 4. Cookies and tokens
### 4.1 Cookies
| Cookie | Set by | Value | `SameSite` | `Max-Age` | Life |
|---|---|---|---|---|---|
| `__Host-gh_attempt`: one sign-in attempt | `home`, through `front` | random token | `Lax`: the browser returns from another site | 1 to 600 | 10 minutes |
| `__Host-gh_ticket`: "Google verified this person" | `front` | random token | `Lax`, same reason | 600 | 10 minutes |
| `__Host-gh_session` | `front` | random token | `Strict` | 43200 | 12 hours at most, 2 hours without use |
- Each is written as in 2.3: `<name>=<value>; Path=/; Max-Age=<n>; Secure; HttpOnly; SameSite=<…>`. To expire one, `front` sends the same with an empty value and `Max-Age=0`.
- `front` keeps ticket and session values only as SHA-256 hashes. A cookie sent twice or malformed counts as naming nothing.
- A ticket and a session each belong to one user and one device. From another address they are refused and the event alerts.
- A ticket ends when `/signin/finish` or `/register/finish` succeeds, after 10 minutes, when replaced (4.5), or when its person is no longer listed. `front` expires its cookie in the successful finish. Otherwise the cookie runs out by itself, so that a refusal doesn't show why (GH-R4).
- A session ends at sign-out, after 2 hours without use, after 12 hours, when replaced at sign-in, or when its person is no longer listed. Any request accepted on it, on any port, is use. A person has 10 at most; a new one ends the oldest.
- `front` reads the whitelist on every request, and also with every health check, so every 5 seconds. A person not on it loses tickets and sessions at once and for good, also if they are listed again later. Open replies end within one minute. The owner ends anyone's sessions this way: take the person off, wait for `session_ended`, put them back.
- Cookies ignore ports, so both sites and the proxied port receive them. No Gatehouse cookie is passed to a service.
### 4.2 Request tokens
Each ticket has its own random request token. Each session has two separate request tokens — a random token for the home site, and a confirm-site token derived as HMAC-SHA-256 of the session's HttpOnly cookie value with a fixed label (`gatehouse-csrf-confirm-v1`) so that `home` (which never receives the session cookie) can neither obtain nor compute it. Each is a 43-character base64url token and goes in the `Gatehouse-CSRF` header.
- `/signin/*` and `/register/*` need the ticket's token. The page gets it from `/signin`.
- `/api/*` on the home site needs the session's home-site token, from `GET /api/session`.
- `/key/*` on the confirm site needs the session's confirm-site token, from the `/key` page. `GET /api/session` MUST NOT return it.
- None stands in for another: each site refuses the other site's token. A missing one is a wrong one. `front` compares in constant time.
### 4.3 Known devices
`front` remembers, per person, each `source` where a session started or their key was used. The first use from a new one writes `session_new_device` or `key_new_device`. The list survives restarts.
### 4.4 Protective headers
`front` sets these itself on every answer of the two sites, and on its own refusals on the service ports.

| Header | Value |
|---|---|
| `Content-Security-Policy` | `default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'` |
| `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy` | `same-origin` each |
| `Referrer-Policy` | `no-referrer` |
| `Cache-Control` | `no-store` |
| `X-Content-Type-Options` | `nosniff` |
| `Strict-Transport-Security` | `max-age=31536000` |
| `Permissions-Policy`, home site | `publickey-credentials-get=(), publickey-credentials-create=()` |
| `Permissions-Policy`, confirm site | `publickey-credentials-get=(self), publickey-credentials-create=(self)` |

`front` never sends a CORS header on either site, and sends no `Server` header.
### 4.5 Limits on guessing
- **A refusal that counts** is every `refused` and every `start_again` answer, on every port, whatever caused it. The one exception is `GET /api/me` with no session cookie, which every signed-out visit makes. `front` answers it `refused` without asking `home`, and neither counts nor logs it.
- `home`, per `source`: 10 sign-in starts in 10 minutes; past that, 429. It holds 10 unfinished attempts per source, where a new one replaces that source's oldest, and 1,000 in total. When full, new ones get 429 and nobody's is cancelled.
- `front`, per device, all ports together: after 30 counted refusals in 5 minutes, each further refusal is the same answer, 5 seconds late. At most 8 wait; the rest are closed unanswered. While a device is over the limit, its `/auth/start` and `/auth/callback` requests wait the same 5 seconds, among the same 8, before `home` gets them. A valid session or key from that device keeps working.
- `front`, per ticket or session: 20 begins in 10 minutes; past that, `try_later`.
- `front` holds 10 unused tickets per device; a new one replaces that device's oldest.
- 300 counted refusals in 5 minutes over all devices raise one alert, `refusal_burst`. They never refuse anyone.
## 5. Flows
Any step can end in a refusal from section 6. Only the notable ones are named.
### 5.1 Normal sign-in
1. The browser opens `GET /`. The page asks `GET /api/me`, gets `refused`, and shows the sign-in link.
2. The person presses it: `GET /auth/start`. `home` makes an attempt: cookie value, state, nonce and PKCE verifier, tied to `source`. It answers 303 to Google with the attempt cookie.
3. Google sends the browser to `GET /auth/callback`. `front` passes on the query and the attempt cookie.
4. `home` finds the attempt by the cookie, uses it up, and checks that it is under 10 minutes old and that state and `source` match (`attempt_invalid`). It exchanges the code (`provider_failed`) and checks the ID token (GH-R2, `token_invalid`).
5. `home` finds the person: by recorded Google id, or, if that id is recorded for nobody, by email among people who have none (`id_mismatch`). It checks that the address ends in `@gmail.com` without regard to case (`not_gmail`) and that they are listed (`not_listed`). It records a first id (`home_records_damaged` if it can't). Any failure is 403. Otherwise it sends `Gatehouse-Verified`.
6. `front` makes a ticket and sends the browser to `GET /signin` (2.4).
7. The person presses "use my passkey": `POST /signin/begin`, the device's prompt, `POST /signin/finish`.
8. `front` starts the session, ends the ticket and any session this browser had, and the page goes to `next`.
9. `GET /` again. `GET /api/me` now answers, and the page shows the services. If a `keyed_api` service is listed, it asks `GET /api/key` for the key state.
### 5.2 First visit with a new passkey
1. Steps 1 to 6 of 5.1.
2. The person presses "set up a passkey": `POST /register/begin`, the device's prompt, `POST /register/finish`.
3. `front` stores the passkey as waiting and ends the ticket. The page shows the code. No session starts.
4. The person tells the owner the code directly. The owner compares code and device and approves with the tool.
5. The person signs in as in 5.1. Only then does a session start.
### 5.3 A second device
1. With a passkey that is synced, on a phone or on a security key: 5.1 on the new device. `session_new_device` alerts.
2. Otherwise 5.2 on the new device. The first device's passkey and sessions go on working.
### 5.4 Issue a key
1. The home page links to `GET /key?action=issue`. The page says what will happen and shows the notice.
2. The person presses: `POST /key/begin` with `issue`, the device's prompt, `POST /key/finish`.
3. `front` makes the key, writes `key_issued`, and the page shows the key once. No key action changes the person's stories or memories.
### 5.5 Renew a key
1. As 5.4 with `renew`. The expiry moves, no key is shown; `key_renewed`.
### 5.6 Replace a key
1. As 5.4 with `replace`. The old key fails at once and its open reply ends within one minute. The page shows the new key once; `key_replaced`.
### 5.7 Revoke a key
1. `GET /key?action=revoke`, then a press: `POST /key/revoke`. No passkey.
2. The key fails at once and its open reply ends within one minute; `key_revoked`.
### 5.8 Sign-out
1. The home page gets the token from `GET /api/session` and sends `POST /api/session/end`.
2. `front` ends the session and expires the cookie. Open replies end within one minute. The page loads `/`.
### 5.9 Ending all sessions
1. As 5.8 with `POST /api/session/end-all`. All the person's sessions end. Their key keeps working.
### 5.10 `home` stops
1. Health checks fail. 10 seconds after the last good answer `front` writes `home_unavailable` and answers `unavailable` on every port. A request already waiting on `home` also gets `unavailable`.
2. `front` keeps sessions, tickets and keys. Their times run on.
3. `home` starts again. The first good answer reopens every port; `home_available`. Unfinished attempts are gone, so their callbacks get `refused` and the person starts again from `/`.
## 6. Refusals
| Code | Status | Text |
|---|---|---|
| `refused` | 404 | `Not available.` |
| `busy` | 429 | `Another request is still running. Try again when it ends.` |
| `try_later` | 429 | `Too many attempts. Try again later.` |
| `unavailable` | 503 | `Gatehouse is unavailable right now.` |
| `start_again` | 403 | `That step didn't work. Start again.` |
| `conflict` | 409 | `Your key has changed. Go back to the home page.` |

The body depends on the port and on `Sec-Fetch-Mode`, never on the route or the cause:

| Where | `Content-Type` | Exact body, no newline at the end |
|---|---|---|
| Sites and proxied port, `Sec-Fetch-Mode: navigate` | `text/html; charset=utf-8` | `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><link rel="icon" href="data:,"><title>Gatehouse</title></head><body><main><p>TEXT</p><p><a href="HOME/">Home page</a></p></main></body></html>` |
| Sites and proxied port, otherwise | `application/json` | `{"error":"CODE"}` |
| API port | `application/json` | `{"error":{"message":"TEXT","type":"gatehouse","code":"CODE"}}` |

`TEXT` and `CODE` come from the table above, `HOME` is the home origin. A refusal has no other sign of its cause: a wrong path, a wrong method and a route the person may not use look the same, and so do an unknown, expired, revoked or misplaced key. There is no `Retry-After` and no `WWW-Authenticate`.

Internal codes. They appear only in the `outcome` field of events. `home` also uses `not_listed` as a reason for a 403.

| Internal code | When | People see |
|---|---|---|
| `bad_framing` | Framing (3.1) | `refused` |
| `wrong_host` | `Host` isn't the site's own | `refused` |
| `wrong_route` | Path, method or query matches no route | `refused` |
| `wrong_fetch` | `/auth/start` without the right `Sec-Fetch-*` headers | `refused` |
| `no_ticket` | No live ticket | `refused` |
| `ticket_other_device` | Ticket from another device | `refused` |
| `no_session` | No live session | `refused` |
| `session_other_device` | Session from another device | `refused` |
| `not_listed` | The person isn't on the whitelist | `refused` |
| `no_service` | The person's entry lacks the service | `refused` |
| `wrong_origin` | `Origin` missing or another | `refused` |
| `wrong_token` | Request token missing or wrong | `refused` |
| `bad_body` | Body isn't what the route takes | `refused` |
| `bad_key` | Key missing, misplaced, malformed, unknown, expired or revoked | `refused` |
| `home_refused` | `home` answered 403 on `/auth/callback` | `refused` |
| `home_not_found` | `home` answered 404 where 2.3 allows it | `refused` |
| `challenge_invalid` | No open challenge, too old, or it doesn't match | `start_again` |
| `passkey_invalid` | A check in 3.5 failed | `start_again` |
| `key_in_use` | A chat is in progress on this key | `busy` |
| `too_many_starts` | `home` answered 429 on `/auth/start` | `try_later` |
| `too_many_begins` | 20 begins in 10 minutes on one ticket or session | `try_later` |
| `wrong_key_state` | The key's state doesn't allow the action | `conflict` |
| `home_down` | No good health answer, or `home` didn't answer this request | `unavailable` |
| `records_damaged` | A file or record is missing or damaged | `unavailable` |
| `bad_home_reply` | `home`'s reply broke 2.3 | `unavailable` |
| `service_down` | The person's instance didn't answer | `unavailable` |
| `attempt_invalid` | `home` only, its reason for a 403: no such attempt, used, too old, or state or `source` doesn't match | `refused` |
| `provider_failed` | `home` only, its reason for a 403: Google reported an error, or the token exchange or key fetch failed | `refused` |
| `token_invalid` | `home` only, its reason for a 403: the ID token failed a check in GH-R2 | `refused` |
| `not_gmail` | `home` only, its reason for a 403: the address isn't `@gmail.com` | `refused` |
| `id_mismatch` | `home` only, its reason for a 403: a listed email, but another Google id is recorded for that person | `refused` |
| `home_records_damaged` | `home` only, its reason for a 403: the whitelist or the record of Google ids doesn't load, or a new id couldn't be recorded | `refused` |
## 7. Events
One JSON object per line. Every line has `time` (UTC time) and `event`, and exactly the further fields its row names.
- `user`: internal user id, or `null` if not known. `source`: as in 2.2. `key_id`: as in 3.6. `count`: a whole number, 1 or more.
- `route`: a route id from section 3, or `none` if no route matched. `outcome`: an internal code from section 6, or a word named in the event's row.
- Nothing else is ever written: no address, email, key, token, path or text from a visitor (GH-R21).
- Alerts: `single` is one alert each; `summed` means the watcher adds bursts into one alert (GH-R24); `no` is record only.

| Event | Written by | When | Further fields | Alerts |
|---|---|---|---|---|
| `signin_started` | `home` | It answered 303 on `/auth/start` | `source` | no |
| `signin_limited` | `home` | It answered 429 on `/auth/start` | `source` | no |
| `signin_check_failed` | `home` | It answered 403 on `/auth/callback`; `outcome` says why | `user`, `source`, `outcome` | no: `signin_refused` alerts |
| `signin_verified` | `home` | It sent `Gatehouse-Verified` | `user`, `source` | no |
| `google_id_recorded` | `home` | First sign-in: it recorded the person's Google id | `user`, `source` | single |
| `home_records_unavailable` | `home` | Its whitelist or Google ids stopped loading; `outcome` is `home_records_damaged` | `outcome` | single |
| `channel_client_refused` | `home` | A wrong account opened the channel | none | summed |
| `channel_server_refused` | `front` | A wrong account answered on the channel | none | summed |
| `home_reply_invalid` | `front` | A reply broke 2.3 (`source` is `null` on `internal_health`) | `source`, `route` | summed |
| `home_unavailable` | `front` | 10 seconds without a good health answer | none | single |
| `home_available` | `front` | The first good health answer after that, or after a start | none | no |
| `records_unavailable` | `front` | A file stopped loading; `outcome` is `whitelist`, `passkeys`, `keys` or `devices` | `outcome` | single |
| `request_refused` | `front` | Every counted refusal (4.5) that is answered | `user`, `source`, `route`, `outcome` | no: `refusal_burst` alerts |
| `signin_refused` | `front` | Also written when `/auth/callback` gives `refused` | `user`, `source`, `outcome` | summed |
| `ticket_made` | `front` | A ticket was made | `user`, `source` | no |
| `ticket_wrong_device` | `front` | A ticket came from another device | `user`, `source` | single |
| `session_started` | `front` | A session started | `user`, `source` | no |
| `session_new_device` | `front` | It started on a device new for that person | `user`, `source` | single |
| `session_wrong_device` | `front` | A session came from another device | `user`, `source` | single |
| `session_ended` | `front` | One session ended; `outcome` is `signed_out`, `idle`, `too_old`, `replaced`, `over_limit` or `person_removed` | `user`, `outcome` | no |
| `sessions_ended_all` | `front` | The person ended all; `count` is how many | `user`, `source`, `count` | no |
| `passkey_waiting` | `front` | A new passkey waits for the owner | `user`, `source` | single |
| `passkey_failed` | `front` | Also written when a finish gives `start_again` | `user`, `source`, `route`, `outcome` | summed |
| `begins_limited` | `front` | A begin got `try_later` | `user`, `source`, `route` | no |
| `key_issued` | `front` | A key was made | `user`, `source`, `key_id` | single |
| `key_renewed` | `front` | A key was renewed | `user`, `source`, `key_id` | single |
| `key_replaced` | `front` | A key was replaced; `key_id` is the new one | `user`, `source`, `key_id` | single |
| `key_revoked` | `front` | A key was revoked | `user`, `source`, `key_id` | no |
| `key_expired` | `front` | A key reached its 30 days | `user`, `key_id` | no |
| `key_new_device` | `front` | A key was used from a device new for that person | `user`, `source`, `key_id` | single |
| `device_limited` | `front` | A device passed 30 refusals in 5 minutes; again every 5 minutes while over. `count` includes those closed unanswered | `source`, `count` | no |
| `refusal_burst` | `front` | 300 refusals in 5 minutes over all devices (`count` includes those closed unanswered); at most once every 5 minutes | `count` | summed |

In the `*_wrong_device` events, `user` is the person the ticket or session belongs to and `source` is the device that sent it. `user` in `request_refused` is `null` until a ticket, session or key has been found. A `front` that sees a refused sign-in writes it itself, so a silent `home` hides nothing.

**Outside this contract:** the watcher records changes to files, the whitelist, configuration and code, and a stopped copy. The owner's tool records passkey approval and removal.
## 8. Shared file: the whitelist
JSON in UTF-8, at most 1 MiB. Both programs read it and neither can write it. If either program's account could write it, it is unsafe and counts as damaged.

| Object | Field | Rule |
|---|---|---|
| top | `version` | The number 1 |
| top | `services`, `users` | List of services, list of people |
| service | `id` | `^[a-z][a-z0-9_]{0,31}$`, unique |
| service | `name` | 1 to 64 characters, no control characters |
| service | `kind` | `link`, `proxied` or `keyed_api` |
| service | `url` | Begins `https://`, then a host name; at most 200 characters, each 0x21 to 0x7E; no user name, query or fragment. The home page links to it; for `keyed_api` it is shown as the address for other apps |
| user | `id` | `^u_[a-z0-9]{8}$`, unique, permanent |
| user | `email` | Strict syntax below, unique without regard to case |
| user | `name` | As a service's `name`. Shown on the home page |
| user | `services` | List of known service ids, none repeated |
| user | `two_step_confirmed` | A real date, `YYYY-MM-DD` (GH-R5) |
- Every field is required and no other is allowed. A repeated JSON key is a fault.
- One fault anywhere makes the whole file invalid, and then everyone is refused (2.5).
- Email: ASCII, at most 254 characters, one `@`. Before it, 1 to 64 of `A-Z a-z 0-9 . _ % + -`, with no dot first, last or doubled. After it, at least two dot-separated labels of 1 to 63 of `A-Z a-z 0-9 -`, with no hyphen first or last.
- The parser doesn't require `@gmail.com`. `home` MUST refuse any other address at sign-in, before `Gatehouse-Verified` (GH-R3). Whoever tests a parser can so use `example.com`.

```json
{"version": 1,
 "services": [{"id": "stories", "name": "Stories", "kind": "proxied", "url": "https://gatehouse.example.com:8446/"},
  {"id": "spm", "name": "SPM", "kind": "keyed_api", "url": "https://gatehouse.example.com:8445/v1"}],
 "users": [{"id": "u_sample01", "email": "one@example.com", "name": "Sample One", "services": ["stories", "spm"], "two_step_confirmed": "2026-01-01"}]}
```
## 9. Timings and limits
Source: `SPEC`, `brief` (the slice 0 brief), `stfront` (today's `front`), or `contract` (chosen here, for the owner to confirm).

| What | Value | Source |
|---|---|---|
| Channel: whole reply; reply body | 30 seconds; 1 MiB | brief |
| Callback query; `Location` | 4096 bytes each | contract |
| `source`; whitelist `version` | 64 hex characters; 1 | brief |
| Health check: every; good answer needed within; give up after | 5 seconds; 10 seconds; 5 seconds | brief; brief; contract |
| Sign-in attempt: life; cookie `Max-Age` | 10 minutes; 1 to 600 seconds | SPEC GH-R1; brief |
| Attempt cookie value; `ceremony_id` | 43 characters each | contract |
| Ticket, session, request token, challenge | 32 random bytes, 43 characters | brief |
| Session: at most; without use; per person | 12 hours; 2 hours; 10 | SPEC GH-R7; brief |
| Open replies end after a session or key ends | within one minute | SPEC GH-R18, GH-R25 |
| Passkey challenge | 120 seconds, one open per ticket or session | brief |
| Passkey credential id | 1023 bytes | contract (WebAuthn's own limit) |
| Code to compare; passkeys per person: waiting, lapse after; approved | 6 digits; 1, 24 hours; 5, checked by the owner's tool | brief |
| Key: form; characters shown afterwards | `gst_` and 43 characters, 32 random bytes; last 4 | brief |
| Key: valid for; per person; chats in progress | 30 days; 1; 1 | SPEC GH-R17, GH-R19 |
| `key_id`, user id: part after the prefix; service id | 8 characters; 1 to 32 characters | brief |
| Sign-in starts per source; unfinished attempts per source, in total | 10 in 10 minutes; 10, 1,000 | brief |
| Refusals per device before slowing | 30 in 5 minutes | brief |
| Slowed answer; waiting at most per device | 5 seconds late; 8 | brief |
| Begins per ticket or session | 20 in 10 minutes | brief |
| Tickets: life; unused per device | 10 minutes; 10 | brief |
| Refusals over all devices that alert | 300 in 5 minutes | brief |
| `refusal_burst`, `device_limited` repeat | every 5 minutes at most | contract |
| Request head: size; time | 65536 bytes; 15 seconds | stfront |
| Request body: pause; size on service ports | 30 seconds; 32 MiB | stfront |
| Request body: the two sites; overall head + body deadline | 65536 bytes; 30 seconds | contract |
| Connections per port; per source (default, one exempt source) | 64; 8 | stfront; contract |
| Instance: connect; silence | 10 seconds; 600 seconds | stfront |
| Static file name; whitelist file, `name`, `url`, `email` | 64 characters; 1 MiB, 64, 200, 254 characters | contract |
| `Strict-Transport-Security` | 31536000 seconds | contract |
## 10. Known limits
- **A taken-over `home`** can show false pages, stop sign-in, learn who visits and the whitelist's emails, and claim that Google verified a listed person. With an accomplice on the network, that claim gets the accomplice as far as that person's passkey prompt, or a waiting passkey that shows the accomplice's device to the owner. It doesn't get them in.
- It can also end the sessions of anyone who opens its page, through `/api/session/end-all`, and read there what `/api/key` tells the person. It gains no access by it, and the person can sign in again.
- **A device's Tailscale address stands for the device.** MVP only (SPEC section 6).
- **The sites share a host name in the MVP.** A hostile SillyTavern page can overwrite cookies and so sign a person out or spoil a sign-in under way. At gstories.org they get separate names. The ticket and session then need a new way to pass between them, in a new version of this contract.
## 11. Where each requirement is met
| Requirement | Contract section | Slice |
|---|---|---|
| GH-R1 | 2.3, 4.1, 4.5, 5.1. The request to Google itself: not in the contract | 1 |
| GH-R2 | 2.3, 5.1 | 1 |
| GH-R3 | 2.3, 5.1, 8. The guard on the record of ids: not in the contract | 1, 8 |
| GH-R4 | 2.5, 6, 8 | 1 |
| GH-R5 | 8 (`two_step_confirmed`) | 1 |
| GH-R6 | 3 (no route changes the whitelist), 8 | 1 |
| GH-R7 | 4.1, 5.8 | 2 |
| GH-R8 | 3.1, 3.7, 4.2 | 2, 3 |
| GH-R9 | 2.6, 3.2 (`auth_start`), 4.1 | 2, 3 |
| GH-R10 | 4.4 | 2 |
| GH-R11 | 3.2 (`api_me`), 3.3, 8 | 6 |
| GH-R12 | 3.2, 3.4 (`key_page`) | 5, 6 |
| GH-R13 | Not in the contract | 6 |
| GH-R14 | 2.6, 3.7 | 3 |
| GH-R15 | 2.6, 3.1, 3.7 | 3 |
| GH-R16 | 2.5, 5.10 | 3 |
| GH-R17 | 3.6: checking a key takes the same time whether or not it exists. Also 3.3, 3.7 | 5 |
| GH-R18 | 3.4, 3.6, 3.7, 5.4 to 5.7 | 5 |
| GH-R19 | 3.7 | 5 |
| GH-R20 | 2.1. Accounts and network rules: not in the contract | 8 |
| GH-R21 | 7 | every slice |
| GH-R22 | 2.3 (configured provider prefix, internal ids only) | 1 |
| GH-R23 | 2.2, 4.5, 7 | 1, 3 |
| GH-R24 | 4.3, 7. The watcher itself: not in the contract | 7 |
| GH-R25 | 3.3, 3.7, 4.1, 5.9 | 2, 3 |
| GH-R26 | Not in the contract. It has no test or bypass route | 8 |
| GH-R27 | 3.5, 8 (neither program can write these files). Accounts: not in the contract | 8 |
| GH-R28 | 2.2, 2.3, 3.1, 7 | 1 to 6, 8 |
| GH-R29 | Not in the contract | 3, 8 |
| GH-R30 | 1, 3.4, 3.5, 5.1, 5.4 to 5.6 | 4, 5 |
| GH-R31 | 3.5, 5.2, 5.3 | 4 |
## 12. Changes
- 1.0 (2026-12-28): first version, from the slice 0 brief and SPEC 0.6. Frozen by the owner after D6 review (`VERDICT: LGTM`).
- 1.1 (2026-12-29, frozen by the owner 2026-12-30 after Claude's slice 9 review R1–R3, `VERDICT: LGTM`): whole-system security review fixes (slice 9): `front` parses the full Google OAuth `Location` URL on `/auth/start` against `google_client_id`, `<home origin>/auth/callback`, `scope=openid email profile`, and exact parameters (2.3); overall 30 s head+body deadline on home and confirm site ports and per-source connection cap of 8 with one exempt source (3.1, 9); separate confirm-site request token per session, never returned by `GET /api/session` (3.3, 3.4, 4.2); `google_id_recorded` promoted to a `single` alert (7).
- Any change needs a new version and a review.
