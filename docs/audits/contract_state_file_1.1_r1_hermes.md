# D6 Security Review — Contract v1.1 Draft & Watcher SPEC v0.12 (Round 1, Hermes)

*(Note: `hermes-goldfish` session `local-e4d5f28bed4f5b2fb3493377263e50a4c51d3786bc51fe2435f3b3bb4b58fcda`
emitted this report on stdout with exit 1; saved verbatim below. All items `F-1`–`F-3` and `N-1`
folded into Round 2.)*

---

REVIEW REPORT — Contract v1.1 draft (forebuilding), round 1

VERDICT: Conditional pass — 3 fixes required before owner freeze, 3 non-blocking notes.

Scope read: the brief; `nobility/CONTRACT_state_file.md` v1.1; `nobility/CONTRACT_state_file_examples.json`; `nobility/watcher/SPEC.md` v0.12 (incl. targeted greps of the regions the first read truncated); `castle/forebuilding/SPEC.md` §1.6 (lines 181–214) as source of the proposed changes. Read-only respected; no logs/, qa-logs/, .env, credentials, or SillyTavern content touched.

FINDINGS (worst first)

F-1 (MEDIUM, must fix before freeze) — Dangling normative anchor "Contract §4.2 schema rollout order".
Contract §4.2 is the change-window hold (`hold.json`); no schema-evolution/rollout-order rule exists anywhere in the contract. Yet three documents cite it as the binding rule: forebuilding SPEC §1.6 item 3 (line 209), contract §1.3 forebuilding bullet (line 179), watcher SPEC (lines 179–180, changelog line 819). The requirement's intent (validator accepts `forebuilding` before anything emits it) is right, but it is nowhere stated normatively. Attack/failure path: if AMDServer's `gsmon-status` ships the new `units["forebuilding"]` / `forebuilding` / `drops.per_account["forebuilding"]` keys before aiserver's validator is updated, the watcher rejects `status.json` as schema-invalid — which per W-C4 latches `front_door = "close"`. That's fail-closed but a self-inflicted front-door closure with no rule prohibiting the bad order. Fix: add an explicit schema-evolution subsection to the contract (validator-before-emitter, both the watcher←status.json edge and the steward←state.json edge) and correct the three citations.

F-2 (LOW, fix in text) — `/var/lib/forebuilding/counters.json` read predicate underspecified.
Reader is root `gsmon-status`; writer is the (potentially compromised) `forebuilding` account. Symlink exposure is covered by W-R6's blanket `O_RDONLY|O_NOFOLLOW|O_NONBLOCK` + `S_ISREG` rule (line 249), but unlike every other cross-account file there is no byte cap (state.json 4096, status.json 16384, hold 1024) and no fixed behavior for malformed/negative/non-int content. "0 when absent" also conflates pre-F1 absence with a post-F1 attacker deletion or garbage file. Fix: state a cap (e.g. 4096 B) and a fixed-word failure/alert path distinct from the pre-F1 zero.

F-3 (LOW, one sentence in text) — Counter-decrease path not covered.
W-C7's `counter_reset_same_boot` applies to drop counters; a same-boot decrease of `cred_mismatch_total` (or delete→0) has no stated rule. `delta > 0` self-heals on the next rise, so residual risk is a bounded hide window. Also worth stating plainly: this is a self-reported counter — a compromised forebuilding can simply never increment it; the alert serves honest misconfiguration (S12-R15), not forebuilding compromise. Say so once so nobody over-relies on it.

NOTES (non-blocking)
N-1 — Golden fixture has no invalid counterpart for the new key (e.g. `{"forebuilding": "reload"}` or `"stop"` with null `source_status_at`); the value enum is exercised for other units only. Suggest one `invalid_forebuilding_*` vector so the S4 reader tests the new key's enum.
N-2 — The two new vectors check out against the contract rules: non-null `source_status_at` with `restart`, `update_gate: "blocked"` consistent with the analogous `valid_bucket_s_stop_latched` / `valid_restart_required_unit` vectors, well under 4096 B, latch note matches the `stop:<unit>:<epoch>:<category>` format.
N-3 — New capability (steward stop/restart of `forebuilding.service` via `gs-svc`/`sudoers.d/gsstew`, 1-restart-per-24h cooldown, stop-at-limit) stays inside the already-accepted `state.json` blast radius (watcher SPEC §2, line 69: worst case through state.json = close front door, stop/restart a listed unit, block updates). `forebuilding` is correctly absent from the never-allowed list and from stfront's M1 special-casing; the heat-guard restart suppression targets `llm-chat` only, which is correct since the gate itself loads no model.

Item-by-item answers
1. Completeness: PASS. §1.6 items 1–2 landed — contract §1.3 keys + both values + gs-svc/sudoers mapping + cooldown (lines 169–180); §2.3 cgroup `(deleted)` scan includes `forebuilding` with the N3 PID-source/path/cap limits intact (line 340). v1.0 invariants (M1–M8, S-series, N-series, exclusion list) unmodified; the freeze-record delta section (lines 595–603) enumerates exactly the four claimed changes.
2. Golden examples: PASS with N-1. Counted 22 `state_json_cases` + 7 `file_predicate_cases` = 29, matching the delta's claim; all case names include the full v1.0 set plus exactly the two forebuilding vectors.
3. Watcher alignment: PASS. `units["forebuilding"]` with "not-found until F1, required_units at F1, validator first" (176–187); `drops.per_account` (196–199) routed to `drop_service` in W-R13 (530–531); `forebuilding.cred_mismatch_total` schema (221–223); `fb_cred_mismatch` raise/close and once-per-cycle rules (327–328, 406–407); Bucket P `egress.forebuilding.nft` + `p_units` drop-in/wants/tmpfiles (456, 462); `s_forebuilding` mismatch → latched stop (481); restart list includes `forebuilding` gated on `required_units` (612–614); changelog v0.12 (813–819).
4. New trust edges: adequate modulo F-1/F-2/F-3, as argued above.
