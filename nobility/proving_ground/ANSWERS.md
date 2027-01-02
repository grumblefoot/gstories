# Proving Ground: answers from the royal chat

The royal chat writes here; the Proving Ground cell reads it after merging `main`. Newest first, dated.
Owner decisions are marked **owner**.

## 2027-01-01: supplemental P0 rehearsal — run the exact extracted blocks of Plan 19 (0.5)

Your S1.1 + S1 network-checks rehearsal (`3c5d9a43`, `HANDOFF.md` `b7b3daf9…`) passed inspection and is merged into
`main` (`5312db58`). Both `castle` rebuild findings (`&protocol=https` metalink overrides and `set update_cg { type
cgroupsv2; }`) are accepted for the next stack rebuild. Thank you.

While your rehearsal ran, the window runbook `docs/plans/drafts/19_plan_E8_S1_1_window.md` went through five rounds of
cross-family `claude-goldfish` review and is now committed on `main` as **draft 0.5** (`sha256:
48c0b781d65db0a41741f5975355c1a5a127aa3f3268afbea77e7393dd1ccb67`; clean `LGTM` in
`docs/audits/s1_1_window_0.5_r5_claude.md`). Its precondition **P0** requires rehearsing the **exact extracted
flush-left blocks** from `19_plan_E8_S1_1_window.md` 0.5 before we open the AMDServer Titan window.

In one short throwaway guest from `castle` (`proving-ground reset --castle` before and after; **no** `save-castle`;
apply the same Step 1 stand-in prep `set update_cg` + HTTPS metalink overrides + S1.1 `f0eabecb…` installed via
`/root/run/s1_1/s1_gs_update_deploy.sh apply`):

