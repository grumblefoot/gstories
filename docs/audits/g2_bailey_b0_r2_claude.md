# D6 security re-check: Bailey B0, round 2 (commit `6079106`)

## Verdict: **Not ready**

There are two blockers, both in `b0_setup_host_stores.sh`. Neither lets an attacker in, because the script fails closed. However, `apply` will almost certainly abort on a real image store, and `rollback` then refuses to clean up. Both fixes are a few lines. The round 1 trust problem (finding 1) is properly fixed.

**Limits of this review**
- I only read files; I ran nothing and checked no hashes, so the Elephant or owner must verify those.
- My tools couldn't leave this worktree, so I couldn't check the system SELinux tools, a real Podman store or the SPM `Containerfile`.
- I read the working files, not the commit itself. The session's git snapshot shows no changes to tracked files.
- *(From experience)* marks claims not proven by files here.

## Blocking

### 1. The write-permission check rejects every real overlay store
**Where:** `castle/bailey/b0/b0_setup_host_stores.sh:142`

- `find "${IMAGESTORE}" -perm /022` has no file-type filter, so it also tests symlinks. On Linux, symlinks always show mode `0777`, and `chmod -R` doesn't change them.
- *(From experience)* Podman's overlay driver creates a symlink per layer in `overlay/l/`, and image contents include many more.
- `apply` would therefore load the images, then fail with "group/world-writable entry". `check` would fail too.
- The tests miss this because the stub Podman creates only one directory and one JSON file (`test_b0.py:116-126`). The recorded rehearsal describes the `chmod` and running an image, not this check.

**Risk:** the owner is pushed to edit a root security check in the middle of a deploy window.

**Fix:** use `find "${IMAGESTORE}" ! -type l -perm /022 -print -quit`. Add a symlink to the stub store, plus a test that a genuinely writable file still fails.

### 2. A failed `apply` can't be rolled back
**Where:** lines 401-407, with 298-301 and 328

- `apply` creates an empty library directory before loading images. If it then fails on an image ID or permissions, `rollback` runs the strict library check, finds files missing and refuses.
- If seeding stops partway, `apply` also refuses, because the library is non-empty. Neither command can then recover.

**Risk:** an image rejected for a wrong ID stays in the shared store, and the only way out is a manual root `rm -rf`. Blocker 1 leads straight here.

**Fix:** have `rollback` refuse only on extra or altered files, and allow missing ones. Test rollback after a wrong image ID and after partial seeding.

## Should fix

### 3. Repeat runs probably fail on the SELinux rules
**Where:** lines 239-251, 411-413

- *(From experience)* `semanage fcontext -a -e` reports a duplicate as "Equivalence class for … **already exists**". The script accepts only "already defined", so a leftover rule would stop `apply`.
- Rollback still hides all `semanage -d` errors, so leftovers go unnoticed.

**Fix:** query existing rules with `semanage fcontext -l -C`, and accept one only if its target matches. Report deletion failures.

### 4. The `nobody` check may fail because of the current directory
**Where:** line 156

*(From experience)* GNU `find` can exit with an error if it can't return to its starting directory. That is likely when `nobody` runs it from a root-only folder, which is where the script is meant to live.

**Fix:** `( cd / && runuser -u nobody -- find … )`.

### 5. Rollback may stop on a busy mount
**Where:** line 409

- *(From experience)* root Podman can leave `overlay/` bind-mounted onto itself. `--one-file-system` doesn't skip a mount on the same filesystem, so `rm` would delete the contents and then fail as "busy".
- The SELinux cleanup after it would never run.

**Fix:** before deleting, find mounts under the two fixed store paths, unmount them, and stop if any remain.

### 6. The root-only path has no recorded run
The tests run as non-root with a stub, and the recorded rehearsal was a separate rootless exercise. Ownership, SELinux and `nobody` checks are all skipped when not root.

**Fix:** run `apply`, `check`, a failed `apply`, `rollback` and a second `apply` as root in a disposable Fedora VM with SELinux enforcing. Record the results in `HANDOFF.md`. This also settles items 3 to 5.

### 7. The hashes the owner must check aren't recorded
The script header (lines 3-5) relies on owner-verified hashes, but the B0 entry in `HANDOFF.md` doesn't give them for the setup script, seeder or two manifest files.

**Fix:** record all four with the final reviewed commit.

## Round 1 findings

| # | Status | Evidence |
|---|---|---|
| 1. Image trust | **Resolved** | Committed list with exact names; root-only copies are hashed, then loaded; IDs checked in `apply` and `check`. IDs match across script, tests and `HANDOFF.md` |
| 2. Store readability | **Partly** | `chmod` is right and a second-store rehearsal is recorded, but the check is broken (blocker 1) |
| 3. Relabelling live users | **Resolved** | Not recursive; `apply` refuses a non-empty `users` |
| 4. Library checks | **Resolved** | Missing manifest, extra files, symlinks, owners and modes all fail |
| 5. SELinux errors | **Partly** | Types are now compared; error matching is doubtful (item 3) |
| 6. npm checks | **Resolved** | Real `if … exit 1` tests |
| 7. Environment paths | **Resolved** | Overrides ignored when root |
| 8. Rollback protection | **Partly** | All requested guards added, but they cause blocker 2 |
| 9. Behaviour tests | **Partly** | All five requested cases exist; the stub store is unrealistic |
| 10. Build network | **Resolved** | `--network=none` |
| 11. File modes | **Resolved** | `a+rX,go-w,a-s` |
| 12. Manifest comparison | **Resolved** | `cmp` added |
| 13. Duplicate names | **Resolved** | Refused and tested |
| 14. Script integrity | **Partly** | Procedure documented; hashes missing (item 7) |
| 15. Symlink tests | **Resolved** | All three cases added |

## Notes

- **8. Temporary space:** `mktemp -d` normally uses `/tmp`, which is often held in memory on Fedora. Use a root-only directory under `/var/tmp` for the image copies.
- **9. Manifest overrides:** root can still pass `--images-manifest` or `--manifest`. The pinned IDs limit the first, but the second can weaken the rollback guard. Accept both only in test mode.
- **10. SELinux coverage:** also check `overlay-layers`. `restorecon -d` *(from experience)* means "show matching rule", not "directory only". It is harmless here, but plain `restorecon -F` is clearer.
- **11. Weak test assertions:** several tests accept any non-zero exit. Assert the expected error text, so an unrelated failure can't pass.
- **12. Missing manifest in the build:** `b0_build_images.sh:130` silently skips the comparison if the committed manifest is absent. Make that an error.

## Already good enough

The image trust chain, input pinning, SillyTavern image hardening, seeder and library scope need no more work.

## Before round 3

Fix 1 and 2, then do the VM run in item 6, since it tests what reading can't. Round 3 can be limited to the setup script, its tests and the `HANDOFF.md` entry.
