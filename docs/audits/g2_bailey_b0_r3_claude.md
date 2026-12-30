# D6 security re-check: Bailey B0, round 3 (commit `78c5f7b`)

## Verdict: **LGTM with changes**

Both round 2 blockers are fixed, and I found no new way in for an attacker. Two small changes are needed before deploy:
- The recorded hash for the setup script is invalid.
- The new unmount step in `rollback` probably never finds the mount it was written for.

**Limits of this review**
- I only read files. I ran no tests and computed no hashes, so the Elephant or owner must verify those.
- I read the working files, not the commit itself. The session's git snapshot shows no changes to tracked files.
- *(From experience)* marks claims about system tools that files here don't prove.

## Must change before deploy

### 1. The setup script's recorded hash is one character short
**Where:** `castle/bailey/HANDOFF.md:108`

- The value `3cc6c05d…3e4dc62` has 63 hex characters, and a SHA-256 has 64. The other six in that list are the right length.
- This is the script that runs as root. Its header (lines 3-5) relies on the owner checking this hash.

**Risk:** the owner's check can't pass. The danger is that they wave it through as a typo, and a tampered script would get through the same way.

**Fix:** recompute the hash from the final commit; don't guess the missing character. Fixing item 2 changes the script, so do this last. Check all seven with `sha256sum -c`.

### 2. The unmount step probably does nothing
**Where:** `castle/bailey/b0/b0_setup_host_stores.sh:317-334`, called at 472-473

- *(From experience)* `findmnt -R PATH` lists submounts only if `PATH` is itself a mount point. `imagestore` is an ordinary directory, and Podman's mount would be on `imagestore/overlay`.
- The search would come back empty. The "mounts remain" check uses the same search, so it would pass wrongly.
- `|| true` hides errors, and a missing `findmnt` is silently accepted.

**Risk:** if a mount is left over, `rm` deletes the contents and then fails as "busy", so the SELinux cleanup never runs. This is round 2 item 5, still open. It fails visibly and exposes nothing.

**Fix:** list all mounts and filter by path, in both places:
```bash
findmnt -rn -o TARGET | awk -v b="${base}" '$0 == b || index($0, b "/") == 1' | sort -r
```
Drop the `|| true`, and stop if `findmnt` is missing. Test it with a stub `findmnt` that reports a mount at `imagestore/overlay`. The function is currently skipped when not root, so the test must be able to reach it.

## Round 2 findings

| # | Status | Evidence |
|---|---|---|
| 1. Write check hits symlinks | **Resolved** | `! -type l` (line 152); the stub store has a symlink, and a writable file still fails |
| 2. Failed `apply` can't roll back | **Resolved** | Missing files allowed, extra or altered ones refused; tested after a wrong image ID and with a missing file. See note 3 |
| 3. SELinux repeat runs | **Resolved by reading** | Existing rules are queried and conflicts refused; deletion errors now show |
| 4. `nobody` check directory | **Resolved** | `cd /` first (line 166) |
| 5. Busy mount | **Not resolved** | Item 2 above |
| 6. Root rehearsal | **Documented, not run** | `HANDOFF.md:112`. See note 4 |
| 7. Hashes recorded | **Partly** | All are listed, but the setup script's is invalid (item 1) |
| 8. Temporary space | **Resolved** | Root-only directory under `/var/tmp` |
| 9. Manifest overrides | **Resolved** | Both refused as root |
| 10. SELinux coverage | **Resolved** | `overlay-layers` checked; plain `restorecon -F` |
| 11. Weak assertions | **Resolved** | Every expected setup-script failure now checks its error text |
| 12. Missing build manifest | **Resolved** | Now an error (`b0_build_images.sh:130-133`) |

## Notes (not blocking)

- **3. Interrupted seeding:** the seeder writes files in place (`b0_seed_library.py:158-159`). A full disk or a kill mid-write can leave a truncated file, which `rollback` treats as altered and refuses. Writing to a temporary file outside the library, on the same filesystem, and then renaming it would close this gap.
- **4. Rehearsal steps:** the hand-off names only `apply`, `check` and `rollback`. Add a deliberately failed `apply`, its `rollback`, then a second `apply`. After each `rollback`, confirm that no mounts or local SELinux rules remain. A disposable Fedora VM is still safer than a first run on the live host.

## Already good enough

The image trust chain, root-only copies, pinned image IDs, library checks and rollback guards need no more work. The archive hashes and image IDs match everywhere they appear in the files I read, and the library manifest has 160 well-formed entries.

## Next step

Fix item 2, then item 1. A full round 4 isn't needed: a short check of the `unmount_under_path` change, its test and the new hashes is enough. The root rehearsal must still pass before this is relied on in the deploy window.
