VERDICT: LGTM

No **Blocking** or **Should-fix** findings.

### Review Summary

1. **Sessions, tickets & whitelist revocation ([sessions.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/sessions.py)):**
   - Raw ticket and session cookie values are never retained in memory; `create_ticket` and `create_session` store only SHA-256 hex digests (`_digest`), and `csrf_token` fields carry `repr=False`.
   - All limits and lifetimes match `CONTRACT.md` §§4.1, 4.5, 9: 600s ticket TTL, 10 tickets/device cap (oldest evicted after pruning expired), 7200s idle / 43200s max session TTL (`too_old` checked before `idle`), and 10 sessions/user cap (insertion order preserved across `last_used` updates so recent use does not prevent oldest-session eviction).
   - Device binding is enforced in `check_ticket` and `check_session`, emitting `ticket_wrong_device` / `session_wrong_device` with the record's `user_id` and caller's `device_source`.
   - Whitelist removal (`_remove_person` and `reconcile_whitelist`) permanently deletes all tickets and sessions for unlisted users (`session_ended` with `person_removed`), so re-adding a user never restores prior access.

2. **CSRF, Origin, headers & refusals ([refusals.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/refusals.py), [front_session_api.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/front_session_api.py)):**
   - `check_site_post` enforces the exact `CONTRACT.md` §3.1 order: single exact `Origin` (`wrong_origin`), single `Gatehouse-CSRF` verified in constant time via `verify_csrf`/`hmac.compare_digest` (`wrong_token`, with distinct per-ticket and per-session tokens), exact `Content-Type: application/json` and strict UTF-8 JSON object with no duplicate keys or `NaN`/`Infinity` and exact key set (`bad_body`).
   - `FrontSessionApi.handle` checks whitelist availability (`503 unavailable` + once-per-outage `records_unavailable`), exact method+target matching (`wrong_route`), session validity (`touch=False` on `POST` so failed POSTs do not refresh idle timers), and POST guards, always sweeping `reconcile_whitelist` in `finally`.
   - `protective_headers` and `build_refusal` match `CONTRACT.md` §§4.4 and 6 verbatim across all three wire formats, with `Permissions-Policy` restricted to `(self)` only on `confirm` and no CORS, `Server`, `Retry-After`, or `WWW-Authenticate` headers.

3. **Events & log hygiene ([front_events.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/front_events.py), all Slice 2 modules):**
   - All 25 `front` events, field sets, route IDs (22 routes + `"none"` + `"internal_health"` on `home_reply_invalid`), and outcome sets match `CONTRACT.md` §7.
   - No `logging`, `print`, or stdout/stderr writes exist in any module; all exceptions use fixed static messages and sensitive fields use `repr=False`.

### Assessment of Builder's Two Flagged Decisions

- **(a) Ending a cross-device `replace_cookie` session while emitting `session_wrong_device` ([sessions.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/sessions.py#L197-L206)):** **Safe and contract-conformant.** `CONTRACT.md` §3.4 requires `/signin/finish` to end any session named by the request's session cookie. An attacker can only trigger this if they already stole the victim's `HttpOnly; Secure; SameSite=Strict` cookie *and* hold their own whitelisted account + passkey; revoking a stolen cookie while immediately raising a `single` alert (`session_wrong_device`) is strictly better than leaving a compromised cookie alive or breaking legitimate re-sign-in after a device address change.
- **(b) `signin_refused` allowed outcomes `{"home_refused", "not_listed", "wrong_route"}` ([front_events.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/front_events.py#L112)):** **Matches `CONTRACT.md` §7.** Across §§2.3, 2.4, 3.1, 3.2, and 6, those three are the only `refused` outcomes reachable on `/auth/callback` (`home` 403 -> `home_refused`; unlisted verified user -> `not_listed`; invalid/missing callback query -> `wrong_route`), while `home`-only 403 reasons (e.g. `attempt_invalid`) remain properly rejected.

### Notes

1. `SessionStore.end_all_sessions` ([sessions.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/sessions.py#L254-L262)) does not prune expired/idle sessions itself; this is safe via `FrontSessionApi` (which calls `check_session` first), but future callers invoking it directly should keep that in mind.
2. `check_origin` ([refusals.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/refusals.py#L64-L81)) does not range-check ports `> 65535` on configured origins; harmless since origins come from owner configuration, not visitor input.
3. The offline test suite ([test_slice2_front_sessions.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/tests/test_slice2_front_sessions.py)) thoroughly covers GH-C3, GH-C4, GH-C13, and `examples.json` fixtures.
