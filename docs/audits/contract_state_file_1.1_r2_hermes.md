# D6 Security Review — Contract v1.1 Draft & Watcher SPEC v0.12 (Round 2, Hermes)

*(Note: `hermes-goldfish` session `local-580ce392e8d87267569f76efc3faadfe7f2bca540c28f8accb3de6b2d868151c`
emitted this report on stdout with exit 1; saved verbatim below.)*

---

REVIEW REPORT — Contract v1.1 draft & Watcher SPEC v0.12 (Round 2, Hermes goldfish)

VERDICT: LGTM

Scope read (all read-only; no logs/, qa-logs/, .env, credentials, or SillyTavern content touched): the brief; `docs/reviewers/security-architect.md`; Round 1 report `docs/audits/contract_state_file_1.1_r1_hermes.md`; `nobility/CONTRACT_state_file.md` (full, 609 lines); `nobility/CONTRACT_state_file_examples.json` (full, 30 cases); `nobility/watcher/SPEC.md` v0.12 (targeted reads/greps of W-R5, W-R8, W-R15, dedup/heartbeat, checks, changelog). Caveat: this session exposes no compute tool, so the three brief-listed SHA-256 digests could not be re-hashed; all findings below are against the file contents as mounted.

Item 1 — F-1 (Contract §4.2 schema-evolution rule): PASS.
Contract §4.2 now carries an explicit normative "Schema evolution rule (F-1)" (CONTRACT_state_file.md:553–560): every additive schema change deploys the consumer's validator before the producer emits, on both named edges — (1) `watcher ← status.json` (aiserver `gs-watch` must accept `units["forebuilding"]`, `drops.per_account["forebuilding"]`, `forebuilding` before AMDServer `gsmon-status` emits them), and (2) `steward ← state.json` (steward validator must accept new `unit_actions` keys before `gs-watch` emits them). The previously dangling citations now resolve: contract §1.3 forebuilding bullet ("Per §4.2 schema rollout order…", line 179–180); watcher SPEC lines 179–181 ("once Contract v1.1 is frozen and aiserver's validator is deployed first per §4.2"), lines 221–222, and changelog line 827. The failure path from Round 1 (emitter-before-validator → `status_schema_invalid` → latched `front_door = "close"`) is now both prohibited by rule and stated as the rationale.

Item 2 — F-2 (counters.json read predicate): PASS.
SPEC.md W-R5 (lines 221–228) specifies exactly the required predicate for `/var/lib/forebuilding/counters.json` (`forebuilding:gsmon 0640`): `O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC`, `S_ISREG` verification, 4096-byte hard cap, strict JSON integer `0 <= cred_mismatch_total <= 2**63 - 1`; `0` when `units["forebuilding"].active == "not-found"` (pre-F1), and `null` if missing/oversize/symlinked/malformed once `forebuilding` is installed, raising non-latching `ALERT: fb_counters_invalid`. W-R8 line 332 confirms the alert is non-latching. The Round 1 conflation of pre-F1 absence with post-F1 deletion/garbage is resolved: zero is tied to unit `not-found`, not file absence.

Item 3 — F-3 (same-boot decrease & self-reported caveat): PASS.
SPEC.md W-R8 (lines 332–336): `cred_mismatch_total` change with delta > 0 or same-boot decrease raises `fb_cred_mismatch` — non-latching, resets the baseline on same-boot decrease, closes on the next pull with zero delta. The caveat sentence is present verbatim in substance: the counter "is a self-reported counter for honest misconfiguration / stray container calls per S12-R15, not proof against a compromised `forebuilding` account" (tagged v1.1, F-3). Delivery is sane: line 415 sends it once per pull cycle where delta > 0, and any open alert suppresses `HEARTBEAT: all_green` (lines 419–420), so the owner still sees it.

Item 4 — N-1 & contradictions: PASS, no new contradictions found.
`invalid_forebuilding_bad_action` is present (`"forebuilding": "reload"`, `accepted: false`, note "must be stop or restart, never reload"; examples lines 182–198). Manually counted: 23 `state_json_cases` + 7 `file_predicate_cases` = 30 total, matching the contract freeze-record delta claim ("30 total vectors; N-1", line 607). The new vector is internally consistent (non-null `source_status_at`, `front_door: normal` with null reason, gate `blocked` — no N4 violation; rejection rests solely on the value enum, which is the point). The v1.1 delta in the contract (lines 604–608) enumerates exactly what shipped: §1.3 key with both values + `gs-svc`/sudoers mapping under the existing 1-restart-per-24h cooldown and stop-at-limit; §2.3 `(deleted)`-scan list now includes `forebuilding` with N3 limits intact; three golden vectors; watcher alignment (`units`, `per_account` line 199, `cred_mismatch_total`, Bucket P/S, restart/stop lists lines 613/620–622). `forebuilding` remains correctly excluded from the never-allowed list and from stfront/M1 special-casing; blast radius is unchanged from the accepted v1.0 statement.

Verified vs believed:
- Verified from files: every predicate, rule text, citation, case count, and cross-reference above (line numbers cited).
- Not verified: SHA-256 digests (no compute tool available in this read-only session); `castle/forebuilding/SPEC.md` §1.6 itself was not re-read this round (its claims were checked indirectly via the contract delta and watcher SPEC, consistent with Round 1 item 1).
- Believed from experience: the residual note below is hygiene, not a hole.

One non-blocking note for the freeze commit message (no text change required):
- The two new `fb_*` alerts are explicitly "non-latching", but neither is listed in contract §1.3's enumerated non-blocking set for `update_gate` (line 93: `drop_service`, `kernel_mcast`, `steward_update_overdue`, `update_failed`). Under the contract's default reading ("zero blocking alerts… otherwise blocked"), a stray credential-mismatch increment or an unreadable `counters.json` would hold `update_gate = "blocked"` until the alert self-closes (next pull with zero delta / readable file) — at most one 15-minute cycle. That is fail-safe in the right direction and self-healing, so it does not block the freeze; if the intent is "alert-only, never gates updates," add both codes to the §1.3 non-blocking list at freeze time or record the blocking interpretation in the freeze note.

Bottom line: F-1, F-2, F-3, and N-1 are all resolved as specified; the v1.1 delta stays inside the accepted v1.0 invariants and blast radius; no new contradictions found. LGTM for owner freeze (with the §1.3 enumeration note above as optional wording, and noting I could not re-verify the three SHA-256 digests from this session).
