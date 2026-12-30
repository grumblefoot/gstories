# D6 security review: Bailey B0, round 1 (commit `ff87f2e`)

## Verdict: **Not ready**

There are two blockers, both in `b0_setup_host_stores.sh`, and both fixes are small. Image inputs, the seeder and library scope are in good shape.

I only had read access: nothing was run, and I checked no hashes, so the Elephant or owner must do that. My tools could not reach the SPM `Containerfile`, the release archive or the staging folder. Statements marked *(from experience)* are not verified from files here.

## Blocking

### 1. The root image load trusts a hash list stored beside the images
**Where:** `castle/bailey/b0/b0_setup_host_stores.sh:98-112`

**Weakness**
- `images.sha256` comes from the same `--stage-dir` as the archives. It detects a bad copy, not tampering.
- `sha256sum -c` checks only the files listed. A list naming one archive passes, and all three still load.
- The archives are hashed, then reopened by path for loading. If the staging folder is writable by a normal account, files can be swapped in between.
- `HANDOFF.md` has no B0 entry yet, so the image hashes and node digest are not recorded there, as `BUILD_SPEC.md` §2 requires.
- `check` (lines 136-141) tests only that the tags exist, so a substituted image with the right tag passes.

**Attack path:** someone with a foothold in the staging account replaces `bailey-spm-v0.6.0.oci.tar` and regenerates `images.sha256`. Root loads it into the store every user shares. That image later runs as `bailey-proxy`, which holds the keep keys.

**Fix**
1. Commit `b0/images.sha256` as a reviewed file, as you already do for the library manifest. Require exactly the three expected names.
2. Copy the archives, including the SillyTavern archive, into a root-only `0700` directory. Hash the copies and load those same copies.
3. Pin the three image IDs. Compare them after loading and in `check`.

**Cost:** one more committed file and temporary disk space for the copies.

### 2. User accounts probably can't read the image store, and `check` wouldn't notice
**Where:** `b0_setup_host_stores.sh:103-112`, `130-148`

**Weakness**
- `force_mask = "shared"` covers layer contents. *(From experience)* containers/storage still writes its metadata as root-only: `images.json` and `layers.json` at `0600`, and `overlay-images/` and per-image directories at `0700`.
- The script never adjusts or tests these modes. `check` runs as root, so it passes either way.

**Consequence:** `bu-<8>` accounts can't see the images, and `Pull=never` makes every unit fail in B1. The risk is a rushed, over-broad `chmod` during the deploy window.

**Fix**
- After loading, make the store metadata readable with `chmod -R a+rX`, without adding write access.
- In both `apply` and `check`, test as an unprivileged account that nothing in the store is unreadable. Also confirm that nothing is group- or world-writable.
- Before deployment, prove on aiserver that a second rootless account can list and run an image from a store built this way.

**Cost:** a few lines and one rehearsal.

## Should fix

### 3. Re-running `apply` can relabel live users' volumes
**Where:** `b0_setup_host_stores.sh:90`

- `restorecon -RF` recurses through `/var/lib/bailey/users`. `-F` also resets the full SELinux context, including the private per-container categories set by `:Z`.
- With live instances, a repeat `apply` could cut running containers off from their data and remove that layer of separation.

**Fix:** label only the `users` directory itself, without recursion. `inst create` already labels each home. Refuse `apply` when `users` is non-empty, unless there is a separate reviewed update mode.

### 4. Library verification can be skipped, and it ignores extra files
**Where:** `b0_setup_host_stores.sh:120-123`, `144-146`

- If the manifest is missing, both modes skip verification without a warning. `check` then prints `PASS`.
- `sha256sum -c` does not report unlisted files. The seeder also accepts a non-empty destination, so a stray card, world or extension would be served to every user unnoticed.

**Fix**
- Make a missing manifest an error.
- On `apply`, require an empty library or an exact file-set match.
- In `check`, fail on symlinks, special files, wrong owners or wrong modes, and report the number of unlisted files. B2 will add legitimate files, so it needs its own manifest.

### 5. SELinux errors are hidden, and labels are never checked
**Where:** `b0_setup_host_stores.sh:86`, `89`, `147`

- `2>/dev/null || true` hides every `semanage` failure, not just "already exists".
- `check` prints labels with `ls -Zd` but compares nothing.

