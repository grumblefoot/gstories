VERDICT: CHANGES

Answers first, then findings.

Q1: No. With `home` taken over it can only emit `Gatehouse-Verified` on a `/auth/callback`. `front` then binds the ticket to the requesting device's address (4.3, 4.5), the session is created only at `/signin/finish`, which accepts only that user's **approved** passkeys (4.6), and key pages live entirely on the confirm site, answered by `front` alone. Registering a passkey of the attacker's choosing lands as *waiting*, shows the accomplice's device to the owner, and needs the owner's machine-side approval. All of that is 4.11's accepted limit.

Q2: No. Another user: sessions/tickets are per user and per device address; the whitelist is read on every request; `X-SPM-User` is overwritten. A SillyTavern page: cookies are `HttpOnly` and `__Host-`, `/auth/start` needs `Sec-Fetch-Site: none/same-origin`, confirm-site POSTs need that site's Origin plus an unguessable token, and WebAuthn origin fails off the confirm port. A stolen Google account: stops at the passkey prompt with nothing but a ticket.

Findings:

1. **Should-fix** — 4.5: "Every `POST` needs an `Origin` equal to the site it is sent to, and the token in the `Gatehouse-CSRF` header. A missing one is a wrong one."
   This rule is stated globally, but the Keyed API row (4.4) is `POST /v1/chat/completions` from non-browser apps, which send no `Origin` and must not send `Gatehouse-*`. Concrete sequence: the `front` builder applies 4.5 literally to all ports; every legitimate SPM call from a phone app is `refused`, and the `home`-side builder, testing against that `front`, concludes the API is broken — the two halves don't fit. Second hole: "the token" is never bound to a credential — a builder may let a ticket's token authorize a session POST or vice versa. Smallest fix: scope the sentence to "the two browser sites", and state per endpoint which credential it presents (ticket token for `/signin/*`, `/register/*`; session token for `/key/*`, `/api/*`) and that the token must match that credential; state that keyed API requests need neither header.

2. **Should-fix** — 4.3: "`front` keeps the status, the body, … `Location`, …" together with "`Location` is accepted only on `/auth/start` …"
   Every `/auth/callback` reply from `home` that is not an accepted `Gatehouse-Verified` reply — Google returned `?error=`, or `home` normally 302s the finished person back to `/` — keeps a 3xx status with its `Location` dropped. The browser receives a redirect with no target; behavior is browser-defined, and the two builders will not match (the `home` builder writes a plain redirect, the `front` builder emits a broken response). Smallest fix: state that on `/auth/callback` `front` discards `home`'s status and headers entirely and answers the browser itself — `start_again` or `refused` unless the verified header validated (then its own 303, as already written).

Notes:

1. 4.4's proxied-port rule "on a changing request, `Origin` equal to this port's own origin": browsers omit `Origin` on some requests; 4.5's "A missing one is a wrong one" lives in a different section. Say in the route row that a missing `Origin` on a changing request is `refused`, so the slice-3 builder doesn't guess.

2. GH-R30 says a passkey is required "at each sign-in", but the first-ever sign-in has no passkey and is gated by Google plus owner approval (4.6, GH-R31). True to the spec's own mechanism, but CONTRACT.md should name it as the one exception so the C19 test ("with a valid Google sign-in but no passkey, nobody gets in") isn't written against a contradiction.

3. 4.11's accepted cookie-flood limit also drops a live 10-minute ticket mid-sign-in from a hostile page on the shared host. Worth one clause under 4.11, not a change.

No contradiction of the spec found in the brief or against plan E7b section 3; the redirect, cookie-flag, SO_PEERCRED, and ticket/session designs are all workable in browsers, WebAuthn, and over the socket as written.