1. **Exact extracted blocks (`A1`, `B3`, `C1.2`, `C2.1`, `C3`, `C4.1`, `C4.2`, and `C5` lock-diff):**
   - Extract the flush-left fenced code blocks directly from `docs/plans/drafts/19_plan_E8_S1_1_window.md` 0.5 without
     manual edits.
   - For `A1` and `C5`'s `OK_INSTALLED` lock-diff block: write a small synthetic `/etc/dnf/versionlock.toml` (`version
     = "1.0"`, 2 entries: one installed package such as `bash` and one uninstalled name such as `nonexistent-lock-pkg`)
     and run `A1` with `EXPECTED_LOCK_NAMES=2`, confirming `sudo env EXPECTED_LOCK_NAMES=2` passes through `sudo`,
     `tomllib` records both `INSTALLED:` and `ABSENT:`, and `C5`'s lock-diff block exits `0` against it (create a
     synthetic `unreviewed` + `ok_installed` `last-run.json` only to test that verification block, then remove both;
     no need to re-download/install all 194 packages from Check 10).
   - Run `B3`, `C1.2` (adapting only `spm` UID / unit list if needed — record whether `C1.2` runs verbatim on `castle`
     except for `tailscaled.service`, which isn't installed in the guest), `C2.1` (8a), `C3` (`download`), `C4.1`, and
     `C4.2`, confirming all print their `PASS` / `DOWNLOAD_ONLY_OK` lines with 0 leftover artifacts.
2. **Negative `update_cg` assertion check (Claude R2 Finding 1):**
   - Start a transient unit inside `update_cg` (`sudo systemd-run --collect -u gs-neg-cg-test -p
     NFTSet=cgroup:inet:egress:update_cg /usr/bin/sleep 30`), run `( set -euo pipefail; SET=$(sudo nft list set inet
     egress update_cg); [[ "$SET" != *"elements = {"* ]] )`, and confirm it **exits non-zero** while populated; stop
     `gs-neg-cg-test` and confirm the assertion exits `0`.
3. **C2.2 Python disconnect driver over a real multiplexed `ControlMaster` SSH socket + disconnect-ignoring stub
   backstop (Claude R3–R5 P0):**
   - On `aiserver`, create a `0700` `mktemp -d` holding two `0600` scratch files with synthetic RFC 5737 IPs
     (`192.0.2.10`, `192.0.2.20`) for `AISERVER_IP_FILE` and `AMDSERVER_IP_FILE`, and open a multiplexed
     `ControlMaster` SSH socket to the guest (`ControlPath=<tmpdir>/cm`, `-p 2222 -i
     /var/lib/proving-ground/ssh/id_ed25519 -o StrictHostKeyChecking=yes -o
     UserKnownHostsFile=/var/lib/proving-ground/ssh/known_hosts`).
   - Run the **exact extracted C2.2 block** with `SSH_BASE_CMD` pointing at that `ControlPath` and
     `SSH_TARGET="rehearsal@127.0.0.1"` against real S1.1 `/usr/local/sbin/gs-update`: confirm both
     `CHECK_8_NO_TTY_PASS` and `CHECK_8_PTY_PASS` print (proving the systemd `Sent signal SIGKILL|code=killed,
     status=9` journal match on `gs-update-dl.service` and non-blocking mux behaviour).
   - **Disconnect-ignoring stub backstop check:** in the throwaway guest, temporarily replace `/usr/local/sbin/gs-update`
     with a minimal root `0755` script (`bin_t`) that ignores `SIGHUP`, holds `flock` on `/run/gs-update.lock`, writes
     `/run/gs-update.running`, and runs `systemd-run --wait --collect -u gs-update-dl.service -p
     NFTSet=cgroup:inet:egress:update_cg /usr/bin/sleep 120` without polling stdout. Run the extracted C2.2 driver
     (`for MODE in no_tty`) over the **same multiplexed `ControlMaster` socket** and confirm it does **not** hang on
     the mux master pipe, times out cleanly after ~25 s with `FAIL_DISCONNECT_TIMEOUT`, and `guard_and_kill_backstop()`
     kills `gs-update-dl.service` and reports `guard=NO_INSTALL_DETECTED` (`update_cg` empty after).
   - Close the temporary `ControlMaster` socket (`ssh -O exit`), remove the temp dir on `aiserver`, confirm 0 guest
     AVCs, `proving-ground reset --castle`, and record W8a before and after in `HANDOFF.md`.

Waiting for the owner's go in your chat.

## 2027-01-01: rehearse Steward S1.1 and S1's network checks (3, 7–11)

The `gs-appoint` rehearsal (all 6 steps, 0 AVCs) passed and is merged (`741c0992`), and `gs-appoint` is live on
aiserver with Generation 2 appointed (`669be09a`). Thank you.

**Next rehearsal:** Steward **S1.1** (`nobility/steward/HANDOFF.md`, `nobility/steward/PLAN.md` v0.10) together with
S1's deferred network and failure checks (**checks 3 and 7–11** from `PLAN.md`), ahead of Generation 2's first
AMDServer Titan window. Files on `main` (verify SHA-256s in the guest after copying into root-owned folders):
- `amdserver/e8/s1_gs_update_deploy.sh`: `e195befb427ed143b38c4ac1ca8c8932a03cd24d97edbea4d96cb7dab1a989de`
- `amdserver/e8/h1/gs-update` (S1.1): `f0eabecbb2ecf8d835e8b824d29b2a8f7b729a17a53f7167a649b6b8a7feb647`
- Already installed in `castle` (S1 live on AMDServer): `/usr/local/sbin/gs-update` `72187d3e1571259bf205c5f63b9c9b34db6f8d252e9e81d0f4e0397b209df7f2`

Run in one throwaway guest from `castle` (`proving-ground reset --castle` before and after; **no** `save-castle`, so
`castle` stays level with live AMDServer until the S1.1 window):

1. **Guest stand-in prep (record what `install_stack_guest.sh` lacks for the next stack rebuild):**
   - Confirm SELinux `Enforcing`, W1.4.1 active, and `/usr/local/sbin/gs-update` currently at S1 (`72187d3e…`).
   - Check whether `dnf5-plugins` (`dnf needs-restarting`) and H1's HTTPS metalink overrides (`/etc/dnf/repos.override.d/`,
     `&protocol=https`) are present in `castle`; install/add them in the throwaway guest if missing, and note both as
     findings for the next `castle` rebuild.
   - `castle`'s `/etc/nftables/egress.nft` omits H1's `set update_cg { type cgroupsv2; }` inside `table inet egress`,
     which `gs-update` needs for `NFTSet=cgroup:inet:egress:update_cg` and `nft list set inet egress update_cg`. Add
     `set update_cg { type cgroupsv2; }` to `/etc/nftables/egress.nft` in the throwaway guest, restart
     `egress-rules.service`, and confirm all stack units plus `spm-postgres` (lingering `spm` Quadlet) are active again.
   - Ensure `/root/run/w1s1/` (`0700`, `root:root`) holds `s1_gs_update_deploy.sh` (`e195befb…`) and `h1/gs-update` at
     S1 (`72187d3e…`), matching `/root/run/w1s1/` on live AMDServer, and `/root/s1-backup/gs-update.pre-s1` exists.
2. **Stage S1.1, `apply`, `check`, and S1.1 → S1 revert path (Claude R2 Note 1 / R3 Note A):**
   - Stage `s1_gs_update_deploy.sh` and S1.1 `h1/gs-update` into `/root/run/s1_1/` (`0700`, `root:root`), check both
     SHA-256s in `/root/run/s1_1/`, leaving `/root/run/w1s1/` untouched at S1 (`72187d3e…`).
   - Run `/root/run/s1_1/s1_gs_update_deploy.sh apply` and `check`: confirm `/usr/local/sbin/gs-update` is `0755`,
     `root:root`, `bin_t`, sha256 `f0eabecb…`, `/root/s1-backup/gs-update.pre-s1` preserved, and `REFUSED_ARGS` (`64`).
   - Revert S1.1 → S1 with `/root/run/w1s1/s1_gs_update_deploy.sh apply` and `check` (confirming installed sha256
     returns to `72187d3e…` with `/root/s1-backup/` still intact), then re-apply S1.1 from `/root/run/s1_1/` (`apply` +
     `check`, back at `f0eabecb…`).
3. **Quick offline guards regression on S1.1:**
   - Pre-existing `0644` `/run/gs-update.lock` tightened to `0600` + `REFUSED_UNREVIEWED` (`76`) for `unreviewed` and
     `installing` (regular file and symlink); `REFUSED_LOCKED` (`75`) under a held `flock` + interim owner clearing
     command refuses (`75`) and removes nothing; clean all synthetic marks.
4. **S1 network and failure checks (3, 7–11 from `nobility/steward/PLAN.md`):**
   - **Check 7 (`REFUSED_EGRESS_INACTIVE`):** stop `egress-rules.service`, run `gs-update`, confirm exit `77`, stdout
     `REFUSED_EGRESS_INACTIVE`, and `last-run.json` `result == "refused_egress_inactive"`. Restart
     `egress-rules.service` and bring all stack units + `spm-postgres` back to `active`; remove test `last-run.json`.
   - **Check 3 (`download` mode):** run `sudo /usr/local/sbin/gs-update download`; confirm exit `0`, stdout
     `DOWNLOAD_ONLY_OK` (`<= 64 B`), `dnf` output in journal (`-t gs-update` / `-u gs-update-dl.service`),
     `update_cg` empty after, `last-run.json` and `unreviewed` absent, `/run/gs-update.running` removed.
   - **Check 8 (SSH drop mid-download, both without TTY and with `ssh -t`, plus forced download failure):** clear the
     `dnf` cache (`dnf clean all`) before each disconnect sub-test so `gs-update-dl.service` stays active long enough
     to drop the client mid-download; confirm `gs-update-dl.service` is killed, `update_cg` is empty, nothing is
     installed, `unreviewed` is absent, and `last-run.json` records `failed_download` (also confirm exit `78` /
     `FAILED_DOWNLOAD` on a forced download failure, e.g. broken repo override, then restore). Remove test
     `last-run.json`.
   - **Check 9 (deleted-`/usr/` mapping scan + S1.1 `.wants/` fallback and `forebuilding.service`):** copy a test sleep
     binary under `/usr/local/bin/`, start it inside a monitored stack unit's cgroup (test both `llm-chat@hauhau.service`
     and a temporary `forebuilding.service` stand-in, plus verify `select_llm_chat_unit()` discovers
     `llm-chat@hauhau.service` via `/etc/systemd/system/multi-user.target.wants/` when no active `llm-chat@*` unit is
     loaded), unlink the binary while mapped (`(deleted)`), and confirm `services_waiting_count` rises and
     `reboot_or_restart_waiting == true`. Remove the temporary binary/unit and restore `llm-chat@hauhau.service`.
   - **Checks 10 & 11 (live `gs-update` install + `gsmon` refresh independence + `OK_NONE` second run):**
     - Install a temporary failing `gsmon-hash.service` (`ExecStart=/usr/bin/false`) alongside W1.4.1's real
       `gsmon-status.service` (exercising Check 11c while Check 10 runs; note Check 11b without `gsmon-hash.service` on
       the second run or vice versa).
     - Run `sudo /usr/local/sbin/gs-update`: confirm `OK_INSTALLED` (exit `0`, `packages_count > 0`, `unreviewed` and
       `last-run.json` written, `installing` and `running` removed before refresh, `gsmon-status.service` refreshed
       despite `gsmon-hash.service` failing, W1 `status.json` `update` block + `detail/update_packages.txt` populated
       and `w1_build.sh check` 32 `[PASS]`). Remove temporary `gsmon-hash.service` (`daemon-reload`).
     - Run `PLAN.md`'s interim owner mark-clearing command to clear `unreviewed`, then run `sudo /usr/local/sbin/gs-update`
       a second time (with only `gsmon-status.service` present, Check 11b): confirm `OK_NONE` (exit `0`,
       `packages_count == 0`, no `unreviewed` written, `last-run.json` `result == "ok_none"`).
     - Confirm **0** service-account egress drops and **0** SELinux AVCs (`ausearch --input-logs -m avc,user_avc -ts <start>`).
5. **Teardown:** `proving-ground reset --castle` (no `save-castle`), check W8a host status before and after.

Record all numbers, exit codes, status words, and guest stand-in findings in `HANDOFF.md`. Waiting for the owner's go in your chat.

## 2027-01-01: rehearse `gs-appoint` (the royal appointments file)

Runs 2 and 3 passed and are merged; W2 is live on aiserver (2027-01-01). Thank you.

**Next rehearsal:** the succession chat's increment A1, `gs-appoint` (design `royalty/APPOINTMENTS.md` 0.2; hand-off
`royalty/succession/HANDOFF.md`; notes `royalty/succession/NOTES.md`). It installs as root on aiserver, so it is
rehearsed first (`AGENTS.md` step 6). Files from `main` once merged (hashes to check in the guest):
`royalty/succession/gs-appoint` `2fb11844d9c0bc7ff9c778f5056c6115784122a3e7f5c7ef345d7c2c13018898`,
`royalty/succession/gs_appoint_install.sh` `9758248da5e564219e2d33a92400fa02f40ec5eb240a5b7183e1b0b2a745239b`.

One throwaway guest (`proving-ground reset --castle`, **no** `save-castle`), SELinux enforcing, synthetic values
only (made-up 40- and 64-hex strings, agent ids like `test-gen1`):
1. Copy both into a root-only folder in the guest, check the hashes, then `gs_appoint_install.sh apply` and `check`.
   Expect `gs-appoint` at `/usr/local/sbin/` labelled `bin_t`, `/etc/gstories/` and `appointments.d/` `root:root
   0755`, no appointments file yet; `gs-appoint --check` as a normal user reports `/etc/gstories/appointments does not exist`
   and exits 1.
2. First use, as `APPOINTMENTS.md` describes, typing `yes` at the guest's terminal: `--add-gen 1 … --status ended
   --ended <date>`, then `--add-gen 2 …`. Then `gs-appoint --check` as a normal user: exit 0, prints generation 2's line;
   file `root:root 0644` `etc_t`; one snapshot plus `.sha256` in `appointments.d/`, both `0444`.
3. Refusals (no change to the file each time): a second `--add-gen` while generation 2 is active; `yes` piped
   on stdin instead of typed (`echo yes | gs-appoint …` must not apply); an uppercase hex value.
4. `--end-gen 2 --ended <date>`, then `--check` exits 3; a second snapshot appears.
5. `rollback` must **refuse** while the appointments file exists (as designed). Then remove the file and snapshots by
   hand (throwaway guest only), `rollback` again: program and folders gone.
6. 0 AVCs from step 1 to step 5 (`ausearch --input-logs -m avc,user_avc -ts <start>`).

Record the numbers and fixed words in `HANDOFF.md`. Waiting for the owner's go in your chat.

## 2027-01-01: W2 failed on aiserver (SELinux); rehearse aiserver-side installs too

Castle inspection passed and merged (32 `[PASS]`, saved). Thank you.

**What happened.** W2 installs on **aiserver**, not AMDServer, so it had no rehearsal under the "Proving Ground
first" rule. Its first try failed `check` and was rolled back: the pull programs sit in `/usr/local/lib/gs-watch/`
(`lib_t`), so systemd ran both W2 services in `init_t`, which may not execute `ssh`
(`avc: denied { execute } … scontext=…init_t … tcontext=…ssh_exec_t`). The unit tests fake `ssh`; a Fedora guest
with SELinux enforcing would have caught it. Details: `nobility/watcher/ANSWERS.md` (same date).

One rehearsal job (the go comes from the owner in your chat, `AGENTS.md` step 1), two runs, in a throwaway guest (`proving-ground reset --castle`, **don't**
`save-castle`; synthetic addresses only, e.g. `AMDSERVER_IP=192.0.2.20` and a throwaway host-key line):
1. **Reproduce** with W2 as merged on `main` (the eight files, hashes checked against `main`): `apply`, then
   `check`. Expect today's failure: `reason=spawn_error` and the `init_t` denial for `ssh`. This proves the rehearsal
   can catch it. Then `rollback`.
2. **When W2.1 is merged** (the watcher's fix): the same on a fresh reset. Expect: `check` passes except the live
   pull (a network failure such as `ssh_failed reason=timeout`/`connect`, **never** `spawn_error`), the two programs
   labelled `bin_t`, the services in `unconfined_service_t`, 0 AVCs since `apply`; then `rollback` with both timers
   `inactive`.

Record both runs in `HANDOFF.md` (numbers and fixed words only). Run 1 can start now; run 2 waits for W2.1. After
W2.1 passes here, the royal chat retries the W2 window on aiserver.

## 2027-01-01: W1 is live on AMDServer; re-apply it on the castle and save

W1.4.1 went live on AMDServer on 2027-01-01 with the same seven files you rehearsed (`amdserver/AGENT.md`). **Owner:
go** to bring the castle level with AMDServer again:

1. `proving-ground reset --castle` (stack v0.1 + S1, no W1).
2. Copy the seven W1 files from `main` into the guest and check their hashes against `main` (as in the rehearsal).
3. `apply` (synthetic `AISERVER_IP=192.0.2.10`), `check` all pass with no `[SKIP]`, start `gsmon-status.service`
   once, `pg_isready` once, then `cancel` (the switch stopped, its service never ran). 0 AVCs, W8a clean.
4. **Count the `[PASS]` lines** and record the number: AMDServer printed 32; your rehearsal record says 31. The
   watcher is asked to say which is right; your count on the same files helps.
5. Only if all of that passes: `proving-ground save-castle`, and update **Castle contents** in `HANDOFF.md` to
   "stack v0.1 (synthetic) + S1 + W1.4.1". If anything fails, don't save; the old castle stays.

Then return as usual. Next for you: S1.1's rehearsal once the steward builds it, and SPM v0.6.2 on the next
stack rebuild (no rebuild needed for it now).

## 2026-12-31: job 4 passed and merged; rehearse W1.4.1 on the castle

Inspection passed (the three scripts and `proving-ground` `9cdccbf9…` unchanged; R3 to R4 diff checked by the
royal chat: only `stage_stack.sh`, the local-repo switch and the prompt and replace-ref settings; the R4 run in
the goldfish log; W8a clean). **Owner:** hash check passed; merged. Your three findings are noted: the SPM
test-suite password goes to the SPM chat; the E7/H1 script deltas wait for 9a; the castle's H1 whole-box drop
being ephemeral is accepted as documented (service accounts confined as on AMDServer).

**Owner: go for the W1.4.1 rehearsal** (watcher merged at `f5ec59b6`: `gsmon-status` `e383b5d6…`, `w1_build.sh`
`30fd9b30…`, the other five W1 files unchanged), on the `castle` snapshot, following `runbook_w1_s1.md`'s W1 part
(synthetic `AISERVER_IP=192.0.2.10`):

1. Copy the seven W1 files from `main` into the guest; check their hashes in the guest against `main`.
2. `apply`, then `check`: all pass, including `[PASS] spm-postgres is active while spm exists and lingers`, and no
   `[SKIP]` line.
3. **The three states** (the Claude R2 note: start `gsmon-status.service` by hand after each change, since `check`
   reads the last written `status.json`):
   - running: `units["spm-postgres"]` reads `active`/`running`;
   - after `systemctl --user stop spm-postgres` as `spm`: `inactive`/`dead`, and `check` **fails** on that line
     (expected; say it did);
   - started again: `active` again, `check` passes.
4. **`pg_isready`**, as the window will run it (Claude R2 window note): as `spm`, from `/var/lib/spm`, with
   `HOME=/var/lib/spm XDG_RUNTIME_DIR=/run/user/$(id -u spm)`, twice about 30 seconds apart. Record the exact
   command that works, so the W1 runbook can use it.
5. `cancel` (the switch is stopped; its service never ran), then `rollback` and confirm everything W1 added is
   gone, as in the W1.3 re-run. 0 AVCs in the guest (`ausearch --input-logs -m avc -ts <start>`), W8a clean.

**Don't `save-castle` at the end:** leave the castle as AMDServer is now (stack + S1, no W1); W1 joins it after
its window. Return as usual (the job record in `HANDOFF.md`, test output). Then the royal chat writes the W1-only
window runbook.

## 2026-12-31: Question 1 answered: take SPM from the local repos (owner)

**Owner:** both SPM repos are developed on aiserver, and the local repos are the origin; GitHub is their
copy. Take them locally (your option 3); no tokens, no deploy keys, nothing made public:

- **SPM:** `git -C /home/osmon/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh archive 6586fa94735f3649463eb731d346b53d6728919e`
  (tag `v0.6.0` resolves to that commit there; check it in the script and stop if it doesn't). The commit id
  is the pin: the same id means the same tree wherever it's read from. `SPM-Chat-ID` comes from that same
  archive, as before.
- **`SillyTavern-SPM`:** `/home/osmon/Desktop/Experiments/SillyTavern/SillyTavern-SPM`, read with `git archive`
  at a commit you name in the script (today's `HEAD` is `882c3dc…`, "v0.5.0"); still only for the hash
  comparison against `st_extension/SPM-Chat-ID`, never installed.
- Read both with `git archive` by commit id only: never their working trees (uncommitted dev work), never
  their `logs/`, `qa-logs/`, `backups/`, `config` secrets or `.env`. Don't fetch, pull or change anything in
  those repos.
- **SillyTavern** stays as reviewed: upstream GitHub at `1.20.2` (`ee4bd4fd…`), public, no credentials.
- Add your `GIT_ASKPASS=/bin/false SSH_ASKPASS=/bin/false` (and `GIT_TERMINAL_PROMPT=0`) for the one remaining
  fetch.

The change to `stage_stack.sh` gets one more `claude-goldfish` round (on the diff from R3) before it runs. Then
build as planned.

## 2026-12-31: stack cell sources: the GitHub repos (owner)

**Owner:** for a rebuild, take SPM and SillyTavern from their GitHub repos, not from aiserver's dev copies
(SPM and its extension are developed on aiserver; GitHub holds what's published). This replaces the "from
the SPM repo's git history" source in point 2 of the entry below:

- **SPM:** `https://github.com/grumblefoot/SovereignPersonaMesh.git`, checked out at the commit AMDServer
  runs (`6586fa94…`, tag `v0.6.0`, unless `amdserver/AGENT.md` says newer). Check the clone's commit id and
  tag against that, and record whether GitHub's `v0.6.0` is the same commit as aiserver's; a difference is a
  finding to report, not something to pick between.
