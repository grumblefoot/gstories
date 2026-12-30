Review complete. Read: the brief, `docs/reviewers/security-architect.md`, `docs/audits/forebuilding_spec_r1_hermes.md`, `castle/forebuilding/SPEC.md` (v0.2), `castle/forebuilding/PLAN.md` (v0.2), `docs/specs/S12_model_scheduler.md` (v0.2), `amdserver/e8/h1/egress.nft`, `castle/bailey/b1/egress.nft.patch`. All claims below verified against those files; beliefs-from-experience are marked as such.

VERDICT: LGTM with minor notes. Every Round 1 finding is addressed at the text level, concretely and in both documents. What remains is three nits (two build-time details, one changelog hygiene), none blocking.

ROUND 1 DISPOSITIONS

B1 — RESOLVED. SPEC §6.2 now states one exact position ("immediately above `meta skuid \"spm\"`'s accept rule"), the rebase anchor ("after G1, and after B1 if Bailey is already deployed"), and the rationale that this sits above both the `spm` and `@bailey_uids` blocks. I traced the resulting rule order against `amdserver/e8/h1/egress.nft:34-36` and `castle/bailey/b1/egress.nft.patch:17-24` (Bailey's block inserts after the `gsmon` drop, i.e., below `spm`): uid 986 hits the `@forebuilding_channels` accept for `20000` before its own drop; each `bu-*` reaches only its `20000+N`; all others eat the unconditional `20000-20199` drop; `forebuilding` reaches only `:8081`; F1's kept `:8081` direct access still works for rollback. The IPv6 `ip6 daddr ::1 tcp dport 20000-20199 counter drop` is present (and the F3 `::1` `:8081` drop too). `check-egress.sh` (SPEC §6.1 note, PLAN F1:50-51) now asserts position strictly before `meta skuid "spm"`, before `@bailey_uids` if present, and before `oifname "lo" accept` — the exact fix requested. Ordering also survives a later B1 rebase (its insertion point stays below the forebuilding block).

S1 — RESOLVED. `/run/forebuilding/drain` is written atomically by `drain` (§4.1), checked at startup so a restart during `llm-switch.sh` comes back `draining` (§2), and unlinked only after `reopen`'s gate-side `/health` pass (§4.1). Normal startup (no marker) gates admission on backend `GET /health` with a 2 s background probe (§2). S12-C12 in PLAN F1 explicitly tests "stays draining across a simulated daemon while marker exists." Boot-scoped `/run` lifetime is right — a cold reboot after a failed swap starts clean via the health gate.

S2 — RESOLVED. `/etc/tmpfiles.d/forebuilding.conf` replaces `StateDirectory=`/`RuntimeDirectory=` (§5.1:413, §6.1 note 543-546: "NOT StateDirectory=/RuntimeDirectory=, which would reset group ownership"), giving `/var/lib/forebuilding` `2750 forebuilding:gsmon` setgid, `counters.json` `forebuilding:gsmon 0640` via inheritance, `events.jsonl` `0600`. PLAN F1:52-54 lists the exact tmpfiles lines. Both docs covered; R15 watcher read path now actually works.

S3 — RESOLVED. `sd_notify("READY=1")` over `$NOTIFY_SOCKET` is a named F1 deliverable with a test ("`READY=1` datagram sent to mock `NOTIFY_SOCKET`", PLAN F1:46, 90-91); §2 describes the send point; unit has `Type=notify` and explicit `TimeoutStartSec=30` (§6.1:508,518). Sensible interaction: READY is sent after listeners bind, independent of the async backend-health probe, so a slow 180 s model load can't stall the `After=` chain past 30 s. `AF_UNIX` is already in `RestrictAddressFamilies`.

S4 — RESOLVED. `inst migrate <u_id>` / `--all` is specified end-to-end in SPEC §7 (fresh token → `channels.json` + nft element + `reload_channels`; secret replacement; `-T,<p_fb_chat>` re-render; restart; health verify; per-instance rollback to `-T,8081` + `llm_chat.key` valid only pre-F3) and in PLAN F2 deliverables with offline-test coverage. F3's precondition ("all active Bailey instances ... verified routing through forebuilding") now has the mechanism it depends on.

S5 — RESOLVED. PLAN adds increment F2b (out-of-repo SPM change, reviewed separately, pinned revision, own checks and rollback). SPEC §8's R9 row is honest: "production effect ... activates when SPM emits the header (PLAN F2b)", and §1.3 states the pre-F2b tests use explicit headers. The traceability overstatement from Round 1 is gone.

N1 — RESOLVED. §3.3 item 6: client disconnect cancels queued (removed from queue) and dispatched (backend transport aborted) calls; PLAN F1 framing/cancel tests cover both. Abort accounting defined: `partial_usage_calls` + streamed completion chunks, `prompt_tokens` unchanged, exact totals kept distinct (§3.3, §5.3).
N2 — RESOLVED. Fixed-word journal warning on 401 in §3.2 (`channel_cred_mismatch instance_id=<id> port=<port>`, never the token); F5-activation of ntfy stated.
N3 — RESOLVED. PLAN §1 "Standard deploy-window discipline" applies Interface 4 hold, active-only `user@<uid>` restart, `gatehouse-front` try-restart, and Interface 3 baseline refresh to every increment F1–F4, not just F5.
N4 — RESOLVED. §1.4/§3.1: excess connections closed immediately on accept (uds-relay precedent), plus an F1 test.
N5 — RESOLVED (accepted as designed). §1.3 parenthetical states the bounded window, the empty-interactive-tier precondition, and the cheap daily-ceiling second layer.

NEW FINDINGS

Note 1 (memory vs. limits, design detail for F1 implementation — believed from experience, verified only as a bound arithmetic): worst-case concurrent buffering is `max_conns_total=64 × max_body_bytes=32 MiB = 2 GiB` against `MemoryMax=512M`. A few compromised instances (8 conns each × large bodies inside the 30 s body timeout) could OOM-kill the gate into a restart loop instead of being queued — a self-inflicted availability path via the limits as written. Fix is cheap either way: state in §3.1/§3.3 that request bodies are streamed to the backend without full buffering (responses already stream), or bound total in-memory bytes well under 512M. Not a spec contradiction; just pick one and say it.

Note 2 (cosmetic ownership contradiction): in the setgid `2750 forebuilding:gsmon` dir, files inherit group `gsmon`, so `events.jsonl` listed as `forebuilding:forebuilding 0600` (§5.1:416) and the drain marker as `forebuilding:forebuilding 0640` in the `forebuilding:root` `/run/forebuilding` dir (§5.1:418) each need an explicit chgrp (legal for the owner) or the table should just state the inherited groups. Harmless at those modes; state intent so `check` tests aren't written against a state the daemon never produces. Also §5.1's "present only during `forebuilding-swap`" for the drain marker should read "until a successful `reopen`" — after a crash it outlives the swap process (that's the point of S1).

Note 3 (changelog hygiene): PLAN.md v0.2's header says it incorporates "S1, S3–S5, N2–N3", omitting S2 (its tmpfiles deliverable is in fact included) and N1/N4 (tests included). Round 3 auditors will grep this line; make it "all" or list fully.

CHECKLIST VERDICTS

1. B1 egress placement/check: fully met (see disposition; also checked F3/F4 rule deltas and the reverse-order deploy case — consistent).
2. S1 drain persistence + startup health gate: fully met in both SPEC §2/§4 and PLAN F1 deliverables + S12-C12 test.
3. S2 tmpfiles `gsmon` / S3 `sd_notify`+`TimeoutStartSec=30`: fully met in both SPEC and PLAN.
4. S4 `inst migrate` / S5 F2b R9 tracking: fully met; matrix annotation is now honest.
5. N1–N5 + regressions: all resolved; the only new items are Note 1–3 above. I specifically re-checked for regressions introduced by the fixes: the F3 drop placement (above `spm`, after `forebuilding` drop) catches `spm`/`bu-*`/root before any accept; `READY=1` before health-pass is deliberate and safe with the marker logic; the setgid fix doesn't leak counters content to `gsmon` beyond the intended `0640` counters file; no new cross-account reach or content-logging path found.

What's already good — don't spend more effort here: the single-placement wording with its parenthetical reachability argument, the check-egress ordering assertions matching Bailey's stronger pattern, drain marker semantics (boot-scoped `/run`, gate-unlinked only on health pass), the F2b pinned-revision follow-up with clean rollback (missing header = interactive), and the per-increment Interface 3/4 deploy discipline. The design is buildable as written.
