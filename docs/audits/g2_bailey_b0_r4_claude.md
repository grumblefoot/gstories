# D6 security re-check: Bailey B0, round 4 (commit `a9a70ea`)

## Verdict: **LGTM with changes**

There are no blockers, and the code and hash list are ready as they stand. The one change is to the rehearsal steps in `HANDOFF.md`: as written, they never test recovery from a half-finished `apply`. It's a text-only fix that changes none of the seven hashed files, so it doesn't need a round 5.

**Limits of this review**
- I only read files. I ran no tests, so the 11/11 pass is the builder's claim.
- I computed no hashes. The Elephant or owner must confirm them.
- I read the working files, not the commit itself. The session's git snapshot shows no changes to tracked files.
- *(From experience)* marks claims about system tools that the files here don't prove.

## Must change before the rehearsal

### 1. The "deliberately failed `apply`" stops before it does anything
**Where:** `castle/bailey/HANDOFF.md:112`

- The listed order is `apply`, `check`, failed `apply`, `rollback`, then `apply` and `check`.
- After the first good `apply`, the library is full. The next `apply` is therefore refused straight away (`b0_setup_host_stores.sh:358-361`), whatever fault you planted.

**Risk:** the rehearsal passes, but rollback from a partial install has never been tried with real root, Podman and SELinux. The first real test would be a failure on the live host.

**Fix:** use this order:
1. Run `apply`, `check`, then `rollback`. Confirm that no mounts or local SELinux rules remain.
2. Run `apply` with `--st-archive` pointing at any wrong regular file. The images load, then the seeder rejects the archive's hash, which leaves a real partial install.
3. Run `rollback`, and confirm the same two things.
4. Run `apply`, then `check`.

**Cost:** one extra `rollback`, plus one failed `apply` that reloads the images.

## Focus items

| # | Item | Status | Evidence |
|---|---|---|---|
| 1 | `unmount_under_path` | **Resolved** | Lists all mounts and matches the exact path or `path/`, so similarly named siblings are safe (line 323). It unmounts the deepest first. There is no `\|\| true`, and a missing `findmnt` or failed `umount` stops the script before `rm`. `rollback` always calls it for both paths (473-474) |
| 2 | Atomic seeder writes | **Resolved** | The temporary file is outside the library, in its parent directory, and is set to `0644` before `os.replace` (lines 159-168). `.migrated` is written directly, but it is empty, so it can't be truncated |
| 3 | Unmount test | **Resolved, with a gap** | Covers a mount that stays (rollback refuses, store kept) and one that clears (rollback succeeds). See note 2 |
| 4 | Hashes and rehearsal | **Format resolved** | All seven are 64 lowercase hex characters. The three archive hashes match `images.sha256`, and the library manifest has 160 well-formed entries. The rehearsal needs the change above |

## Notes (not blocking)

- **2. The test wouldn't catch the old bug.** The stub `findmnt` ignores its arguments, so going back to `findmnt -R PATH` could still pass. When you next edit the tests:
  - Make the stub reject anything except `-rn -o TARGET`.
  - Add a sibling mount such as `imagestore-other`.
  - Assert that `/` and the sibling are still in the mount list afterwards.
- **3. A hard kill can leave a stray file.** A kill during seeding can leave a `.seed-*` file in `/var/lib/bailey`, which `rollback` doesn't remove. It is public stock content outside the library, so it is harmless and can be deleted by hand.
- **4. Power loss is not fully covered.** *(From experience)* Without `fsync`, a power cut just after the rename could still leave a damaged file. `check` would catch it and `rollback` would refuse, so it fails safely.

## Next step

Correct the rehearsal text, have the Elephant or owner run `sha256sum -c` on all seven files, then run the rehearsal on a disposable Fedora VM. It must pass before B0 is relied on in the deploy window.