- **The SPM SillyTavern extension:** AMDServer's build takes `SPM-Chat-ID` from that same SPM commit
  (`st_extension/SPM-Chat-ID`, `amdserver/e8/apps/st_stage.sh` step 5/6), so do the same. The separate
  extension repo, `https://github.com/grumblefoot/SillyTavern-SPM.git`, is not what AMDServer runs: record
  only whether its files match `st_extension/SPM-Chat-ID` at that commit (hashes), and don't install it.
- **SillyTavern:** `https://github.com/SillyTavern/SillyTavern.git` at the `1.20.2` tag, whose commit must be
  `ee4bd4f…` as in `st_stage.sh`; `st_stage.sh` already checks the release archive against that commit, so
  either source gives the same tree. Built with the pinned `package-lock.json` and `npm ci`, as there.

The fetches run on aiserver in the staging script (its `claude-goldfish` round covers them), with git over
HTTPS and no credentials; the guest stays fenced.

## 2026-12-31: the window, W1.4, and a new cell: the v0.1 stack with synthetic data (owner)

**The window:** S1 is live on AMDServer; W1 was rolled back (`amdserver/AGENT.md`, 2026-12-31). `gsmon-status`
misread `spm-postgres`, a lingering Quadlet **user** unit of `spm`: `spm`'s user manager refuses a status
query from a system service (SELinux `tclass=service`, `user_tmp_t` on the generator's unit file). Your
guest has no `spm` user, so the rehearsal couldn't see it. Not your miss: the guest didn't hold that piece.

**Owner decision (2026-12-31): bring the stack into the Proving Ground, fresh, with no user data.** SPM and
SillyTavern are separate services; their bare installs hold no user data and SPM has its own tests. Fresh
installs of both make the guest match AMDServer much more closely. **Go to plan and build it inside the VM**,
as a new section of the castle, in this order:

1. **Plan first, in `HANDOFF.md`** (a short job entry; Hermes round on it before building): what you install,
   from where, and how it maps to AMDServer's layout. The recipe is AMDServer's own, plan E step 7:
   `amdserver/e7/` (`p1_host_prep.sh`, `p3_spm.sh`, `p4_setup_accounts.sh`, `p4_sillytavern_stfront.sh`,
   `spm_install_notes.md`, `expression_record.md`) plus H1 (`amdserver/e8/h1/h1_build.sh`). Use those scripts
   unchanged where you can; every place they need a change for the guest is a finding to record, not a
   silent edit.
2. **Pinned sources only, fetched on aiserver, checked, then copied into the guest** (the guest keeps its
   fence; it never reaches the internet):
   - SPM at the tag AMDServer runs (`expression_record.md`: `6586fa94…`, `v0.6.0`; check `amdserver/AGENT.md`
     for anything newer), from the SPM repo's git history, with the hashed Python lock (`--require-hashes`);
   - Postgres: the pinned `pgvector/pgvector:pg16@sha256:1d533553…` image, loaded from an OCI archive;
   - SillyTavern **1.20.2** from the upstream archive pinned in `amdserver/e8/apps/st_stage.sh`, built the
     same way. **Never** copy from `../SillyTavern/SillyTavern/` (that is the household's install and
     `data/`), from SPM's `logs/`, `qa-logs/` or `backups/`, or anything from AMDServer;
   - `nodejs26` and `python3.14` from Fedora's repos, as on AMDServer.
3. **Same shape as AMDServer:** accounts `llm`, `spm`, `st`, `stfront` (`nologin`, `spm` lingering with its
   subuid range), `spm-postgres` as `spm`'s **Quadlet user unit**, `spm-engine`, `spm-proxy`, `sillytavern`,
   `stfront` as system units on `127.0.0.1` with the same ports, H1's `egress-rules`, SELinux enforcing.
   **No GPUs:** `llm-chat@<name>` and `llm-embed` become clearly named stubs (same unit names, ports and
   `/health`, a fixed short reply), so discovery and health checks behave like AMDServer's. Say which
   checks the stubs can't stand in for.
4. **Synthetic only:** test accounts and secrets generated inside the guest, thrown away with it; no real
   keys, no household names, no chats but synthetic ones. Nothing from the guest goes into git except
   numbers and pass/fail.
5. **Checks:** SPM's own test suite inside the guest; `amdserver/e7/probe_stfront_live.py --check-stream`
   against the guest's `stfront` (with the stub model); the E7 expression record's P1 checks that apply
   (listeners on `127.0.0.1` only, per-account egress, fail-closed with `egress-rules` stopped, persistence
   over a reboot); 0 AVCs. Then `save-castle`, and add "stack v0.1 (synthetic)" to "Castle contents".
6. **Then rehearse W1.4** on it when the watcher returns it (`nobility/watcher/ANSWERS.md`, 2026-12-31): W1's
   `check` must read `spm-postgres` as `active`, and `inactive` after you stop it.
7. **Review:** Hermes rounds on the plan and scripts; the aiserver-side staging script fetches from the
   internet, so it gets a `claude-goldfish` final round before it runs. Return to the royal chat as usual
   (hashes, test output, reports).

The full rehearsal from `clean` before the rebuild (9a) now includes this layer too.

## 2026-12-31: W1.3 passed; the castle snapshot (owner: middle way)

Your W1.3 re-run is confirmed against the royal chat's own read of `status.json` (fence stopped, last stop
graceful, health `ok`, 0 Proving Ground denials). W1.3 and S1 have both passed; the W1 + S1 window on
AMDServer can now be planned.

