W1.4.1 Round 1 review (Hermes cell, read-only, static; the 5 brief items checked against the exact files)

Verdict: LGTM with minor notes

Verified against files (each item, with references):

1. Spec & notes catch-up — PASS.
- SPEC.md:149-159 (W-R4): the user-bus query is gone; the rule is now the cgroup2 read of `user.slice/user-<uid>.slice/user@<uid>.service/app.slice/spm-postgres.service/cgroup.events` with `O_NOFOLLOW`/`S_ISREG`/512 B cap/strict `^populated ([01])\Z` and the full mapping to the active/inactive/not-found/failed triples.
- SPEC.md:867 (W-C4): now tests the cgroup2 `cgroup.events` clamp (unreadable/symlinked/oversized/malformed, down `user@<uid>.service`), no user-bus wording.
- SPEC.md:958-962 (Changelog `0.14`): records the replacement, `restarts` always `0`, the availability-only/crash-loop limits, and the delegated-subtree trust boundary.
- W1_NOTES.md:86-88 (discovery list): cgroup2 `cgroup.events` mapping with `availability-only` note; W1_NOTES.md:53 adds `pg_isready` run once by hand in the post-deploy checks, with the correct rationale (process presence ≠ DB readiness).
- Non-blocking finding: SPEC.md:67 (attacker table, "Taken-over service account" row) still says "`spm` user-bus query is time-bounded and clamped" — the last user-bus phrase in the spec outside the cited lines. It contradicts W-R4 and mildly undercuts the "a rebuild from the spec can't bring the old query back" goal. Suggest rewording that cell to the cgroup2 read. Not blocking: the normative sections (W-R4, W-C4, Changelog) are all correct.

2. Meaning & trust limits — PASS. SPEC.md:160-166 documents all four required points: `populated 1` = has processes, not healthy; a `Restart=on-failure` crash loop can read `active`; `restarts` always `0` (cgroup2 has no `NRestarts`) with an explicit ban on alerts built on `spm-postgres.restarts`; and delegated `user@<uid>.service` means a compromised `spm` can forge the cgroup, so `units["spm-postgres"]` is availability-only, never evidence `spm` is intact. This matches the implementation (`gsmon-status:592-597`, `restarts` hardcoded `0`) and the fail-closed mapping at `gsmon-status:599-627`.

3. Tests — PASS.
- Symlinked `unit_dir`: test_w1.py:391-402 (case 8b), exercises the `cgroup_dir.is_symlink()` guard at gsmon-status:572-573; the old comment at :379 now accurately describes case 8a (symlinked `cgroup.events` file, :379-389).
- Unit dir with no `cgroup.events`: test_w1.py:404-412 (case 8c) → falls through to the `user@` manager check → `inactive/dead`.
- `SPM_STDOUT_CAP_BYTES` removal asserted: test_w1.py:414-415.
- All 4 branches of `check_spm_linger_gate`: test_w1.py:1236-1256 — absent `[SKIP]` rc 0, no-linger `[SKIP]` rc 0, `[PASS]` rc 0, `[FAIL]` rc 1 (stderr).

4. No silent skip — PASS. w1_build.sh:140-167: explicit `[SKIP]` on absent `spm` (:152-155) and on missing `/var/lib/systemd/linger/spm` (:156-159), `[PASS]`/`[FAIL]` on the linger path (:160-166). Test overrides are gated on `W1_BUILD_LIB_ONLY == "1"` AND a non-empty `$2` (:145-147); in production `do_check` calls it with one argument (w1_build.sh:428), so even a stray `W1_BUILD_LIB_ONLY=1` in root's environment can't activate the overrides there — `getent passwd spm` and the real linger path are used. Failures propagate via `|| fail=1`.
- Non-blocking finding: ANSWERS item 4 asked to "say whether [lost linger] should be a failure instead." The implementation chose `[SKIP]` with rc 0 and a message that flags "lost linger is a fault on AMDServer" (:157). That satisfies the letter of the note, but `check` still exits green when linger is lost — the royal chat should make that call explicitly before the window.

5. Leftovers — PASS. `query_spm_postgres` signature is keyword-only `spm_pw`/`cgroup_root` (gsmon-status:587-591); the sole call site `collect_units` passes only `cgroup_root` (gsmon-status:706); repo-wide search finds no `_runner` parameter anywhere in gsmon-status (only `_default_runner`/`runner`, which are used), and `SPM_STDOUT_CAP_BYTES` appears nowhere except the negative test assertion (test_w1.py:415) and prose in ANSWERS/test comments. No broken call sites in tests (all `query_spm_postgres` calls use the new kwargs).

Belief (not verified): the symlink guard semantics are correct for the threat model — the cgroup path is root-writable territory only below `/sys/fs/cgroup` itself, and `O_NOFOLLOW` + `is_symlink()` on the unit dir closes the swap path; consistent with the fail-closed philosophy elsewhere in W-R4.

Scope note: static review only per the read-only brief; I did not execute `test_w1.py` (77/77 was already evidenced for `74f50016` in ANSWERS.md:8-9). The two non-blocking notes (SPEC.md:67 stale phrase; lost-linger PASS-not-FAIL decision) can be folded into the claude-goldfish final round without holding up the merge.
