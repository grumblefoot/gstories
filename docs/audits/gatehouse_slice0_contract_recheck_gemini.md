VERDICT: CHANGES

No blocking security bypass was found: a taken-over `home` cannot start a session, handle passkeys, or issue/renew/replace/revoke keys (`Origin`, `Gatehouse-CSRF`, `Permissions-Policy`, and WebAuthn confirm-site origin binding hold), and cross-origin/SillyTavern scripts are blocked by `Sec-Fetch-Site` (`same-site` ≠ `same-origin`), `Origin`, `CSP`, `CORP`, and cookie stripping. All `Content-Length` values, refusal codes, and 32 events in [examples.json](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/contract/examples.json) match [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) 1-to-1. Four **Should-fix** interoperability/edge-case defects should be fixed before freezing v1.0:

### Findings (Should-fix)

1. **`bad_framing` runs before missing-records check when the source key is missing**
   - **Where:** [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §3.1 (`"1. Framing, below: refused (bad_framing). 2. Nothing is missing (2.5): unavailable."`), §2.2 (`"its field source: ^[0-9a-f]{64}$: HMAC-SHA-256 of the device address under the source key"`), §7 (`request_refused` requires `source`).
   - **Failure:** If `front`'s device records (source key) are missing or damaged (§2.5) and a client sends a malformed request, step 1 emits `refused` (`bad_framing`), which requires logging `request_refused` with a `source` HMAC `front` cannot compute—and contradicts §2.5's `"answers unavailable on every port"`.
   - **Smallest fix:** In §3.1, state that if the source key cannot be read, `front` answers `unavailable` (`records_damaged`) without logging `request_refused` even on framing failures (closing unparseable connections if needed).

2. **Ambiguous `"from both"` in §2.6 risks breaking chunked/SSE streaming**
   - **Where:** [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §2.6, directly below the `Removed from the reply` row: `"As stfront does, front also removes X-Forwarded-For, X-Real-IP, Forwarded and the hop-by-hop headers from both."`
   - **Failure:** Unlike `stfront`, `front` parses upstream reply headers to strip `Set-Cookie: __Host-gh_*` and `Gatehouse-*`. Reading `"from both"` as "requests and replies" (rather than "API port and Proxied port") would strip `Transfer-Encoding: chunked` (a hop-by-hop header) from upstream replies while forwarding raw chunked bytes, corrupting streamed chats (GH-R15 / S3-R19).
   - **Smallest fix:** Change `"from both"` to `"from requests on both ports (not from replies, where Transfer-Encoding passes through for streaming)"` and state that `front` sets `Connection: close` on replies.

3. **`Connection: close` (§2.1) vs strict header validation (§2.3) vs `examples.json`**
   - **Where:** [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §2.1 (`"Both sides send Connection: close."`), §2.3 (`"Anything else fails the whole reply. That includes: ... a required header missing"`), preamble (only protective headers noted as omitted), and [examples.json](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/contract/examples.json) (`home_replies` omit `Connection: close`).
   - **Failure:** A `front` builder enforcing §2.1 as a required header under §2.3 will reject every `accepted: true` fixture in `examples.json`, or `home` and `front` will disagree on whether `Connection: close` is validated.
   - **Smallest fix:** Note in the preamble that `Connection: close` is omitted in `examples.json`, and state in §2.3 that `Connection` is dropped rather than required or rejected.

4. **WebAuthn `credential.response` extra fields under strict JSON rules**
   - **Where:** [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) §3.1 (`"one JSON object with exactly the fields named"`) and §3.5 (`"Inside credential, other standard fields may be present and are ignored."`).
   - **Failure:** Browsers' `credential.toJSON()` for `RegistrationResponseJSON` includes extra standard fields inside `credential.response` (`transports`, `authenticatorData`, `publicKey`, `publicKeyAlgorithm`). A `front` builder applying exact-fields matching to `credential.response` will reject real browser registrations as `bad_body`.
   - **Smallest fix:** Clarify `"Inside credential and credential.response, other standard fields may be present and are ignored"`, and list `credential.type == "public-key"` explicitly in the §3.5 checks table.

### Assessment of the builder's choices

- **Single address family (§2.2):** Good; prevents Tailscale Happy Eyeballs IPv4/IPv6 switching from breaking device-bound tickets/sessions.
- **`404` rejected on `/` (§2.3):** Good; `/` is user-agnostic, so `404` is always a `home` fault.
- **Open replies continue when only `home` is down; cut on unreadable whitelist/keys (§2.5):** Good; satisfies GH-R16/GH-C10 for all requests without dropping authorized streams during a brief `home` restart.
- **`allowCredentials: []` + `residentKey: "required"` (§3.5):** Strong privacy defense on `signin_begin`, **but** excludes non-resident FIDO2 keys or keys with full resident slots (tension with [00_contract.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/00_contract.md) §4.6) and shows a picker on shared computers. Acceptable if the owner accepts discoverable-only keys.
- **Signature counter omitted (§3.5):** Sound; synced passkeys send `0` and `front` cannot write approved passkeys (GH-R27/R31).
- **Owner ending sessions via whitelist removal (§4.1):** Simple for MVP, **but** briefly interrupts the user's SPM API key (cutting open API replies too) and triggers two watcher whitelist-change alerts.
- **Ticket cookie cleared only on success (§4.1):** Good; avoids GH-R4 refusal oracles.
- **`404` for bad API keys (§6):** Matches GH-C15 uniformity, **but** OpenAI SDKs surface `404` as `NotFoundError` ("wrong URL/model") rather than `AuthenticationError` (`401`), making 30-day key expiry confusing to diagnose. Owner should confirm keeping `404` vs `401` on the API port.

### Notes

1. **§5.1 step 9 (`GET /api/key`):** Clarify the home page calls `/api/key` only if `/api/me` includes a `keyed_api` service, avoiding a counted `no_service` refusal on every visit for non-key users.
2. **§4.5 / §7 (`refusal_burst`):** State whether `refusal_burst` includes unanswered dropped refusals (as `device_limited` does).
3. **Line budget:** [CONTRACT.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/CONTRACT.md) is at 499/500 lines; keep edits within the 500-line cap.
