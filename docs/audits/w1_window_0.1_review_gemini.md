### Verdict: **LGTM with changes**

No blocking issues. All 7 files in section 2 match the W1.4.1 Proving Ground rehearsal already on `main`, root-copy staging leaves no unverified-execution window, `w1_build.sh` handles all leftovers from the first try safely, B2–B5 fit comfortably (~2 min) inside the 10-minute timer, and admin access is proven before `cancel` and after rollback. Three should-fix items and two notes below should be cleaned up before the owner's go.

---

### Findings

1. **Should-fix** — Rollback criteria in B4 leave `[SKIP]`, `pg_isready` failure, and `sensors_ok: false` ambiguous
   - **Where:** [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L82-L84), [L94-L99](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L94-L99)
   - **Weakness:** B2 says any `[SKIP]` is a stop because lost linger on AMDServer is a fault, but B4 softens this to "a `[SKIP]` that can't be explained in the window," creating pressure to rationalize a `[SKIP]` under a 10-minute clock. B4 also requires `pg_isready` twice and `sensors_ok: true`, but "Which failures roll back" omits what to do if `pg_isready` fails or `sensors_ok` is `false`.
   - **Fix:** State in B4: (a) **any `[SKIP]` rolls back W1** (do not `cancel`; investigate off-timer); (b) if `pg_isready` fails in B4 (especially while `status.json` reports `active`), do not `cancel`—roll back W1 and investigate `spm-postgres` off-timer; (c) state explicitly whether `sensors_ok: false` keeps W1 (record & follow up) or rolls back.
   - **Basis:** Verified in [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L82-L99) and [w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L140-L167).

2. **Should-fix** — `AISERVER_IP` command-line exposure in transcripts and `sed` masking non-zero exit codes
   - **Where:** [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L51-L52), [L79-L82](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L79-L82), [L102](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L102)
   - **Weakness:** Piping command output through `sed` redacts stdout, but: (a) typing `AISERVER_IP=<literal IP>` in B1/B2/B5 puts the literal LAN address into the agent's tool-call arguments/transcript; (b) `w1_build.sh` writes `[FAIL]` to stderr, so `sed` needs `2>&1 | sed ...`; (c) without `set -o pipefail`, piping through `sed` turns a failing `w1_build.sh` exit code into `0`.
   - **Fix:** Resolve aiserver's LAN IP via a shell variable/command at runtime (never as a literal in the tool call), run with `set -o pipefail` and `2>&1 | sed ...`, and note that B2 (`check`) and B5 (`cancel`) do not even need `AISERVER_IP` passed on the command line because `do_check` reads `/root/w1-backup/aiserver_ip` written by `do_apply` ([w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L317-L320)).
   - **Basis:** Verified in [w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L241-L242), [L317-L320](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L317-L320), [L485](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L485).

3. **Should-fix** — Four stale `C` / `C4` section references carried over from runbook 0.2
   - **Where:** [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L25), [L63](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L63), [L68](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L68), [L73](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L73)
   - **Weakness:** P4 refers to "the start of C" and A1, A3, A6 refer to "C4" (from [16_plan_E8_W1_S1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/16_plan_E8_W1_S1_window.md) where W1 was section C). In this runbook, W1 is section **B** (`B4`), and C4 is the Proving Ground re-apply.
   - **Fix:** Replace `C` with `B` in P4 and `C4` with `B4` in A1, A3, and A6.
   - **Basis:** Verified in [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md).

4. **Note** — Pre-check linger and `gsmon.shell` in A5; stale `detail/p_egress_live.txt`
   - **Where:** [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L42-L45), [L71-L72](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L71-L72)
   - **What:** Leftover handling in `w1_build.sh` is sound: `save_if_exists` preserves the 8 `.absent` markers ([w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L169-L182)), `do_apply` overwrites `/root/w1_build.sh` and `aiserver_ip` ([L241-L258](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L241-L258)), and `validate_status_json` enforces `generated_at` age `<= 600s` ([L129-L130](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L129-L130)), so a stale `status.json` cannot silently pass. Minor gap: `do_check` only tests `-f /var/lib/gsmon/detail/p_egress_live.txt` ([L368](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L368)) without checking mtime, and `do_apply` preserves an existing `/root/w1-backup/gsmon.shell` ([L243-L245](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L243-L245)).
   - **Fix (optional):** In A5, also check `test -f /var/lib/systemd/linger/spm` (catches lost linger before starting the 10-minute timer) and `cat /root/w1-backup/gsmon.shell` (`nologin`).
   - **Basis:** Verified in [w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh) and [gsmon-status](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/gsmon-status#L1717-L1727).

5. **Note** — Hash verification scope (read-only reviewer limit)
   - **Where:** [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L21-L22), [L31-L39](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L31-L39)
   - **What:** All 7 filenames and SHA-256 digests in section 2 match the W1.4.1 rehearsal record already merged into [HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/proving_ground/HANDOFF.md#L140-L148) on `main` (P0 is already met). As a read-only Goldfish with no shell, I did not compute the SHA-256 digests of the files on disk; P1 (`sha256sum -c` by the owner on `main`) and Section 3 step 3 (owner check of `/root/run/w1/` hashes before B1) close that loop.
   - **Basis:** Verified in [HANDOFF.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/proving_ground/HANDOFF.md#L140-L148) and [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L31-L59).

---

### What is already good enough
- **Staging & root-copy hashing (Check 1):** All 7 files used by `w1_build.sh apply` are copied to `0700 root:root` `/root/run/w1/` and hashed via `sudo sh -c` before anything runs; `do_apply` overwrites `/root/w1_build.sh` from `${HERE}` before arming `w1-deadman.timer` or running B2/B5.
- **Timing (Check 3):** Happy-path B2–B5 takes ~2 minutes (including two `pg_isready` runs 30 s apart and one Titan touch), leaving ~8 minutes of margin inside the 10-minute timer.
- **Lockout safety (Check 4):** One Titan session stays open, `sshd -t` runs before arming the timer and reloading `sshd`, `ssh -S none -o ControlMaster=no amdserver true` proves a fresh login before `cancel` (B3), and B6 requires `sshd -t`, `AllowUsers amdserveradmin`, and a fresh login after rollback.
- **Secrets & chat content (Check 5):** No keys/secrets are installed (`authorized_keys/gsmon` stays empty until W2), and neither `status.json` nor `pg_isready` exposes secrets or chat content.