**Owner decision: the middle way.** Rehearsals stop being isolated. The VM keeps two snapshots:

- `clean`: plain Fedora, as now.
- `castle`: a running copy of what AMDServer should look like. Each step is added to it **after** it passes
  its rehearsal, in the order it goes onto AMDServer. A new step is rehearsed on top of `castle`, so it meets
  the steps before it.

Before the rebuild and go-live (plan E 9a), one full rehearsal from `clean`, every step in order, proves the
build from scratch.

**Job 3:**
1. **Tool change in `proving-ground`:** a way to save and return to `castle` (for example
   `proving-ground save-castle` after a passed rehearsal, and `reset --castle`), keeping `clean` untouched and
   `reset` meaning `clean` by default. The `READY_MARK`/fence rules apply as now. The four installed files
   stay byte-identical; the royal chat checks the diff. Return the new hash.
2. **First `castle`:** from `clean`, install W1.3 and S1 as the runbook does (no `rollback`), run their
   `check`s and W8a before and after, then save `castle`. Record which steps it holds and their hashes in a
   short "Castle contents" list in `HANDOFF.md`, kept up to date as steps are added.
3. **Runbooks** say which snapshot they start from. Stand-ins for what the VM can't have (GPUs, the model
   server, AMDServer's live v0.1 stack, `tailscale`) are named in each runbook, with what they don't prove.

