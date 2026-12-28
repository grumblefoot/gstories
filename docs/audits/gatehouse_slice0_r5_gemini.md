VERDICT: CHANGES

1. **Should-fix** — [00_contract.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/00_contract.md) §4.8 and §5.6:
   > "**What counts as a refusal:** every `refused` answer on every port, whether `front` made it or passed it on from `home`, and every reply to `/auth/callback` without a valid `Gatehouse-Verified`." (§4.8)
   > "`start_again` (a lapsed or failed passkey step)" (§5.6)

   **What goes wrong:** An attacker holding a ticket (via a stolen Google account or a taken-over `home` with an accomplice) or a session can loop `POST /signin/begin` + `POST /signin/finish` (or `/key/begin` + `/key/finish`) with forged WebAuthn replies at machine speed. Because failed passkey checks return `start_again` rather than `refused`, they never increment §4.8's per-device refusal counter, so the 30-in-5-minutes throttle and 300-in-5-minutes alert never trigger (contravening [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md) GH-R23).
   **Smallest fix:** Include `start_again` in §4.8's definition of what counts as a refusal.

2. **Should-fix** — [00_contract.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/00_contract.md) §4.3:
   > "`Location` is accepted only on `/auth/start` and only if it begins with the sign-in provider's prefix in `front`'s configuration..."
   > "Anything else, such as the header on another route, twice, or malformed, is dropped, recorded as the alerting event `home_reply_invalid`, and the browser gets `unavailable`."

   **What goes wrong:** Because "the header" directly follows the `Gatehouse-Verified` bullet, the builder must guess whether a disallowed `Location` (e.g., `302` to `https://evil.example/` on `/auth/start`) or a disallowed `Set-Cookie` (e.g., `__Host-gh_session` or missing `HttpOnly`) is silently stripped or rejects the whole reply. Silently stripping `Location` from a `302` emits a broken redirect and suppresses the `home_reply_invalid` alert; the builder also needs a clear rule for the negative `home_replies` cases in §6.
   **Smallest fix:** State explicitly in §4.3 that any `Location`, `Set-Cookie`, or `Gatehouse-Verified` violating the rules rejects the whole reply with `home_reply_invalid` and `unavailable`, while other unrecognised headers are silently dropped.

3. **Should-fix** — [00_contract.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/00_contract.md) §4.6 and §4.8:
   > "For each begin, `front` makes a random 32-byte challenge and a `ceremony_id`, and records the user, the action, the ticket or session, the device and the time." (§4.6)

   **What goes wrong:** §4.8 bounds unfinished sign-in attempts in `home` and unused tickets in `front`, but sets no cap on open passkey challenges in `front`. A ticket holder or signed-in user can call `POST /signin/begin`, `/register/begin`, or `/key/begin` in a tight loop without calling `/finish`; because `begin` succeeds, §4.8 never throttles it, allowing unbounded memory growth in `front` for the 120-second challenge window.
   **Smallest fix:** State in §4.6 and §4.8 that `front` holds at most one open challenge per ticket or session, with a new `begin` replacing the previous one.

**Notes**
- No contradictions found between [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md) (v0.5), [00_contract.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/00_contract.md), and [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md) §3. Under the brief's messages, a taken-over `home`, a hostile SillyTavern page, another user, or a stolen Google account cannot start a session, issue/renew/replace a key, or get an attacker's passkey approved.
- Consider expiring the `__Host-gh_ticket` cookie on `POST /signin/finish` and `POST /register/finish` (matching how `front` expires `__Host-gh_attempt` on `/auth/callback`), and noting case-insensitive email uniqueness in §4.10.
