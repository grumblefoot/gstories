### Verdict: **LGTM with changes**

The overall design of [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md) is sound: the S1-then-W1 order avoids running S1 under a ticking dead-man timer, the copy-to-root-then-hash staging model covers all nine root-executed/root-installed files, the 10-minute `w1-deadman.timer` is realistic when commands are pre-staged, and deferring S1's network/failure checks is safe while `gs-update` is root-only.

Two blocking items and four should-fix items need to be addressed before the owner's go.

---

### Findings

#### 1. **Blocking** — W1.3 Proving Ground pass is not recorded in `HANDOFF.md` on `main`
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L10-L12) vs. [HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/proving_ground/HANDOFF.md#L76-L106)
- **What:** The runbook cites `nobility/proving_ground/HANDOFF.md` for a passing "W1.3 re-run", but `HANDOFF.md` on `main` only contains the 2026-12-31 Job 2 entry where W1.1 **failed** (`W1-PG-1` SELinux `nnp_transition` AVC on `chronyc`, `29/30` PASS). The code fixes (`adjtimex(2)` in [gsmon-status](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/gsmon-status#L48-L55) and `systemctl start` in [w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L249-L251)) are present on `main`, so the rehearsal record is missing or unmerged.
- **Fix:** Merge/record the passing W1.3 Proving Ground rehearsal in [HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/proving_ground/HANDOFF.md) on `main` (confirming the rehearsed files match Section 2's hashes and `30/30` PASS + `cancel` + `rollback`) before scheduling the Titan window (`AGENTS.md` step 6).
- **Basis:** Verified in files.

#### 2. **Blocking** — S1 check 2 in Section 4.B can trigger a live network download if run standalone
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L69-L76)
- **What:** Step B3 lists non-network S1 checks starting with check **2** ("`/run/gs-update.lock` ends up `0600`, also from a pre-existing `0644` file"). Per [PLAN.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/steward/PLAN.md#L33-L41), `gs-update` tightens the lock to `0600` before `flock` and before checking `unreviewed`/`installing`, and then proceeds directly to `egress-rules` and `gs-update-dl.service`. Running `gs-update` for check 2 without a held lock or synthetic mark will start a live download/upgrade.
- **Fix:** Specify that check 2 runs while a synthetic `unreviewed` mark is present (or combined with check 4/5) so `gs-update` tightens `/run/gs-update.lock` to `0600` and exits `76` (or `75`) without touching the network. Also include the local read-only offline `dnf5 needs-restarting` check from [PLAN.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/steward/PLAN.md#L76-L77) (`sudo dnf -C --repo=fedora --repo=updates needs-restarting`) in B3.
- **Basis:** Verified in `PLAN.md` and `16_plan_E8_W1_S1_window.md`; runtime `dnf5` behavior inferred.

#### 3. **Should-fix** — Window-only check C4 misses silent collector failures in `status.json`
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L88-L93)
- **What:** `gsmon-status` isolates exceptions per collector ([gsmon-status](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/gsmon-status#L1598-L1705)), and `w1_build.sh check`'s `validate_status_json` only asserts `schema_version == 1`, `generated_at` freshness, and `drops.egress_rules_active is True` ([w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L114-L127)). Because the Proving Ground had no `tailscale`, GPUs, or live stack, a failure in `collect_tailscale`, `spm-postgres` (user-bus query under `NoNewPrivileges=yes`), `llm-chat@*` discovery, or `gpus`/`cpu` sensors would still pass `w1_build.sh check` 30/30 with 0 AVCs.
- **Fix:** In C4 (before `cancel`), inspect the full `status.json` (~2.5 KB, numbers/fixed words only, E-D4 safe) and verify `tailscale.online == true`, `units.spm-postgres.active == "active"`, `units.llm-chat.active == "active"` (plus the other 5 stack units), and `gpus`/`cpu` `sensors_ok`. State clearly which failures trigger rollback vs. follow-up.
- **Basis:** Verified in `gsmon-status` and `w1_build.sh`.

#### 4. **Should-fix** — Deferring S1 network checks needs an explicit gate before S2
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L113-L117)
- **What:** Deferring S1 checks 3, 7, 8, 9, 10, and 11 is safe right now because only root can run `gs-update` until S2 adds `gsstew` and `/etc/sudoers.d/gsstew`. However, Section 5 frames the follow-up window as "Proposed ... after W2" without making it a hard prerequisite for S2.
- **Fix:** State explicitly in Section 5 that S1 checks 3, 7, 8, 9, 10, and 11 must pass **before S2 deploys `gsstew` sudoers**, so `gs-update` is never exposed to a non-root caller with untested download/disconnect/egress-refusal paths.
- **Basis:** Verified in `PLAN.md` (S1/S2) and `16_plan_E8_W1_S1_window.md`.

#### 5. **Should-fix** — Staging directory permissions, full source paths, and post-window cleanup/rollback path
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L44-L53), [Section 4.D](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L101-L111)
- **What:**
  1. Unlike [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L58-L62), Section 3 omits `/root/run` from `install -d -o root -g root -m 0700`, omits explicit `-o root -g root`, and doesn't warn to use `/home/amdserveradmin/staging-w1s1/...` (not `~` under `sudo`).
  2. Unlike `w1_build.sh` (which copies itself to `/root/w1_build.sh`), [s1_gs_update_deploy.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/s1_gs_update_deploy.sh#L47-L85) does **not** copy itself to `/root/`. Section 4.D does not mention removing the admin-writable `~amdserveradmin/staging-w1s1/` or keeping `/root/run/w1s1/s1_gs_update_deploy.sh` (note [PLAN.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/steward/PLAN.md#L104) refers to `/root/s1_gs_update_deploy.sh rollback`).
- **Fix:** Match G1 0.5's exact `install -d -o root -g root -m 0700 /root/run /root/run/w1s1 /root/run/w1s1/h1` and full `/home/amdserveradmin/staging-w1s1/...` source paths; in 4.D, remove `~amdserveradmin/staging-w1s1/` and note that `/root/run/w1s1/s1_gs_update_deploy.sh` is retained for future S1 rollback.
- **Basis:** Verified in `12_plan_E7b_G1_deploy.md`, `s1_gs_update_deploy.sh`, and `PLAN.md`.

#### 6. **Should-fix** — Clean up synthetic marks on S1 rollback in Section 4.B step 4
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L77-L78)
- **What:** [s1_gs_update_deploy.sh](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/s1_gs_update_deploy.sh#L161-L164) intentionally preserves `/var/lib/gs-update/{unreviewed,installing}` on rollback. If a check in B3 fails mid-test and the operator runs rollback, synthetic test marks could be left behind in `/var/lib/gs-update/`.
- **Fix:** Add to B4: remove any synthetic `unreviewed`/`installing` marks created during B3 and confirm `/var/lib/gs-update/` has none before ending the window.
- **Basis:** Verified in `s1_gs_update_deploy.sh`.

#### 7. **Note** — Redact `AISERVER_IP` when recording results in git
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L103-L104)
- **What:** `w1_build.sh` prints the literal `AISERVER_IP` in its `[PASS]` lines ([w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L88), [L253](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L253)). Pasting raw `check` output into the repo mirror of `amdserver/AGENT.md` or the expression record would commit aiserver's LAN address to git.
- **Fix:** Add a one-line reminder in D1 to redact `AISERVER_IP` before writing to git.
- **Basis:** Verified in `w1_build.sh`.

#### 8. **Note** — Minor operational polish in C4 and C5
- **Where:** [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md#L88-L96)
- **What:** In C4, `ausearch -ts recent` covers the last 10 minutes and could show unrelated pre-window AVCs; recording a pre-C1 wall-clock timestamp for `-ts HH:MM:SS` gives a clean baseline. In C5, `w1-deadman.service` is transient and `cancel` calls `reset-failed`, so confirming it never ran is cleanest via `journalctl -u w1-deadman.service` (`-- No entries --`) plus verifying `/etc/ssh/sshd_config.d/20-gsmon.conf` exists and `gsmon-status.timer` is `active`.
- **Basis:** Verified in `w1_build.sh`; `ausearch`/`journalctl` behavior from experience.

---

### What is already good enough
- **Staging completeness (Question 2):** All 9 files executed or installed as root by `s1_gs_update_deploy.sh` and `w1_build.sh` are listed in Section 2 and copied to `/root/run/w1s1/` before hashing. *(Note: as a read-only Goldfish with no shell, I verified the file list and paths, not the SHA-256 digests themselves — P1 has the owner run `sha256sum -c` on `main`.)*
- **SSH lockout protection (Question 1):** `w1_build.sh` validates `sshd -t` before arming `w1-deadman.timer` and before reloading `sshd`; the runbook keeps one Titan session open and tests a fresh session (`ssh -S none amdserver true`) before `cancel`.
- **Secrets/keys (Question 4):** No keys or secrets are installed in this window (`authorized_keys/gsmon` stays empty until W2), and `AISERVER_IP` is passed only at runtime.