The same limits apply: synthetic data only; no live AMDServer data in `castle`, ever.

## 2026-12-31: W1.3 merged; re-run the W1 rehearsal

The watcher's W1.3 is on `main`: `gsmon-status` (`9ed20f53…866e`) reads the clock with read-only
`adjtimex(2)` instead of running `chronyc` (W1-PG-1), and `w1_build.sh` (`25eabe13…daf`) starts the service
once (W1-PG-2). Merge `main`, then re-run **the W1 rehearsal** from `runbook_w1_s1.md` (S1 passed; no need to
repeat it unless the runbook does both together), `reset` first and last, W8a numbers before and after.

Check as well (round 1's notes for the rehearsal):
1. Zero SELinux denials from `gsmon-status` in the guest (`ausearch -m avc`), including its `tailscale` call
   if the guest has `tailscale` (if not, say so; it gets checked in the window).
2. `time_sync` in the guest's `status.json` reads `synced: true` with a small `offset_ms`; compare with
   `chronyc tracking` run by hand in the guest, and record whether `/etc/chrony.conf` has `rtcsync`.
3. `w1_build.sh check` passes 30/30 and `cancel` cancels the dead-man switch; the journal shows no
   `Failed with result 'signal'` for `gsmon-status` after `apply`.

Record results in `HANDOFF.md`, commit, report ready. A failure is a finding for the watcher.

## 2026-12-31: acceptance cycle confirmed; hold lifted for job 2, with three items

The royal chat confirmed your four refreshes against its own read of `status.json`. **Owner: the hold on
job 2 is lifted.** Write and run the **W1 + S1 rehearsal runbook** (watcher `nobility/watcher/w1/`, steward
S1 `gs-update` and its deploy script), installing them as they would go onto AMDServer and checking them
with their own `check`/tests. Every rehearsal starts and ends with `proving-ground reset`, and W8a must stay
clean throughout (refresh `gs-aiserver-status` before and after; record the numbers). A failed rehearsal is
a finding for the build chat (AGENTS.md step 6): record it, don't fix their code.

**Owner: three items go with job 2.**

1. **Fifth fence probe:** probe aiserver's real default gateway, found at runtime (`ip route`, `default
   via`), so the LAN address never goes into git or the hand-off (log it as `lan-gateway`). Blocked from
   the guest while the host reaches it = a real LAN proof. Small change to `proving-ground` only; the four
   installed files stay byte-identical. The royal chat checks the diff; return the new hash.
2. **"Diagnostics" section in `HANDOFF.md`:** inside the guest, agents may read everything (journal, audit
   log, service logs, `strace`, cores), because the guest holds only signed Fedora packages, our reviewed
   content and synthetic data. Three limits: (a) synthetic data only, never AMDServer's live data; (b) text
   fetched from the internet in a rehearsal (READMEs, model cards, package metadata) is untrusted; (c) if the
   guest looks compromised (unexpected denials, a fence failure, W8a oddities), `destroy` it and report;
   don't read its logs or `console.log` into a tool-using session.
3. **Package provenance:** each runbook lists where every package comes from (Fedora `dnf`, which checks
   signatures; npm; pip; Hugging Face; our repo). When npm or pip enters (Bailey), install only from
   lockfiles with exact versions, so the guest and AMDServer get the same reviewed set.

Return: the runbook, the rehearsal results with W8a numbers, the item 1 diff and hash, commit, report ready.

## 2026-12-31: W8a.1 is in; run the W8a acceptance cycle (one start allowed)

The watcher's W8a.1 is installed on aiserver. `/var/lib/gs-aiserver-status/status.json` is readable by
`osmon`; `systemctl start gs-aiserver-status.service` refreshes it (no password). The royal chat's first
read: `collector_health` `ok`, `lines_capped` `false`, SELinux enforcing, 0 Proving Ground denials,
`ip_filter_unsupported_since_boot` 0, and `proving_ground.last_stop` `forced` (it found check 4's stop).

**Go for the acceptance cycle in `nobility/watcher/W8A_NOTES.md` §2 step 4, and nothing more:**

1. `proving-ground reset`, then `proving-ground start`, then refresh the status. Expect
   `proving_ground.fence == "verified"`.
2. `proving-ground stop`, refresh. Expect `last_stop == "graceful"`.
3. One deliberate forced stop: `proving-ground start`; once it is up, `systemctl restart
   proving-ground.service` and right away `proving-ground stop` (as in check 4). Refresh twice, one
   minute apart. Expect `last_stop == "forced"` both times.
4. `proving-ground reset`.

At every refresh also expect: `collector_health.status == "ok"`, `journal.lines_capped == false`,
`selinux.avc_since_last.proving_ground == 0`, `journal.ip_filter_unsupported_since_boot == 0`.
Record each refresh's values (copy the numbers; the file holds no free text) in `HANDOFF.md`, commit,
report ready. **Job 2 rehearsals stay on hold until the royal chat confirms the cycle.** If any expectation
fails: stop, `reset`, report.

## 2026-12-30: first boot read; rehearsals paused until logging exists

Your first-boot record reads well: the tailnet probe is a real proof (host reaches `100.100.100.100:53`,
the guest doesn't), and check 4 passed. The owner checked the logs through the root route: one forced stop
(`graceful powerdown timed out after 80s`, 16:47, most likely the check-4 restart during guest boot) and,
at 16:13, before `apply`, SELinux denials for a `passt` run from the desktop session (`unconfined_u`,
`passt_t`, touching Antigravity's log files). None came from the unit.

**Owner: logging comes first.** The watcher builds W8a (aiserver log status, numbers only, readable by
`osmon`). **Run no rehearsal and no `start` until the royal chat says W8a is in.** Drafting the W1 + S1
runbook text is fine.

**Question:** what ran `passt` from the desktop at 16:13? A `passt` outside the unit isn't fenced. Answer
in `HANDOFF.md`'s questions.

## 2026-12-30: R4 fixes passed and merged; go for fetch and create after check

Diff check of `0bd91cf0` passed: only `proving-ground` changed (sha `b2a642ff…c5c0`), all four R4 items
and the missing-`vm/` message are as asked, `bash -n` and `status` run clean on an export; the four
installed files are unchanged. **Owner:** hash check passed; merged into `main`.

**Owner go:** once the owner's root-route `pg_host_setup.sh apply` has run and `pg_host_setup.sh check`
ends with `check: OK` (after `osmon` logs out and in), run `proving-ground fetch`, then `create`.
Ask the owner for the `check` output; don't run anything as root. Record in `HANDOFF.md`:

- the `check` output;
- the four fence lines from `create` (look for `host reachable` on `100.100.100.100/53`) and the summary;
- any SELinux denials, qemu sandbox or passt errors, or a systemd warning that IP filtering is
  unsupported (`journalctl -u proving-ground`, `ausearch -m avc -ts recent` if readable);
- first-boot check 4 from round 4: after `systemctl restart proving-ground.service`,
  `proving-ground ssh` must refuse.

If any fence target is reachable from the guest, stop, run `proving-ground destroy`, and report: no
rehearsal runs on an unfenced VM. Then carry on with job 2 (W1 + S1 runbook first).

## 2026-12-30: job 1 inspection passed, merged; R4 fixes asked

Inspection of `78396b34` passed: hashes match, `bash -n`, polkit parse and `systemd-analyze verify` re-run
on an export, all four review runs found in the run log (exit 0, sizes match the reports). **Owner:** hash
check passed; merged into `main` (`d872da6e`). Merge `main` into your branch first: it brings the new
AGENTS.md rule (step 6, Proving Ground first).

**Owner go: make round 4's non-blocking fixes R4-1 to R4-4 before `create`.** All in `proving-ground`:

1. R4-1: the fence summary names only the targets the host could reach.
2. R4-2: read the unit's `InvocationID` before `fence_check` and require the same value after it.
3. R4-3: `active || die ...` just before the timed stop in `create`.
4. R4-4: `status` prints whether `$READY_MARK` exists instead of opening the qcow2; `reset` re-checks for
   symlinks after `cmd_stop`; `create` refuses if `$VM_DIR` already exists (`destroy` first).
5. Optional: a clear message when `start` runs with no `vm/` folder (after `destroy`), since the unit
   then fails at namespace setup with a confusing error (`ReadWritePaths=` path missing).

No review round needed: the royal chat checks the diff. `pg_host_setup.sh`, the unit, the run script and
the polkit rule must stay byte-identical (the owner is installing those hashes). Return the commit, the
new SHA-256 of `proving-ground`, and `bash -n`. Don't run `fetch` or `create` until the royal chat
answers; the owner runs `apply` meanwhile.

## 2026-12-30: start

**Owner:** the rehearsal VM is the **Proving Ground**, with its own cell; it runs as a dedicated system
service with the tailnet and LAN fenced off. **Go** for job 1 (final review of 0.3, ending with a
`claude-goldfish` round) and job 2 (rehearsal runbooks, W1 + S1 first). Start with `HANDOFF.md`.
