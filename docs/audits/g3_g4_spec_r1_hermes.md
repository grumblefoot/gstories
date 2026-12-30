D6 Round 1 review complete. All reads confined to the brief's file list (front_server.py only at 125–145, 235–255, 995–1070).

## Verdict: LGTM with changes

No blockers. Five should-fix items and a few noted observations, priority order below.

## Item 1 — G3 Gatehouse & network accuracy: CONFIRMED (in-scope claims)

Every in-scope claim in `castle/bailey/G3_BUILD_SPEC.md` §1 checks out against the actual code, and the line cites are precise:

- `_API_ROUTES` = exactly `POST /v1/chat/completions` + `GET /v1/models` — `front_server.py:127-132`. `has_keyed_service` requires a `keyed_api`-kind service — `front_server.py:135-138`, enforced at `:1044-1045`.
- 8444 fail path for basic users: `_proxied_port` refuses `no_service` without the whitelist service (`:1010-1011`) and `unavailable/service_down` with no `user_upstreams` entry (`:1017-1019`). Spec's claim that a basic user still carrying `sillytavern` in the whitelist sees `service_down` (not `no_service`) until the operator step is accurate.
- 8445 mechanics: key verify `:1038-1040`; `chat_slot` for `chat_completions` only, `nullcontext` for `models` (`:1048-1050`); forward to `spm_upstreams[user_id]` `:1053`; `watch_client=True` `:1062`; `busy/key_in_use` `:1064-1065`.
- Independent maps: `user_upstreams`/`spm_upstreams` are separate config fields (`:238, :241`); a basic user in `spm_upstreams` alone is legal. One nuance the spec doesn't state: `__post_init__` (`:249-251`) enforces uniqueness across both maps combined — harmless for bailey's disjoint 18xxx/19xxx port scheme, but worth a sentence.

Accepted-as-claimed but outside my permitted read: `front_server.py:372-375`, `front_main.py:174-175`, the `egress.nft.patch` firewall quotes, and the `uds-relay.py MAX_CONNS=32` / abort-on-disconnect behavior.

## Item 2 — G3 set-mode: good ordering, one gap

The fail-closed sequencing is correct in both directions: sever the front route before stopping SillyTavern (A1), open firewall before anything listens but expose at front.json only last (B3→B6), `restore_on_fail=False` on the freed `p_st` restart so a dead port is never re-exposed, `bailey_st_data` preserved, settings seeding idempotent, open 8444 sessions explicitly handled (front restart kills in-flight + clears sessions; later requests refused).

