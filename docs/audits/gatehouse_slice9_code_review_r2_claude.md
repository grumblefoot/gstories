# Gatehouse slice 9: cross-family security review, round 2

A1, A3, N1, N3 and N4 are fixed. A2 is only partly fixed: `--find-links` is gone, but a file can still be swapped after it has been verified. That leaves one Should-fix and no Blocking items.

**Not verified:** I only had file reading and search. I didn't run the tests, compute the embedded hashes or see a diff. The A2 finding rests on documented GNU `cp` behaviour, which I didn't run here.

## Round 1 findings

| Item | Result |
|---|---|
| **A1. Watcher start check** | **Fixed.** `ExecStartPre=` is gone, and `PrivateNetwork=yes` and `RestrictAddressFamilies=none` remain (`gatehouse-watcher.service:26-27`). `home` and `front` keep their checks and have no private network namespace. |
| **A2. Unverified files** | **Partly fixed.** Pip now gets the nine exact wheel paths with `--no-index --no-deps`, so an added `.html` has no effect. The swap attack is still open (below). |
| **A3. Unit overrides** | **Fixed.** All 12 new paths are present and correct (`gatehouse-install.sh:280-292`). A missing parent folder counts as absent, and any other read error stops the heartbeat, which alerts. |
| **N1. Egress check** | **Fixed.** A lone `accept` and a partial UID are both refused. The pattern fits the `counter drop` style of `egress.nft`, with names or numeric UIDs. |
| **N3. Contract wording** | **Fixed.** `CONTRACT.md:227` matches `sessions.py:222-224`, including the label. |
| **N4. Duplicate parameter** | **Fixed.** The new case has nine parameters, so it passes the count checks and reaches the duplicate check (`home_channel.py:191`). |

## Open finding

### A2 (remaining). Should-fix: a symlink swap still gets past verification
- **Where:** `gatehouse/deploy/gatehouse-install.sh:156-157` and `:163-164` (copies), `:168-171` (hash check), `:174-180` and `:363` (installs)
- **Problem:** The symlink test and the copy are separate steps. `cp --no-dereference` copies a symlink as a symlink, and nothing checks the copies' file type afterwards.
- **Failure:**
  1. An agent that can write to `~/staging-gh/` swaps a file for a symlink between the test and the `cp`. The link points to a correct copy that the agent controls.
  2. `$STAGE` now holds that symlink. `sha256sum` follows it, sees the correct content and passes.
  3. The agent changes the target. `install` or pip follows the link and installs the new content as root.

  The first swap has a short window but can be retried across about 40 files. After that, the wait for pip or the unit install gives plenty of time. The `0700` folder doesn't help, because the target is outside it.
- **Fix:**
  - Drop `--no-dereference` from both `cp` calls. `cp` then always writes a regular file, and the hash check covers its content.
  - Before the hash check, refuse anything in `$STAGE` that isn't a regular file or folder.
  - Add a test that puts a fake `cp` in `PATH`, which swaps the source for a symlink before calling the real one. The current test only changes files before the run, so it can't catch this.
- **Also still open from round 1:** Plan G1 runs the installer itself from `~/staging-gh/` after hashing it (`12_plan_E7b_G1_deploy.md:58-61`). Swapping the installer bypasses every check inside it. Copy it to a root-owned path, then hash and run that copy. This is a plan edit, needed before G1 runs.

## Notes (not blocking)
- **R2-N1. Narrow drops pass the egress check** (`check-egress.sh:20`). A rule that drops only one destination, or an `accept` whose comment contains the word `drop`, also matches. Requiring `meta skuid X counter … drop` with nothing else in between would prove a final drop. The header comment (`:3-4`) still describes the old check.
- **R2-N2. Some override paths remain unwatched.** A whole unit file in `/etc/systemd/system.control/` takes priority over the one in `/etc/systemd/system/`, and only the `.service.d` folders there are watched. The runtime drop-in folders for `egress-rules`, `gatehouse-.service.d` and `service.d` are also missing. Watching both `system.control` folders whole would cover most of this.
- **R2-N3. The drop-in test checks labels, not paths** (`test_slice9_review_fixes.py:496-513`). A mistyped path would pass.
- **R2-N4. Outdated docstring** (`sessions.py:70`). It still says "an internal secret"; the input is the session cookie value.

I found no other regressions in the changed files.

VERDICT: CHANGES_REQUIRED
