# Royal Succession Increment A1 Notes (`gs-appoint`)

Implements [`../APPOINTMENTS.md`](../APPOINTMENTS.md) draft 0.2 on **aiserver** through the owner's
root route (`/root/run/succession/`). **Nothing has been installed on aiserver from this build chat.**

## 1. Installed files and directories

| Source in repo | Destination on aiserver | Owner:Group | Mode | SELinux type |
|---|---|---|---|---|
| `royalty/succession/gs-appoint` | `/usr/local/sbin/gs-appoint` (resolves via Fedora symlink `/usr/local/sbin -> bin` to `/usr/local/bin/gs-appoint`) | `root:root` | `0755` | `bin_t` |
| *(created by `gs_appoint_install.sh apply`)* | `/etc/gstories/` | `root:root` | `0755` | `etc_t` |
| *(created by `gs_appoint_install.sh apply`)* | `/etc/gstories/appointments.d/` | `root:root` | `0755` | `etc_t` |
| *(created by `gs_appoint_install.sh apply` / locked by `gs-appoint`)* | `/etc/gstories/.appointments.lock` | `root:root` | `0600` | `etc_t` |
| *(created by owner via `gs-appoint`)* | `/etc/gstories/appointments` | `root:root` | `0644` | `etc_t` |
| *(created by `gs-appoint` on updates after initial creation)* | `/etc/gstories/appointments.d/<UTC-timestamp>` and `<UTC-timestamp>.sha256` | `root:root` | `0444` | `etc_t` |

`gs_appoint_install.sh apply` does **not** create `/etc/gstories/appointments`; only the owner creates
and updates it with `gs-appoint`.

## 2. How the owner installs and runs it (root route + First use)

Run from a separate `osmonadmin` terminal session where pasting works (never `su` from an `osmon`
shell).

### Step A — Stage to `/tmp` (as `osmon`) and copy to `/root/run/succession/` (as `osmonadmin`)

1. Copy `royalty/succession/gs-appoint` and `royalty/succession/gs_appoint_install.sh` to `/tmp/succession/`
   (or directly from the reviewed commit export).
2. In the `osmonadmin` session, copy into root-only `/root/run/succession/` and check the SHA-256 of
   **the root-owned copies** against Royalty's verified hashes:
   ```bash
   sudo install -d -m 0700 -o root -g root /root/run/succession
   sudo install -m 0755 -o root -g root /tmp/succession/gs-appoint /root/run/succession/gs-appoint
   sudo install -m 0700 -o root -g root /tmp/succession/gs_appoint_install.sh /root/run/succession/gs_appoint_install.sh
   sudo sha256sum /root/run/succession/gs-appoint /root/run/succession/gs_appoint_install.sh
   ```
3. Run the installer and check (expect `RESULT: ALL PASS (10/10 checks)`):
   ```bash
   sudo bash /root/run/succession/gs_appoint_install.sh apply
   sudo bash /root/run/succession/gs_appoint_install.sh check
   ```

### Step B — First use on hand-over day (`APPOINTMENTS.md`)

Replace `<HANDOVER_DATE>` (`YYYY-MM-DD`), `<GEN2_AGENT_ID>` (`[a-z0-9._-]{1,64}`), `<SEED_0_9_COMMIT>`
(40 lowercase hex), `<SEED_0_9_SHA256>` (64 lowercase hex of `docs/plans/drafts/nobility_seed.md` at
that commit), and `<PASSING_REVIEW_PATH>:<PASSING_REVIEW_SHA256>` (relative repo path + 64 lowercase
hex of the passing whole-geneline review report).

1. **Record Generation 1 as a past generation** (Generation 1 exception: pins its closing seed 0.9 and
   passing hand-over review; first creation writes no snapshot):
   ```bash
   sudo /usr/local/sbin/gs-appoint \
     --add-gen 1 \
     --agent gstories-royal-chat-gen1 \
     --appointed 2026-12-28 \
     --status ended \
     --ended <HANDOVER_DATE> \
     --seed-commit <SEED_0_9_COMMIT> \
     --seed-sha256 <SEED_0_9_SHA256> \
     --review <PASSING_REVIEW_PATH>:<PASSING_REVIEW_SHA256>
   ```
   Review the printed current/proposed table and diff, then type `yes` at the `/dev/tty` prompt.
   At this midpoint, `/usr/local/sbin/gs-appoint --check` prints `no active appointment` and exits `3`.

