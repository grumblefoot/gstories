VERDICT: LGTM

No blocking or should-fix findings. I read `gatehouse/SPEC.md` (0.5) and `gatehouse/briefs/00_contract.md` in full, and checked `docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md` section 3 for home/front contradictions. The three agree: `front` holds sessions, serves the confirm site alone, and `home`'s only lever is `Gatehouse-Verified` on `/auth/callback` (brief 4.3).

Against the review questions:

1. Taken-over `home`: starting a session requires `/signin/finish` on the confirm site, gated by a `front`-issued ticket, a `front`-made challenge bound to user/action/device (4.6), exact confirm-site origin, and user-verified flags. A forged claim plus ticket reaches only the passkey prompt or a waiting passkey — already accepted in 4.11. Key create/renew/replace require a `front` session (itself passkey-born) plus a passkey ceremony; the session-CSRF token cannot be used from the home origin because every confirm-site POST needs `Origin` equal to its site (4.5) and `front` sends no CORS and refuses `OPTIONS`. Nothing turns a waiting passkey into an approved one except the owner's tool writing records `front` can read but not write (4.6); no contract route approves a passkey. `home` never sees a new key (4.7, and `/api/key` is last-four only).

2. Other users: identity comes from `front`'s own session/key state; the `user` context field is `front`-written (4.2), and the proxied/API ports strip or overwrite client identity headers. Hostile SillyTavern page: cross-origin reads blocked (no CORS), POSTs blocked by Origin+token; `/auth/start` refuses `Sec-Fetch-Site: same-site` (different port = different origin), so no hidden sign-in; the shared-host cookie overwrite is the accepted 4.11 item. Stolen Google account: lands at the passkey prompt on the attacker's own address, with GH-R24 new-device alerts; registration shows the attacker's device to the owner.

3. No spec contradictions found on a GH-R1..R31 sweep, and nothing impossible in the browser, WebAuthn, or over the socket (303-with-`Set-Cookie` for the attempt and ticket, `__Host-` prefixes with Secure/Path=/, `Permissions-Policy` passkey opt-out, `SO_PEERCRED`, one-request-per-connection, all sound; numbers — 600s vs 10 min, 5s/10s health, ceremony 120s — are mutually consistent).

4. Remaining ambiguity is routed through the brief's "Needs a decision" escape hatch (§7); nothing forces a security-critical guess.

Notes (not blocking):

1. 4.3: "Of the remaining headers `front` keeps `Content-Type` and `Content-Length`" — a hostile `home` can send a `Content-Length` that disagrees with the body. The contract should say `front` uses the actual body length it read (or treats a mismatch as `home_reply_invalid`) rather than forwarding verbatim. Impact is limited to a garbled page (a taken-over `home` can do that anyway) since `front` closes per request, so no response smuggling; one sentence closes it.

2. Seam between 4.6 and section 5.7 for GH-R24's "every passkey added": the brief assigns *approval* to the owner's tool/watcher, but `front` storing a *waiting* passkey has no assigned event. Either side can own it and still satisfy the spec; the builder should state which so the alert isn't lost in the seam.

3. 4.4's keyed-API check list doesn't restate GH-R17's "checking a key takes the same time whether or not it exists"; section 5.6 covers the identical answer but not the timing. The spec governs, but the R17 mapping in section 11 should point at where `front` commits to it.
