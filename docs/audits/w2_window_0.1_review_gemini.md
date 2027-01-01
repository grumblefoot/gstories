### Verdict: **LGTM with changes**

The overall order, isolation, and host-key trust path are sound—nothing in this runbook can lock the owner out of AMDServer or aiserver, and `gsmon` stays restricted to aiserver's LAN address. Before running the window, fix the **Should-fix** items below in priority order:

1. **B1 & B2 root-route commands** (`sh -c 'set -o pipefail'`, silent `for`-loop failures, and unguarded globs under `sudo`).
2. **D `ausearch` missing `sudo` and unrecorded `<C start>`**, plus missing `ssh -O exit amdserver` in E and C2 temp-file cleanup.
3. **D rollback rules**: SELinux denial on AMDServer leaves W2 running on aiserver (inconsistent), and several W2 alert/failure modes are not pre-decided.
4. **C1 `ssh-keygen -lf amdserver_hostkey`** prints AMDServer's LAN address in its comment field if not redacted.

---

### Verification Basis
- **Verified from files:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md), [W2_NOTES.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/W2_NOTES.md), [w2_install.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh), [w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L375-L405), and [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md).
- **Not verified (read-only cell, no shell):** SHA-256 hashes in section 2; covered by P1 (owner's `sha256sum -c` on `main`) and B1.

---

### Findings by Brief Item

#### 1. Order and safety — **PASS**
- **No lockout path:** On aiserver, `w2_install.sh apply` ([w2_install.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh#L371-L485)) creates only `gs-watch`, its directories/units, and timers; it does not touch `sshd`, firewall rules, or `osmon`/`osmonadmin`. On AMDServer, C2 writes only `/etc/ssh/authorized_keys/gsmon` with no `sshd` reload and no change to `amdserveradmin` or `20-gsmon.conf`.
- **`gsmon` stays restricted:** C2's format `restrict,from="<aiserver LAN address>" <pubkey>` matches `w1_build.sh`'s exact check ([w1_build.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w1/w1_build.sh#L393)), `w2_install.sh`'s `validate_pubkey_text()` ([w2_install.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh#L208-L226)) guarantees a single clean `ssh-ed25519` line, and C3/C4 verify both `w1_build.sh check` and loopback refusal.
- **Good enough as-is:** No dead-man's switch is needed for C2; running B2 before C1 is safe because `authorized_keys/gsmon` is empty until C2.

---

#### 2. Address handling and host-key trust path — **Findings**

- **[Should-fix] `ssh-keygen -lf` on `amdserver_hostkey` exposes AMDServer's LAN address**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L95-L96)
  - **What's wrong:** `amdserver_hostkey` is in `known_hosts` format (`<AMDServer LAN address> ssh-ed25519 <key>`). Running `ssh-keygen -lf amdserver_hostkey` on aiserver prints `256 SHA256:<fp> <AMDServer LAN address> (ED25519)`. Part C's redaction header is scoped to AMDServer commands, so the local aiserver fingerprint check can leak AMDServer's LAN address into the transcript.
  - **Fix:** Explicitly strip/redact the comment field on aiserver in C1, e.g. `ssh-keygen -lf <scratch>/amdserver_hostkey | awk '{print $1, $2, $NF}'` (or pipe through the same `sed` redaction).

- **[Note] `sed` dot-escaping in B2 and `ssh-keygen -F` extraction in section 3**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L53-L55), [L79-L83](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L79-L83)
  - **What's wrong:** (a) In `sed "s/$A/<amdserver-lan>/g"`, dots in an IPv4 address act as regex wildcards; escaping dots avoids accidental redaction of unrelated output. (b) `ssh-keygen -F` outputs a `# Host ...` comment line and may emit multiple key types (or hashed hostnames if `HashKnownHosts yes` is set). `validate_hostkey_file()` ([w2_install.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh#L81-L97)) fails closed on this, so it is not a security hole, just a run-time snag.
  - **Fix:** Escape dots in B2 (`A_RE=$(printf '%s' "$A" | sed 's/\./\\./g')`) and note in section 3 to take the single unhashed `ssh-ed25519` line from `ssh-keygen -F`.

- **Host-key trust path (Good enough):** Sound end-to-end. The key comes from `~/.ssh/known_hosts` (verified by Titan logins since E7), is hashed by the owner in `/root/run/w2/amdserver_hostkey`, validated and installed atomically into `/etc/gs-watch/known_hosts` (`root:gs-watch 0640`), and cross-checked in C1 against AMDServer's `/etc/ssh/ssh_host_ed25519_key.pub`.

---

#### 3. Rollback rules in D and section 5 — **Findings**

- **[Should-fix] SELinux denial rollback in D leaves both machines inconsistent**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L128)
  - **What's wrong:** On an AMDServer SELinux denial, D empties `authorized_keys/gsmon` but does not roll back W2 on aiserver. That leaves `gs-watch-pull.timer` hitting AMDServer every 15 minutes and logging `ALERT: ssh_failed` / `pull_missed` until investigation finishes.
  - **Fix:** On any SELinux denial on AMDServer, empty `authorized_keys/gsmon` **and** roll back W2 on aiserver (B3 / section 5).

- **[Should-fix] Incomplete pre-decided failure matrix in D (and no C3 failure rule)**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L102-L103), [L124-L131](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L124-L131)
  - **What's wrong:** D does not decide in advance what to do for:
    - `ssh_timeout` (same class as `ssh_failed`),
    - `status_stale` (telemetry freshness, not safety — likely keep and check `gsmon-status.timer`),
    - `gs-watch-liveness` alerts (`pull_missed`, `pull_state_future_skew`) or systemd/sandbox/SELinux failure on aiserver,
    - `Accepted publickey for gsmon` count `0` on AMDServer,
    - C3 (`w1_build.sh check`) failing after C2.
  - **Fix:** Add explicit rollback/keep entries for those cases (roll back both on C3 failure, `ssh_timeout` unresolved in 10 min, `Accepted publickey` = 0, or aiserver unit/SELinux failure; keep on `status_stale` and inspect `gsmon-status.timer`).

- **[Note] Post-rollback verification missing in section 5**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L141-L145)
  - **What's wrong:** Section 5 gives the rollback commands (which do leave both machines consistent, preserving `gs-watch` user/key/data on aiserver while revoking access on AMDServer), but doesn't verify the rolled-back state.
  - **Fix:** Add post-rollback checks: `sudo bash /root/w1_build.sh check` on AMDServer (empty `authorized_keys/gsmon` passes) and `systemctl is-active gs-watch-pull.timer gs-watch-liveness.timer` (`inactive`) on aiserver.

---

#### 4. Root-route commands in B — **Findings**

- **[Should-fix] `sudo sh -c 'set -o pipefail; ...'` is not portable POSIX `sh`**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L79-L83)
  - **What's wrong:** `pipefail` is a bash option (not supported by `dash` or older POSIX `sh`). Relying on `/bin/sh` being `bash` is fragile.
  - **Fix:** Change `sudo sh -c` to `sudo bash -c` and use `set -euo pipefail`.

