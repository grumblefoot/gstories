D6 Round 2 verification complete. All reads confined to the brief's file list (plus two in-repo corroboration reads: `castle/bailey/b1/inst` drift-flag names, `castle/bailey/b0_st_1.20.2_audit.md` §4 — no logs, qa-logs, .env, or SillyTavern data touched).

## Verdict: LGTM

All five Round 1 should-fix items are resolved cleanly in draft 0.2, and I found no regressions in the previously confirmed content. No remaining issue rises to should-fix; three non-blocking observations below.

## Item 1 — G3 §2.3 Transition A fail-closed handling: RESOLVED

- Failure handling is now explicit: A-step 4 (`G3_BUILD_SPEC.md:77-78`) states that if the `front` reload fails in A1, `set-mode` records the error, **keeps the reduced `front.json`**, and still completes A2–A3 (stop `bailey-st.service`, remove the `:8001` publish, remove `old_p_st` from `front_ports`/`egress.bailey.nft`) before exiting non-zero. That is exactly the fail-closed ordering R1 asked for — the route stays severed and converges to the reduced state; there is no rollback path that could re-expose a `basic` row on 8444.
- Re-entrancy: precondition at `G3_BUILD_SPEC.md:62` ("live state drifted … `set-mode` is re-entrant and converges the remaining steps") plus `G3_BUILD_SPEC.md:79` naming the exact R1 crash window (post-`instances.json` persist, pre-A2/A3) and the drift flags. I verified the cited flags are real: `front_upstreams_mismatch` and `extra_front_port` exist in `castle/bailey/b1/inst:1717,1748`; `mode_quadlet_mismatch` is introduced in `G3_BUILD_SPEC.md:97`.
- Host-wide restart impact is stated plainly at `G3_BUILD_SPEC.md:68` ("clears all users' in-memory sessions and terminates all in-flight 8444/8445 connections across the host"), with the ≤4-user quiet-window caveat, and echoed in Transition B step 6 (`:88`). This also absorbs R1's Item-2 observation.

## Item 2 — G3 §2.3-B whitelist step + §1 uniqueness: RESOLVED

- Step B8 (`G3_BUILD_SPEC.md:90`) adds the operator/Royal step to add `sillytavern` back to `/etc/gatehouse/whitelist.json`, with the inverse operator step now present on the A side at `:80`.
- Combined upstream uniqueness is noted at `G3_BUILD_SPEC.md:16`: `__post_init__` enforces `(address, port)` uniqueness across both maps, satisfied by the disjoint 18xxx/19xxx ranges by construction.

## Item 3 — G4 exception sanitization + error-path canary: RESOLVED

- `G4_BUILD_SPEC.md:36` mandates a catch-all wrapper on `main()` for **both** `g4_migrate_user.py` and `g4_disable_v01_account.py`, explicitly suppressing tracebacks and raw `OSError` messages, with the exact leak example from R1, emitting only a fixed error code, numeric `errno`, and aggregate counts.
- Offline canary extended at `G4_BUILD_SPEC.md:131`: deliberate error paths (missing source dir, unreadable file `EACCES`, symlink refusal) with canary strings in both file content **and** filename, asserting absence from stdout/stderr/logs on success and error paths.

## Item 4 — G4 target path + `--force-overwrite`: RESOLVED

- Target wording at `G4_BUILD_SPEC.md:51` is now the volume, not the host: named Podman volume `bailey_st_data`, "mounted at `/var/lib/st/data` **inside the oneshot container**", writing `default-user/` inside the volume, with an explicit parenthetical "(never writing into the host's `/var/lib/st/data`)". Matches the `-v bailey_st_data:/var/lib/st/data:Z` run line at `:56` and the `:ro,Z` verification pass at `:58`.
- `--force-overwrite` at `G4_BUILD_SPEC.md:59` is now clear-then-extract over exactly the 7 writable subdirs, leaving `settings.json`, `_errors`, `_css` untouched, so full-manifest equality stays 1-to-1; refuse-without-flag and clear-with-flag semantics are mirrored in the test list at `:131`. This also composes correctly with B1's `:84` settings seeding (idempotent, never overwrites).

## Regressions: none found

- G3 §2.2/§2.4 and the Transition B ordering that R1 confirmed are intact; A1 still uses `restore_on_fail=False`, B6 `strict=True`/`restore_on_fail=True`, B7 rollback unchanged in substance.
- G4 §4/§5/§6 (watcher/steward ordering warning, F1+F3→migrate→close→F2, Q10–Q12, rollback incl. the F2 interaction note) unchanged and still aligned with R1's Item-4 confirmation.
- Bonus corroboration: R1's external verification dependency (the 7-RW/RO folder list) is backed in-repo by `castle/bailey/b0_st_1.20.2_audit.md` §4, which lists the identical 7 writable subdirs and states 20 top-level `:ro` mounts covering all 23 RO template entries — so G4's "20 folders" list is consistent with the audit (and `HANDOFF.md:253` records 0 template changes between 1.20.1 and 1.20.2).

## Non-blocking observations (no edits required for LGTM)

1. `G4_BUILD_SPEC.md:36` mandates sanitization for both scripts, but the test list (`:131-132`) asserts error-path canaries only for `g4_migrate_user.py`; test item 2 (`:132`) for `g4_disable_v01_account.py` doesn't explicitly require a deliberate-error canary run. Worth one clause when the builder writes `test_g4.py`.
2. `G3_BUILD_SPEC.md:62,79` specify re-entrant convergence ("converges the remaining steps") generically rather than enumerating per-crash-point resume behavior; sufficient at spec level since `inst check` flags cover all three layers.
3. Standing R1 caveats carried forward, unchanged: the completeness of the RO/copy list against the actual SillyTavern checkout (off-limits here) and the claims at `front_server.py:372-375`/`front_main.py:174-175`/`uds-relay.py` remain owner/Royal confirmation items, not spec defects.