2. **Add Generation 2 as the active royal appointment** (snapshots Step 1's file + `.sha256` as `0444`
   into `/etc/gstories/appointments.d/`):
   ```bash
   sudo /usr/local/sbin/gs-appoint \
     --add-gen 2 \
     --agent <GEN2_AGENT_ID> \
     --appointed <HANDOVER_DATE> \
     --seed-commit <SEED_0_9_COMMIT> \
     --seed-sha256 <SEED_0_9_SHA256> \
     --review <PASSING_REVIEW_PATH>:<PASSING_REVIEW_SHA256>
   ```
   Review the diff and type `yes` at `/dev/tty`.

3. **Verify (runs as any user, including `osmon` at the start of every royal session):**
   ```bash
   /usr/local/sbin/gs-appoint --check
   ```
   Exits `0` and prints Generation 2's active tab-separated line (`3` if zero lines are active; `1`
   on invalid format/permissions/ownership; `2` on invalid CLI usage).

4. **Later — ending an active generation:**
   ```bash
   sudo /usr/local/sbin/gs-appoint --end-gen 2 --ended <END_DATE>
   ```

## 3. How to undo

- **Before any appointments file exists** (no `/etc/gstories/appointments`, empty
  `/etc/gstories/appointments.d/`, and no writer holding `/etc/gstories/.appointments.lock`):
  ```bash
  sudo bash /root/run/succession/gs_appoint_install.sh rollback
  ```
  Removes `/usr/local/sbin/gs-appoint`, `/etc/gstories/.appointments.lock` (if present),
  `/etc/gstories/appointments.d/`, and `/etc/gstories/` (`RESULT: ALL PASS (4/4 rollback steps)`).
- **Once `/etc/gstories/appointments` (or any snapshot in `/etc/gstories/appointments.d/`) exists:**
  `gs_appoint_install.sh rollback` refuses to remove either `gs-appoint` or the `/etc/gstories/`
  directories so recorded appointments and their immutable history snapshots are never orphaned or
  deleted by an installer rollback.

## 4. What the offline tests fake

`royalty/succession/tests/test_gs_appoint.py` runs offline as an unprivileged user (no root, no host
writes outside temporary directories) under `/usr/bin/python3 -IB -m unittest`:

1. **In-process path & UID/GID constants (`gs-appoint`):** neither `gs-appoint` nor
   `gs_appoint_install.sh` reads any environment variable or CLI flag for paths. The unit tests load
   `gs-appoint` in-process and patch module attributes (`BASE_DIR`, `APPOINTMENTS_PATH`,
   `HISTORY_DIR`, `LOCK_PATH`, `TTY_PATH`, `EXPECTED_UID`, `EXPECTED_GID`, and `RESTORECON_PATH`) to
   point into a temporary directory owned by the current test user.
2. **Controlling terminal (`/dev/tty`):** interactive confirmation tests allocate a real kernel
   pseudo-terminal pair via `pty.openpty()` and point `TTY_PATH` at `os.ttyname(slave_fd)` (real
   character device passing `S_ISCHR` and `os.isatty`). Non-tty refusal tests point `TTY_PATH` at
   regular files, FIFOs, and symlinks containing `"yes\n"`, plus a detached `start_new_session=True`
   subprocess with `"yes\n"` piped on `stdin`.
3. **SELinux & filesystem faults:** offline unit tests exercise `_apply_selinux_label` against an
   executable `RESTORECON_PATH` stub (both `0` and non-zero exit codes with a fake
   `SELINUX_ENFORCE_PATH`) and inject failures into `_write_all`, pre-rename and post-rename
   `os.fsync` (including `KeyboardInterrupt`), and `os.replace` to prove pre-rename failures leave
   the prior appointments file untouched (cleaning up temporary and unapplied snapshot files) while
   post-rename directory-sync errors preserve the history snapshot. Real SELinux policy labels
   (`bin_t`, `etc_t`) and `restorecon` / `matchpathcon -V` enforcement are proven by the Proving
   Ground VM rehearsal (`AGENTS.md` step 6).
4. **Installer (`gs_appoint_install.sh`):** tested via `bash -n`, non-root execution refusal, static
   checklist checks (no `sudo`, no `grep -q`), and an offline sourced bash harness that reassigns path
   variables and stubs `restorecon`/`matchpathcon` after sourcing to exercise `apply`, `check`, the
   `rollback` guards, and clean `rollback`.