- **[Should-fix] B1's `for` loop can fail silently and uses unguarded globs under `sudo`**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L72-L73)
  - **What's wrong:**
    1. `for f in /tmp/w2/*; do install ... "$f" /root/run/w2/; done` has no `set -e`, so a failed `install` on any file except the last is masked and the command exits `0`.
    2. Globs (`*`) in `/tmp/w2/` and `/root/run/w2/` copy/hash any stray file and don't fail if one of the 10 expected files is missing (unlike runbook 17 section 3, which names every file explicitly).
  - **Fix:** Create `/tmp/w2` with `0700` in A1, and use `sudo bash -c` with `set -euo pipefail` and the 10 explicit filenames in both the `install` loop and `sha256sum`:
    ```bash
    sudo bash -c 'set -euo pipefail; for f in w2_install.sh schema.py gs-watch-pull gs-watch-liveness gs-watch-pull.service gs-watch-pull.timer gs-watch-liveness.service gs-watch-liveness.timer amdserver_ip amdserver_hostkey; do install -o root -g root -m 0700 "/tmp/w2/$f" "/root/run/w2/$f"; done'
    sudo bash -c 'cd /root/run/w2 && sha256sum w2_install.sh schema.py gs-watch-pull gs-watch-liveness gs-watch-pull.service gs-watch-pull.timer gs-watch-liveness.service gs-watch-liveness.timer amdserver_ip amdserver_hostkey'
    ```

---

#### 5. Consistency with runbook 17's discipline — **Findings**

- **[Should-fix] `ausearch` in D is missing `sudo`, and `<C start>` is never recorded**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L92-L109), [L122](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L122)
  - **What's wrong:** `ausearch --input-logs -m avc,user_avc -ts <C start>` lacks `sudo` (compare [17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L106)), so it will fail reading `/var/log/audit/audit.log` (`0600 root:root`). Part C also never records `date +%T` as `<C start>` before C2 (compare runbook 17 A1).
  - **Fix:** Add `date +%T` at the start of C (along with a quick pre-flight check: `getenforce` is `Enforcing`, `gsmon-status.timer` is active, `/etc/ssh/authorized_keys/gsmon` is empty `root:gsmon 640`), and change D to `sudo ausearch --input-logs -m avc,user_avc -ts <C start>`.

- **[Should-fix] Missing `ssh -O exit amdserver` in E and C2 temp-file cleanup on AMDServer**
  - **Where:** [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L97-L101), [L133-L139](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L133-L139)
  - **What's wrong:** (a) Unlike runbook 17 C5 ([17_plan_E8_W1_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/17_plan_E8_W1_window.md#L145)), Part E does not close the multiplexed Titan SSH session (`ssh -O exit amdserver`), leaving the session open after the window. (b) C2 writes the key from a temporary file on AMDServer (which contains aiserver's LAN address) without removing it.
  - **Fix:** In C2, create the temp file with `mktemp` (`0600`) and `rm -f` it immediately after `sudo install`. In E, add `ssh -O exit amdserver`.

- **Good enough as-is:** Owner hash verification (P1 + B1), post-window records in E1 (`expression_record_aiserver.md`, `amdserver/AGENT.md` live + mirror, `SPEC.md` section 9, `STATE_OF_THE_REALM.md`), `/tmp/w2/` cleanup while keeping `/root/run/w2/` (E2), and the Proving Ground note (E3) all match runbook 17's discipline.

---

**Final Verdict: LGTM with changes**
