VERDICT: LGTM

No blocking or should-fix findings.

Checked against all four review questions:
- **Taken-over `home`:** Cannot start a session, perform key actions, or get an attacker passkey approved. `front` owns sessions, tickets, key state, and passkey verification on the separate confirm origin (`00_contract.md` 4.1, 4.3, 4.5, 4.6), and `home` cannot make cross-origin `POST`s with `Gatehouse-CSRF` or frame the confirm site.
- **Other users, hostile SillyTavern pages, stolen Google accounts:** Isolated by `front`'s per-user routing, exact origin + `Gatehouse-CSRF` checks, `Sec-Fetch-Site: none|same-origin` on `/auth/start` (which rejects `same-site` cross-port navigations from SillyTavern), WebAuthn origin binding, and out-of-band passkey approval (`00_contract.md` 4.4–4.6).
- **Consistency and feasibility:** `gatehouse/SPEC.md` (0.5), `gatehouse/briefs/00_contract.md`, and `docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md` (section 3) align on the `home`/`front` split. `SameSite=Lax` for attempt/ticket cookies, `SameSite=Strict` across same-host ports for sessions, `COOP: same-origin` with top-level OIDC redirects, and WebAuthn `rpId` (shared host) + exact `origin` (with port) all work in browsers.
- **Boundary completeness:** Transport, `SO_PEERCRED`, `Gatehouse-Context`, allowed `home` replies, health check, whitelist schema, refusal codes, limits, and event fields are specified without leaving security-critical guesses for the builder.

**Notes**

1. **Transient Google failure on `/auth/callback` (`00_contract.md` 4.3):**
   > "`/auth/callback` | 403, empty body: Google or `home` said no, for any reason | `refused`"
   > "Any other status ... fails the whole reply: ... `front` records the alerting event `home_reply_invalid`, and the browser gets `unavailable`."

   Because only `200` and `403` are accepted on `/auth/callback`, `CONTRACT.md` should note that a transient Google token-exchange or JWKS failure returns `403` (failing closed without raising a false `home_reply_invalid` alert), unless a `503` path is intentionally added later.

2. **`Set-Cookie` validation on `/auth/start` (`00_contract.md` 4.3, 4.5):**
   > "`Set-Cookie` may only be `__Host-gh_attempt`, with the flags in 4.5 and a `Max-Age` of 1 to 600."

   When freezing the exact header grammar in `CONTRACT.md`, explicitly reject any extra cookie attributes (such as `Domain` or `Expires`) and bound the cookie value's character set and length.

3. **Keyed API `Authorization` scheme (`00_contract.md` 4.4, 4.7):**
   > "key in the `Authorization` header and nowhere else"

   `CONTRACT.md` section 3 should state the exact header format (`Authorization: Bearer <key>`) so slice 5 and external OpenAI-compatible clients agree without guessing.