**Fix:** after labelling, compare actual types with the expected ones:

| Path | Expected type |
|---|---|
| Library | `container_ro_file_t` |
| Image store contents (`overlay*`) | `container_ro_file_t` |
| `users` | `home_root_t` |

Check inside the image store too, because its top directory may have a different type from its contents.

### 6. The npm, npx and corepack checks can never fail
**Where:** `castle/bailey/b0/b0_build_images.sh:94-96`

- Under `sh -e`, a command negated with `!` does not stop the script. If `npm` were still present, the smoke test would continue and pass.
- Lines 90 and 107 end in `|| true`, so they prove nothing either.

**Fix:** use `if command -v npm >/dev/null 2>&1; then exit 1; fi` for each tool. Make the import check meaningful, or remove it.

### 7. Paths for root's `rm -rf` can come from the environment
**Where:** `b0_setup_host_stores.sh:25-28`, `157`

- `BAILEY_IMAGESTORE`, `BAILEY_LIBRARY` and `BAILEY_RUNROOT` feed directly into a recursive delete.
- Default `sudo` normally strips them, but a root shell or `sudo -E` does not. No test uses these overrides.

**Fix:** make the paths constants. If tests need overrides, accept them only when not root.

### 8. Rollback protection is incomplete
**Where:** `b0_setup_host_stores.sh:153-157`

- If `ls` fails, its error is hidden and the directory counts as empty.
- Rollback ignores rows in `/etc/bailey/instances.json`.
- It also deletes any cards added later through B2, and the release archive can't restore those.

**Fix:** stop on a listing error, on any instance row, and on library files outside the B0 manifest. Add `--one-file-system` to `rm`.

### 9. The root script's behaviour is untested
**Where:** `castle/bailey/tests/test_b0.py:156-164`

The setup script gets only a `bash -n` syntax check. Using stub commands and scratch paths, add tests for:
- a tampered or partial image list
- a missing manifest
- an extra library file
- refusal to roll back
- a wrong image ID

## Notes

- **10. Build network:** the SillyTavern build needs no network, so add `--network=none` at `b0_build_images.sh:83`.
- **11. File modes:** `Containerfile.st:27` uses `chmod -R a+rX`. Use `a+rX,go-w,a-s`, as `amdserver/e8/apps/st_update.sh:118` does.
- **12. Manifest comparison:** the build script writes a new library manifest but never compares it with the committed one. Add a `cmp`.
- **13. Seeder collisions:** `b0_seed_library.py:147` keeps only the base filename, so two entries with the same name would silently overwrite each other. Refuse duplicates.
- **14. Script integrity:** root runs the setup script and seeder from the staging location. Run them from a root-owned copy whose hashes the owner has checked.
- **15. Seeder symlink tests:** only a symlinked destination is tested. Add cases for a symlinked subdirectory, a symlinked target file and a non-regular archive member.

## Already good enough

- **Pinning:** pgvector and node are pinned by digest. The ST archive hash and SPM commit are checked before building, and the build uses that exact commit, so `dev` stays out. The Python base pin appears in a script comment; I could not confirm it in the SPM `Containerfile`.
- **SillyTavern image:** it removes `npm`, `npx` and `corepack`, runs as `10002:10002`, keeps `/app` root-owned, and pre-seeds `_errors/` and `_css/`.
- **Temporary config:** `mktemp`, mode `0600` and the cleanup trap are safe. The runtime directory is under root-only `/run`.
- **SELinux design:** the equivalence rules and library type match the spec. The gaps are in error handling and checking.
- **Seeder:**
  - It creates all 20 top-level directories, `_uploads/` and `sysprompt/.migrated`, with modes `0755` and `0644`.
  - Path traversal and symlinks are refused, and it prints only a count and the destination.
- **Library contents:** the manifest has 160 entries. The only character is `default_Seraphina.png`, and there are no worlds or extensions.
- **Test safety:** tests use temporary directories and synthetic data, and change nothing on the host.

## Before round 2

Fix 1 and 2 first, then 3 to 9. Record the image hashes, image IDs and node digest in `HANDOFF.md`. Include the result of the second-account test from finding 2, since reading the code can't settle it.
