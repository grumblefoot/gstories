VERDICT: CHANGES

Reviewed [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md), [00_contract.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/00_contract.md), [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md), and [examples.json](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/contract/examples.json). No path was found for a taken-over `home`, cross-origin/SillyTavern script, or stolen Google session to bypass `front`'s passkey, session, or key boundaries. However, two blocking interoperability contradictions and two should-fix gaps require changes before freeze.

### Blocking findings

1. **`/internal/health` 503, `Content-Type`, and `home_reply_invalid` `source` contradiction** ([CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §2.2, §2.3, §2.5, §7; [examples.json](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/contract/examples.json) `health_ok`).
   - §2.3 allows only `200, body exactly {"ok":true}` for `/internal/health`, states `"A 200 with a body has exactly one Content-Type: text/html; charset=utf-8 for /; application/json for /api/me; for static files ..."` (omitting `/internal/health`, while `examples.json` sends `application/json`), and states `"Anything else fails the whole reply. That includes: any other status... front writes home_reply_invalid"`.
   - §2.5 requires `home` to answer `"503 with an empty body"` on `/internal/health` when records fail to load.
   - §7 defines `home_reply_invalid` with required fields `source, route`, where `source` (§2.2, §7) is non-nullable `^[0-9a-f]{64}$`.
   - **Failure:** Independent builders break in three ways: `front` rejects `home`'s valid 503 health response and alerts `home_reply_invalid` every 5s; `front` and `home` can disagree on `/internal/health` `Content-Type`, causing permanent `home_down`; and `front` cannot emit a valid `home_reply_invalid` event for timer-driven `internal_health` because there is no client `source`.
   - **Smallest fix:** In §2.3, add `503, empty body` to `/internal/health` (unhealthy, not `home_reply_invalid`) and add `application/json` for `/internal/health` in the `Content-Type` rule; in §7, allow `source: null` on `home_reply_invalid` when `route` is `internal_health`.

2. **Blanket path and query rules in §3.1 contradict GH-R15 and §3.7 on the proxied port** ([CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §3.1 vs §3.7; [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md) GH-R15; [00_contract.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/00_contract.md) §4.4).
   - Under `"Checks on every request"`, §3.1 states unconditionally: `"Paths match without decoding: an escape, a backslash, a dot segment, a doubled or final slash or another case doesn't match."` and `"Only /auth/callback and /key may have a query. A bare ? counts as one."`
   - **Failure:** Unlike step 3 (`"Home and confirm site only"`), these bullets apply to every port, forbidding SillyTavern's percent-escaped static `GET` paths, trailing slashes, and query strings required by GH-R15 and §3.7 (`"final slash"` also technically conflicts with `GET /` unless limited to paths longer than `/`).
   - **Smallest fix:** Scope the no-decoding/no-trailing-slash rule to the two sites and API port (for paths longer than `/`), and scope the `/auth/callback` + `/key` query rule to the two sites, deferring proxied `GET` escapes and queries to §3.7's allowlist.

### Should-fix findings

3. **Open API replies not explicitly cut on whitelist/service removal or unreadable key records** ([CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §2.5, §3.7, §4.1; [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md) GH-R7, GH-R16, GH-R18).
   - §2.5 says `"If the whitelist can't be read, they end within one minute"`, omitting unreadable key records; §3.7 says `"When a session ends, or a key is replaced, revoked or expires, replies still open on it MUST be cut within one minute"`, omitting whitelist or `keyed_api` service removal.
   - **Smallest fix:** Add unreadable key records to §2.5's 1-minute cutoff for open API replies, and add whitelist/service removal to §3.7's cutoff rule.

4. **Passkey `user.id` persistence and `credential` field typing** ([CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §3.5).
   - §3.5 creates `"a new random token each time"` for `user.id` and checks `userHandle` against `"the one stored with the passkey"`, but never says `front` stores `user.id` with the challenge and waiting passkey. Also `"Values are base64url without padding"` over-applies to non-binary fields (`type`, `clientExtensionResults`, `transports`, `authenticatorAttachment`), and JSON `userHandle: null` is unspecified.
   - **Smallest fix:** State in §3.5 that `front` stores `user.id` with the challenge and waiting passkey, treats `userHandle: null` as absent, and restricts base64url-without-padding to the binary fields.

### Assessment of builder's choices

- **`404` for all `refused` including bad API keys:** Preserves GH-R4/GH-C15 (no route-vs-key oracle on the API port), but hurts usability: OpenAI SDKs raise `NotFoundError` instead of `AuthenticationError`, misdirecting users toward URL configuration rather than key expiry/replacement. Acceptable if anti-oracle uniformity takes priority.
- **`allowCredentials: []` + `residentKey: "required"`:** Works on modern platform passkeys and CTAP2 keys (YubiKey 5, Security Key NFC), but excludes older non-resident U2F/FIDO2 keys and produces duplicate indistinguishable picker entries (`"Sample One"`) if a user re-registers with a new random `user.id` on the same authenticator. On `/key/begin` the user is already authenticated, so empty `allowCredentials` gives no anti-enumeration benefit.
- **Owner ending sessions via whitelist removal:** Avoids new endpoints in MVP, but triggers two watcher alerts, interrupts the user's SPM key during the gap, stalls on `"wait for session_ended"` if no sessions exist, and risks a manual typo locking everyone out (GH-R4). Worth replacing with a dedicated owner mechanism later.
- **Single address family:** Strong choice—prevents Tailscale IPv4/IPv6 Happy Eyeballs switching from triggering false `*_wrong_device` alerts.
- **`404` rejected on `/`, open replies continuing when only `home` is down, signature counter omitted, ticket cookie cleared only on success:** All sound and spec-conforming.

### Notes

1. All `Content-Length` byte counts, base64url padding bits, regexes, refusal codes, and 32 event schemas in [examples.json](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/contract/examples.json) match [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md).
2. `Referrer-Policy: no-referrer` with same-origin `fetch` (`cors` mode), `Sec-Fetch-*` on `/auth/start`, `COOP`/`CORP`/`CSP`/`Permissions-Policy`, and `SameSite` cookie flows across MVP ports are browser-feasible and consistent.
3. Minor clarity: §2.3 should note that static `Content-Type` matches the file extension, and §5.1 step 5's `@gmail.com` suffix check should explicitly be case-insensitive.