- Should-fix 1 (G3_BUILD_SPEC.md:64-77): Transition A has no failure/rollback specification — only Transition B has step 7. A crash after A1's `instances.json` persist but before `front.json` regeneration leaves a live 8444 route to a row already marked `basic` (fail-open at the front layer until someone runs `inst check`, which would catch `mode_quadlet_mismatch` only after A2). Specify an A-side rollback mirroring B7, and/or make `set-mode` resumable/re-entrant on a mid-transition row.
- Should-fix 2 (G3_BUILD_SPEC.md:79-86, minor): Transition B omits the operator whitelist step to re-add `sillytavern` (A step 4 has the inverse). Without it, 8444 returns `no_service` forever on a correctly promoted instance.
- Observation: restarting `gatehouse-front.service` cuts *all* users' in-flight 8444/8445 streams and sessions, not just the target user's (the spec's own words at :68 say "any in-flight 8444 connection"). Acceptable at ≤4-user household scale in a quiet window; recommend stating it plainly so nobody is surprised.

## Item 3 — G4 blind copy (g4_migrate_user.py §2.1): solid design, three should-fixes

The E-D4 core is genuinely well thought out: hash-only output including `sha256(relpath)` so filenames never print (G4:34-35); streams bytes through `hashlib` only; symlink/FIFO/device/setuid/`..` refusal on both source walk and tar members (:38, :54); refuses an active or non-stopped target and non-privileged mode (:53); never touches the RO library or `settings.json` (:47-49); extraction as `10002:10002` in a locked-down oneshot (`--network=none --cap-drop=ALL --read-only no-new-privs`) so files land owned by the instance subuid with the volume's `:Z` MCS label (:54-56); independent read-only verification pass with bit-for-bit manifest equality (:57). Hashing the relpath also means the `.jsonl` log (0600) is leak-free. Consistent with plan 15 §3.2 "copy, count and hash only."

- Should-fix 3 (G4_BUILD_SPEC.md:27-35, 130): the spec promises zero filenames in stdout/stderr/logs but never mandates exception sanitization. Python `OSError`/tracebacks embed full paths (`[Errno 13] Permission denied: '/var/lib/st/data/<handle>/chats/<chat name>.jsonl'`) — that is a content/filename leak straight into journal and terminal. Require: catch-all wrapper emitting only an error code + counts; and extend the offline canary test (:130) to trigger deliberate errors (missing dir, unreadable file, symlink refusal) and assert canary filenames absent from stderr/logs, not just success-path output.
- Should-fix 4 (G4_BUILD_SPEC.md:50): target-path wording is ambiguous and dangerous: "the destination Bailey instance's rootless `bailey_st_data` Podman volume under `/var/lib/st/data/default-user/`". `/var/lib/st/data` is the *host* v0.1 root — the same tree the source lives in (:38). `/var/lib/st/data` is only the *in-container* mount point. A builder reading this literally could write into host v0.1 territory. Reword to: "the instance's named volume, mounted at `/var/lib/st/data` inside the oneshot container; subdirectory `default-user/` inside the volume."
- Should-fix 5 (G4_BUILD_SPEC.md:57-58): `--force-overwrite` semantics are under-specified. Tar extraction merges; the verification pass compares full manifests over the same 7 dirs — a re-run with pre-existing files produces a merged target whose manifest can never match the source, failing non-zero mid-merged-state. Either define `--force-overwrite` as clear-then-extract for the 7 subdirs, or change verification to "every source-manifest entry present and equal in target."
- Verify-claim (not fixable here): the 7-dir writable list and the 20-folder RO list against SillyTavern 1.20.x `USER_DIRECTORY_TEMPLATE` cannot be checked — the SillyTavern checkout is off-limits per the reviewer rules. In particular, confirm no user-created persona avatars/worlds/cards live in excluded dirs; the spec's mitigation (pre-add to `/var/lib/bailey/library` via `st_add_content.sh`, :48) only works if the list is complete. Owner/Royal confirmation item.

## Item 4 — G4 close, F1/F2/F3, rollback: aligned

- §4 vs plan 15 §4: all four plan duties covered (stop/disable, firewall+ACL close, unread retention, watcher/steward contract change). The ordering warning at G4:103 — drop the 5 retired units from watcher/steward *before* stopping them — is exactly right and mirrors the S12-R20 contract-change pattern; the check matrix (:106-110) is stronger than the plan's (adds `UnitFileState=disabled`, host-level `ss -tln` incl. `:8001`, tailnet probe, and gatehouse-side `inst check`).
- §5 vs plan 15 §6 item 4 / S12-R16: the recommended order F1+F3 → migrate → close → F2 is sound. The close→F2 window introduces no *new* bypass (shared `spm` is stopped; direct 8081/8082 reachability from a local foothold is the pre-existing condition F2 closes, matching S12-C10's threat position), and it avoids wiring the doomed `spm` account through F1. Both options correctly brought to the owner as Q12, and the rollback note at :140 correctly flags that post-F2 rollback of 8000 requires also rolling back F2 or wiring `spm` through F1 — the exact F2-rollback interaction trap.
- §3 vs plan §3.3/§6: bulk-import mechanism, rate caps, user-visible behavior, trade-off statement, and the owner-first numbers-only benchmark protocol satisfy the plan's "records how long a rebuild takes and what the user sees." Q10/Q11 map cleanly to the plan's open items; the "keep cold, export nothing, owner deletes after 14–30d soak" recommendation respects S11 isolation.
- Rollback §6 re-enables linger + all 5 units in dependency order and relies only on never-deleted data. Consistent with plan §5.

## Item 5 — Summary

Ship-ready after five edits: (1) G3 §2.3 Transition-A rollback/re-entrancy; (2) G3 §2.3-B whitelist operator step; (3) G4 §2.1 exception sanitization + error-path canary test; (4) G4 §2.1:50 target-path reword; (5) G4 §2.1:57-58 `--force-overwrite` semantics. Plus one verification dependency outside this repo (SillyTavern directory-template list) and one accepted-as-claimed note (front_server.py:372-375 / front_main.py:174-175 / b1 egress patch were outside my authorized read scope).
