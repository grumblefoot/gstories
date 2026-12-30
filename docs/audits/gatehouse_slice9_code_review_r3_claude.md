# Gatehouse slice 9: cross-family security review, round 3

A2 and R2-N1 to R2-N4 are all fixed. No Blocking or Should-fix items remain in slice 9, and I found no regressions.

**Not verified:** I only had file reading and search. I didn't run the tests, see a diff or compute the embedded hashes. `test_embedded_source_and_wheel_manifests_in_installer` checks the source hashes, so it must pass before hand-off.

## Results

| Item | Result |
|---|---|
| **A2. Symlink swap** | **Fixed.** Both `cp` calls now follow links (`gatehouse-install.sh:158`, `:165`), so a late swap can only change the content copied, and the hash check covers that content. `:169` refuses any staged entry that isn't a file or folder, before hashing. Source, wheels and units are all installed from `$STAGE` (`:177-183`, `:365`). |
| **R2-N1. Egress check** | **Fixed.** Only an optional `counter` may stand between the account and `drop` (`check-egress.sh:20`). Destination-only drops, and `accept` rules with "drop" in a comment, are refused. The pattern fits the `counter drop` rules in `amdserver/e8/h1/egress.nft`, with names or numeric UIDs. The header comment is correct. |
| **R2-N2. Override paths** | **Fixed.** Both `system.control` folders are watched whole, and the three missing runtime folders are added (`gatehouse-install.sh:283-290`). `_hash_folder` covers subfolders, so whole unit files and drop-ins there are both seen. |
| **R2-N3. Path test** | **Fixed.** The test compares the exact path of all 14 optional entries and the three egress files (`test_slice9_review_fixes.py:501-528`). |
| **R2-N4. Docstring** | **Fixed.** It names the session cookie (`sessions.py:70`), which matches the call at `:224`. |

## Notes (not blocking)

- **R3-N1. The swap test depends on argument order** (`test_slice9_review_fixes.py:704`). The fake `cp` only swaps when the source is its second argument.
  - **Effect:** It works for today's `cp -- SRC DST`. If someone restores `cp --no-dereference -- SRC DST`, the source becomes the third argument, no swap happens and the test still passes. The check at `:169` would still protect the installer.
  - **Fix:** Match the source in any position, and assert `target.is_symlink()` after the run to prove the swap happened.
- **R3-N2. Some systemd override paths are still unwatched.** `/run/systemd/transient` and `/run/systemd/generator.early` take priority over `/etc/systemd/system`. Drop-ins under `/usr/local/lib/systemd/system` and `/usr/lib/systemd/system` also apply. Writing to any of these needs root, so this is only extra detection for later.

## Still open outside slice 9

Plan G1 still runs the installer from `~/staging-gh/` after hashing it (`12_plan_E7b_G1_deploy.md:58-61`). Anyone who can write there could swap the installer after the hash check and bypass every check inside it. The brief leaves this to the royal chat. **Before G1 runs, the plan must copy the installer to a root-owned path, then hash and run that copy.** This verdict doesn't cover that step.

VERDICT: LGTM
