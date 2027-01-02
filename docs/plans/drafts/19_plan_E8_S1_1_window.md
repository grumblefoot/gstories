# S1.1 install and S1 network-checks window on AMDServer (draft 0.5)

Draft 0.5, 2027-01-01, by Generation 2 of the royal chat. Reviewed by Claude Opus across four rounds:
- Round 1 on 0.1 (`docs/audits/s1_1_window_0.1_r1_claude.md`, `not ready`: mapped in section 8);
- Round 2 on 0.2 (`docs/audits/s1_1_window_0.2_r2_claude.md`, `not ready`: mapped in section 9);
- Round 3 on 0.3 (`docs/audits/s1_1_window_0.3_r3_claude.md`, `not ready`: mapped in section 10);
- Round 4 on 0.4 (`docs/audits/s1_1_window_0.4_r4_claude.md`, `LGTM with changes`: 0 blocking, 2 should-fix, 4 notes;
  all applied in 0.5, mapped in section 11);
- Round 5 on 0.5 (`docs/audits/s1_1_window_0.5_r5_claude.md`, **clean `LGTM`**: 0 blocking, 0 should-fix; 2 optional
  prose notes applied in place).

**Nothing here runs without the owner's go.** Installs Steward **S1.1** (`amdserver/e8/h1/gs-update`, merged
`a69648d9` / `eca8f691`, Claude Opus R3 LGTM) on AMDServer and runs S1's deferred network and failure checks
(**checks 3 and 7–11** from `nobility/steward/PLAN.md` v0.10) in one quiet owner Titan window, now that W1 and W2
are live and pulling `status.json` every 15 minutes (`amdserver/AGENT.md`, 2027-01-01).

**Why this window matters:** S1 went live on 2026-12-31 (`gs-update` `72187d3e…`) with offline guard checks only
(checks 1, 2, 4, 5, 6 in `16_plan_E8_W1_S1_window.md` 0.2). Deferring the network and failure checks was safe
while only root could invoke `gs-update`; all of checks 3 and 7–11 must pass on AMDServer **before** Steward S2
installs `/etc/sudoers.d/gsstew` (`16_plan_E8_W1_S1_window.md` section 5). S1.1 aligns `gs-update` with frozen
Contract v1.1 (`116a9dfa…`):
1. `select_llm_chat_unit()` falls back to scanning `/etc/systemd/system/multi-user.target.wants/` for concrete
   `llm-chat@*.service` symlinks (matching Watcher W1.2) instead of `systemctl list-unit-files`.
2. `STATIC_STACK_UNITS` adds `forebuilding.service` for the deleted-`/usr/` mapping scan.

## 1. Before it starts

| # | Precondition | Who |
|---|---|---|
| P0 | The Proving Ground's S1.1 + checks 3, 7–11 rehearsal passed (0 skipped checks, 0 AVCs, rehearsing the exact extracted blocks `A1`, `B3`, `C1`, `C2`, `C3`, `C4`, and `C5` verification — including C2.2 over a multiplexed `ControlMaster` SSH socket, a negative test that `[[ "$SET" != *"elements = {"* ]]` fails when `update_cg` is populated, and a disconnect-ignoring stub confirming C2.2's 25 s SIGKILL backstop fires without hanging), was inspected by the royal chat, and is merged into `main` (`AGENTS.md` step 6) | royal chat, owner |
| P1 | The two files on `main` match section 2 (owner's own `sha256sum`) | owner |
| P2 | This runbook reviewed to a clean `LGTM` by `claude-goldfish` applying `docs/reviewers/security-architect.md` (cross-family: Generation 2 is Gemini) and the owner's go | owner |
| P3 | **A quiet household time** picked by the owner, household told ahead of time: Check 7 briefly stops and restarts `egress-rules.service` (~10–15 s rules/unit cycle), which restarts the v0.1 stack and reloads the 26B model (~30–45 s chat interruption); Check 10 runs a real `gs-update` | owner |
| P4 | The Titan with the owner to open the SSH window, and for one fresh login check at E2 before closing the window (or for recovery if needed) | owner |
| P5 | Non-empty LAN addresses of aiserver and AMDServer held only in the royal chat's `0600` scratch files (`$AISERVER_IP_FILE`, `$AMDSERVER_IP_FILE`), never in git or a transcript (section 3) | royal chat |

Not in this window: Steward S2–S4 (`gsstew` account, wrappers, keys, timer); rebooting AMDServer if Check 10
reports `needs_reboot: true` (decided separately with the owner after reading the package list); W3 phone alerts.

## 2. What gets installed (hashes on `main`)

| File | SHA-256 | Goes to |
|---|---|---|
| `amdserver/e8/s1_gs_update_deploy.sh` | `e195befb427ed143b38c4ac1ca8c8932a03cd24d97edbea4d96cb7dab1a989de` | `/root/run/s1_1/s1_gs_update_deploy.sh` (runs and stays there) |
| `amdserver/e8/h1/gs-update` (S1.1) | `f0eabecbb2ecf8d835e8b824d29b2a8f7b729a17a53f7167a649b6b8a7feb647` | `/root/run/s1_1/h1/gs-update`, installed to `/usr/local/sbin/gs-update` (`0755`, `root:root`, `bin_t`) |

**Preserved untouched on AMDServer** (Claude R2 Note 1 / R3 Note A in `nobility/steward/HANDOFF.md`):
- `/root/run/w1s1/s1_gs_update_deploy.sh` (`e195befb…`) and `/root/run/w1s1/h1/gs-update` (`72187d3e1571259bf205c5f63b9c9b34db6f8d252e9e81d0f4e0397b209df7f2`, S1): kept so reverting S1.1 → S1 is one command (`sudo bash /root/run/w1s1/s1_gs_update_deploy.sh apply`) without dropping S1's guards.
- `/root/s1-backup/gs-update.pre-s1` (`b2f1c494…`, pre-S1): `s1_gs_update_deploy.sh apply` sees the existing backup and preserves it untouched (`preserving existing pre-S1 backup at /root/s1-backup/gs-update.pre-s1`).

## 3. Access, staging, and redaction

- **Window discipline:** `ssh amdserver` opens the multiplexed Titan connection (`~/.ssh/cm/`). Keep build chats
  idle during the window (`nobility_seed.md` section 2c), and end the window with `ssh -O exit amdserver` **only
  after** E2's fresh login check passes.
- **Redaction and shell discipline (R1 finding 2; R2 findings 1, 3, 4 and note 11; R3 finding 6 and note 8):**
  - Neither aiserver's nor AMDServer's LAN address may appear in typed commands, transcripts, or git. Both scratch
    IP files (`$AISERVER_IP_FILE`, `$AMDSERVER_IP_FILE`) are asserted non-empty before redacting.
  - On aiserver, foreground window commands pipe combined output through `2>&1 | sed` replacing both escaped LAN
    addresses (`${IP//./\\.}`) with `<aiserver-lan>` and `<amdserver-lan>`, using `set -o pipefail` on the outer
    pipeline.
  - **All fenced code blocks in this runbook sit at column 0** (unindented), so `<<'EOF'` / `<<'PY'` heredocs and
    Python blocks extract and run verbatim without leading whitespace.
  - Inside remote scripts (`sudo bash -s <<'EOF'`), capture expected nonzero exits with `RC=0; OUT=$(…) || RC=$?`;
    add `</dev/null` (or `ssh -n`) to any inner `sudo` or `ssh` command so it cannot consume remaining stdin lines;
    never negate a pipeline with `!` as a bare assertion under `set -e` (bash exempts `! …` from `set -e`: capture
    `SET=$(nft list set …)` and test `[[ "$SET" != *"elements = {"* ]]`); never pipe into `grep -q` under `pipefail`;
    and register an `EXIT` trap only **after** pre-checking that no real unit/mark is already at the synthetic path,
    removing **only** synthetic artifacts created by that step.
- **Stage and copy to root, then hash the root copies:**
  1. Create the remote staging directory (`0700`) and `scp` the two files using full paths (`~` under `sudo` is
     root's):

```bash
ssh -n amdserver 'install -d -m 0700 /home/amdserveradmin/staging-s1_1'
scp amdserver/e8/s1_gs_update_deploy.sh amdserver/e8/h1/gs-update amdserver:/home/amdserveradmin/staging-s1_1/
```

  2. On AMDServer, copy into `/root/run/s1_1/` (`root:root 0700`):

```bash
sudo install -d -o root -g root -m 0700 /root/run /root/run/s1_1 /root/run/s1_1/h1
sudo install -o root -g root -m 0700 /home/amdserveradmin/staging-s1_1/s1_gs_update_deploy.sh /root/run/s1_1/s1_gs_update_deploy.sh
sudo install -o root -g root -m 0700 /home/amdserveradmin/staging-s1_1/gs-update /root/run/s1_1/h1/gs-update
```

  3. Hash all five root-owned files (explicit paths inside `sudo bash -s`, no caller-expanded globs): the two new S1.1
     files, the two preserved `/root/run/w1s1/` S1 revert files, and `/root/s1-backup/gs-update.pre-s1`:

```bash
sudo bash -s <<'EOF'
set -euo pipefail
sha256sum \
  /root/run/s1_1/s1_gs_update_deploy.sh \
  /root/run/s1_1/h1/gs-update \
  /root/run/w1s1/s1_gs_update_deploy.sh \
  /root/run/w1s1/h1/gs-update \
  /root/s1-backup/gs-update.pre-s1
EOF
```

     Five lines; the **owner** checks `/root/run/s1_1/` against section 2 (`e195befb…` and `f0eabecb…`) and confirms
     `/root/run/w1s1/` (`e195befb…` and `72187d3e…`) plus `/root/s1-backup/gs-update.pre-s1` (`b2f1c494…`) before
     anything runs.

## 4. Steps

### A. Look first and persist baseline state (nothing changes on the service)

1. Persist the window's start timestamps, `/etc/dnf/versionlock.toml` hash, `dnf -C versionlock list` output, and
   the per-name `rpm -q` state of every versionlocked package (parsed directly from `/etc/dnf/versionlock.toml` via
   Python stdlib `tomllib`, recording `ABSENT:<name>` if an entry is an exclude or uninstalled so A1 never aborts mid-query,
   while checking the expected `40` entries on AMDServer) into `/root/run/s1_1/` (`root:root 0600`):

```bash
sudo env EXPECTED_LOCK_NAMES="${EXPECTED_LOCK_NAMES:-40}" bash -s <<'EOF'
set -euo pipefail
umask 077
printf 'T_START=%s\nEPOCH_START=%s\n' "$(LC_ALL=C date +%H:%M:%S)" "$(date +%s)" > /root/run/s1_1/baseline.env
sha256sum /etc/dnf/versionlock.toml > /root/run/s1_1/versionlock.toml.sha256
dnf -C versionlock list | LC_ALL=C sort > /root/run/s1_1/versionlock.before
/usr/bin/python3 -IB - <<'PY' > /root/run/s1_1/locked_rpms.before
import os, pathlib, subprocess, tomllib
data = tomllib.loads(pathlib.Path("/etc/dnf/versionlock.toml").read_text(encoding="utf-8"))
names = sorted({pkg["name"] for pkg in data.get("packages", []) if "name" in pkg})
expected = int(os.environ.get("EXPECTED_LOCK_NAMES", "40"))
if expected > 0:
    assert len(names) == expected, f"expected {expected} locked package names, got {len(names)}"
lines = []
for n in names:
    r = subprocess.run(["/usr/bin/rpm", "-q", "--qf", "%{NEVRA}\n", n], capture_output=True, text=True)
    if r.returncode == 0:
        for ln in sorted(x for x in r.stdout.splitlines() if x.strip()):
            lines.append(f"INSTALLED:{n}:{ln}")
    else:
        lines.append(f"ABSENT:{n}")
print("\n".join(lines))
PY
sha256sum /root/run/s1_1/versionlock.before /root/run/s1_1/locked_rpms.before
cat /root/run/s1_1/baseline.env
EOF
```

2. `getenforce` (`Enforcing`); `systemctl --failed` (`0 loaded units listed`); `systemctl is-active egress-rules
   tailscaled llm-chat@hauhau llm-embed sillytavern stfront spm-engine spm-proxy gsmon-status.timer` (all `active`).
3. `spm-postgres` active and ready:
   - `cat "/sys/fs/cgroup/user.slice/user-$(id -u spm).slice/user@$(id -u spm).service/app.slice/spm-postgres.service/cgroup.events"` (`populated 1`), and
   - `sudo -u spm -H bash -c 'cd /var/lib/spm && HOME=/var/lib/spm XDG_RUNTIME_DIR="/run/user/$(id -u)" podman exec spm-postgres pg_isready -U spm_user -d spm'` (`accepting connections`).
4. Current S1 and firewall state:
   - `sudo sha256sum /usr/local/sbin/gs-update` is `72187d3e1571259bf205c5f63b9c9b34db6f8d252e9e81d0f4e0397b209df7f2`;
   - `sudo ls -la /var/lib/gs-update/` shows no `unreviewed`, no `installing`, and no `last-run.json` (if any file
     exists unexpectedly, **stop** and inspect before proceeding);
   - `sudo test ! -e /etc/sudoers.d/gsstew` (S2 is not installed yet);
   - `RC=0; sudo rpm -q cockpit-packagekit >/dev/null 2>&1 || RC=$?; test "$RC" -ne 0` (`cockpit-packagekit` absent);
   - `sudo nft -c -f /etc/nftables/egress.nft` exits `0` (proves `/etc/nftables/egress.nft` and `egress.local.nft`
     validate cleanly **before** C1 ever stops `egress-rules.service`);
   - Record all cgroup sets in `table inet egress`: `sudo nft list set inet egress tailscaled_cg` contains
     `elements = {`, and `sudo nft list set inet egress update_cg` exists with no `elements = {` (`user@986.service`
     uses `Requires=egress-rules.service`, not `NFTSet=`, verified in `amdserver/e7/p1_host_prep.sh` lines 181–186);
   - Record baseline drop counters from `sudo nft list table inet egress`.

### B. Install S1.1 and re-verify offline guards (~5 minutes)

1. **Apply S1.1:**
   `sudo bash /root/run/s1_1/s1_gs_update_deploy.sh apply`
   Expect: `preserving existing pre-S1 backup at /root/s1-backup/gs-update.pre-s1` and
   `installed /usr/local/sbin/gs-update (0755, sha256: f0eabecbb2ecf8d835e8b824d29b2a8f7b729a17a53f7167a649b6b8a7feb647)`.
2. **Check S1.1 + SELinux label:**
   - `sudo bash /root/run/s1_1/s1_gs_update_deploy.sh check`: `1` `check PASS:` line, exit `0` (verifies `0:0`, `0755`,
     Python AST syntax, SHA-256 against `/root/run/s1_1/h1/gs-update`, and `REFUSED_ARGS` exit `64`).
   - `ls -Z /usr/local/sbin/gs-update` shows type `bin_t`.
3. **Quick offline guard spot-check on S1.1** (passes `download` mode so even a hypothetical open guard could never
   install packages or write a real mark, pre-checks `/var/lib/gs-update/` is empty before arming `cleanup()`, and
   only removes our exact synthetic test markers):

```bash
sudo bash -s <<'EOF'
set -euo pipefail
[[ ! -e /var/lib/gs-update/unreviewed && ! -L /var/lib/gs-update/unreviewed ]]
[[ ! -e /var/lib/gs-update/installing && ! -L /var/lib/gs-update/installing ]]

SYNTH_BODY='{"version":1,"synthetic_b3":true}'
cleanup() {
  if [[ -f /var/lib/gs-update/unreviewed && ! -L /var/lib/gs-update/unreviewed ]]; then
    if [[ "$(cat /var/lib/gs-update/unreviewed 2>/dev/null || true)" == "$SYNTH_BODY" ]]; then
      rm -f /var/lib/gs-update/unreviewed
    fi
  fi
  if [[ -L /var/lib/gs-update/installing ]]; then
    rm -f /var/lib/gs-update/installing
  fi
}
trap cleanup EXIT

# 1. Pre-existing 0644 lock + regular synthetic unreviewed file -> 76, lock tightened to 600
touch /run/gs-update.lock && chmod 0644 /run/gs-update.lock
printf '%s\n' "$SYNTH_BODY" > /var/lib/gs-update/unreviewed
RC=0; OUT=$(/usr/local/sbin/gs-update download) || RC=$?
[[ "$RC" -eq 76 && "$OUT" == "REFUSED_UNREVIEWED" ]]
[[ "$(stat -c '%a' /run/gs-update.lock)" == "600" ]]

# 2. Symlink installing mark -> 76
rm -f /var/lib/gs-update/unreviewed
ln -s /nonexistent /var/lib/gs-update/installing
RC=0; OUT=$(/usr/local/sbin/gs-update download) || RC=$?
[[ "$RC" -eq 76 && "$OUT" == "REFUSED_UNREVIEWED" ]]

# 3. Held flock -> 75 for gs-update AND 75 for interim clearing command (mark preserved)
(
  flock -x 9
  RC1=0; OUT1=$(/usr/local/sbin/gs-update download) || RC1=$?
  [[ "$RC1" -eq 75 && "$OUT1" == "REFUSED_LOCKED" ]]
  RC2=0
  bash -c 'umask 077; exec 9>>/run/gs-update.lock; chmod 0600 /run/gs-update.lock; flock -n 9 || exit 75; rm -f /var/lib/gs-update/installing' || RC2=$?
  [[ "$RC2" -eq 75 && -L /var/lib/gs-update/installing ]]
) 9>>/run/gs-update.lock

cleanup
trap - EXIT
[[ -z "$(ls -A /var/lib/gs-update)" ]]
echo "B3 OFFLINE GUARDS: PASS"
EOF
```

### C. S1 network and failure checks (3, 7–11), ordered so live `gs-update` runs last (~20 minutes)

Check 10 (real `gs-update`, which may install packages and write a real `unreviewed` mark) runs **last** (C5).
**Gate:** If any check in B or C1–C4 fails in a way its step doesn't explain, clean up that step's synthetic
artifacts, **do not run C5**, and apply section D.

#### C1. Check 7 — `REFUSED_EGRESS_INACTIVE` (inside a 5-minute dead-man's switch)

Stopping `egress-rules.service` stops the v0.1 stack (`Requires=`), `user@986.service` (`spm-postgres`), and
`tailscaled` (`PartOf=`), and removes `table inet egress` (`ExecStop=`) for ~10–15 seconds while units stop and
restart. A4 already verified `nft -c -f /etc/nftables/egress.nft` passes.

1. **Arm dead-man's switch** (`s1-1-deadman.timer`, with `--collect` and gated on `egress-rules` + `table inet egress`
   coming up before starting `tailscaled`, `user@986`/`spm-postgres`, and the stack in dependency order):

```bash
sudo systemd-run --quiet --collect --on-active=5m --unit=s1-1-deadman /bin/bash -c '
  systemctl start egress-rules.service || systemctl start egress-rules.service
  systemctl is-active --quiet egress-rules.service && nft list table inet egress >/dev/null 2>&1 || exit 1
  systemctl start tailscaled.service "user@$(id -u spm).service"
  sudo -u spm -H bash -c "cd /var/lib/spm && HOME=/var/lib/spm XDG_RUNTIME_DIR=/run/user/\$(id -u) systemctl --user start spm-postgres.service" </dev/null || true
  systemctl start llm-chat@hauhau.service llm-embed.service spm-engine.service spm-proxy.service sillytavern.service stfront.service
'
```

2. **Stop `egress-rules`, confirm it is down before calling `gs-update`, and immediately restore in dependency order**
   (`</dev/null` on inner `sudo -u spm` so it cannot consume stdin from `bash -s`):

```bash
sudo bash -s <<'EOF'
set -uo pipefail
systemctl stop egress-rules.service
if ! systemctl is-active --quiet egress-rules.service && ! nft list table inet egress >/dev/null 2>&1; then
  RC=0; OUT=$(/usr/local/sbin/gs-update) || RC=$?
else
  OUT="SKIP_EGRESS_STILL_UP"
  RC=99
fi

# Restore egress-rules first (retry once if needed) and verify table exists before starting anything else
systemctl start egress-rules.service || systemctl start egress-rules.service
if ! systemctl is-active --quiet egress-rules.service || ! nft list table inet egress >/dev/null 2>&1; then
  echo "FATAL: egress-rules failed to reload; leaving services stopped" >&2
  exit 1
fi

systemctl start tailscaled.service "user@$(id -u spm).service"
sudo -u spm -H bash -c 'cd /var/lib/spm && HOME=/var/lib/spm XDG_RUNTIME_DIR="/run/user/$(id -u)" systemctl --user start spm-postgres.service' </dev/null
systemctl start llm-chat@hauhau.service llm-embed.service spm-engine.service spm-proxy.service sillytavern.service stfront.service
printf 'OUT=%s RC=%d\n' "$OUT" "$RC"
EOF
```

   Expect: `OUT=REFUSED_EGRESS_INACTIVE RC=77`.
   **If `FATAL: egress-rules failed to reload` fires:** leave the stack services stopped (fail-closed), keep the SSH
   session open, stop `s1-1-deadman.timer` so it doesn't loop, diagnose `sudo nft -c -f /etc/nftables/egress.nft`
   and `journalctl -u egress-rules.service`, and report to the owner (do **not** run C2–C5).
3. **Verify `last-run.json`, cgroup sets, stack + Postgres recovery, and cancel the dead-man's switch:**
   - Confirm `/var/lib/gs-update/unreviewed` and `installing` are absent, `sudo cat /var/lib/gs-update/last-run.json`
     shows `"result":"refused_egress_inactive"` and `"packages_count":0`, then remove `last-run.json`.
   - Confirm `egress-rules`, `tailscaled`, and all 6 stack units are `active`; `nft list set inet egress tailscaled_cg`
     contains `elements = {` and `update_cg` does not; `spm-postgres` `cgroup.events` reads `populated 1` and
     `pg_isready` reports `accepting connections`; health endpoints `8000` (`/csrf-token` `200`) and
     `8081`/`8082`/`5050`/`4005` `/health` (`200`, polling up to 45 s for `llm-chat@hauhau` to finish loading on the
     GPUs).
   - Cancel the switch: `sudo systemctl stop s1-1-deadman.timer` and confirm `RC=0; systemctl is-active
     s1-1-deadman.timer || RC=$?` is `inactive` (`RC != 0`) and `journalctl -u s1-1-deadman.service` has no entries.

#### C2. Check 8 — Forced download failure + SSH disconnect mid-download (without TTY and with PTY)

Run Check 8 **before** Check 3 warms the `dnf` cache so `gs-update-dl.service` stays in metadata download long
enough (>5 s) to cut the client mid-download. *(Note: `dnf clean metadata` in 8b/8c clears cached metadata across
repos; `gs-update` refreshes `fedora` and `updates`, which is harmless to the stack.)*

1. **8a — Forced download failure (volatile `/run` drop-in, zero bytes fetched, guarded `cleanup()`):**

```bash
sudo bash -s <<'EOF'
set -euo pipefail
[[ ! -e /run/systemd/system/gs-update-dl.service.d ]]
[[ ! -e /var/lib/gs-update/unreviewed && ! -e /var/lib/gs-update/installing ]]

cleanup() {
  rm -rf /run/systemd/system/gs-update-dl.service.d
  systemctl daemon-reload
  if [[ ! -e /var/lib/gs-update/unreviewed && ! -e /var/lib/gs-update/installing && -f /var/lib/gs-update/last-run.json ]]; then
    if grep '"result":"failed_download"' /var/lib/gs-update/last-run.json >/dev/null 2>&1; then
      rm -f /var/lib/gs-update/last-run.json
    fi
  fi
}
trap cleanup EXIT

install -d -m 0755 /run/systemd/system/gs-update-dl.service.d
printf '[Service]\nExecStartPre=/usr/bin/false\n' > /run/systemd/system/gs-update-dl.service.d/99-s1-check8.conf
systemctl daemon-reload

RC=0; OUT=$(/usr/local/sbin/gs-update) || RC=$?
printf 'OUT=%s RC=%d\n' "$OUT" "$RC"
[[ "$RC" -eq 78 && "$OUT" == "FAILED_DOWNLOAD" ]]
SET=$(nft list set inet egress update_cg)
[[ "$SET" != *"elements = {"* ]]
[[ ! -e /var/lib/gs-update/unreviewed && ! -e /var/lib/gs-update/installing && ! -e /run/gs-update.running ]]
grep '"result":"failed_download"' /var/lib/gs-update/last-run.json >/dev/null

cleanup
trap - EXIT
[[ ! -e /var/lib/gs-update/last-run.json ]]
echo "C2.8a FORCED DOWNLOAD FAILURE: PASS"
EOF
```

2. **8b & 8c — SSH disconnect mid-download without TTY (`no_tty`) and with PTY (`pty`), run from aiserver:**
   Run the exact Python driver below on **aiserver** with a runner command timeout of **at least 15 minutes (`900 s`)**
   (`set -euo pipefail` stops immediately before `pty` if `no_tty` fails). It traps `SIGTERM`/`SIGHUP` into `SystemExit`
   so `finally:` still closes the client and runs the backstop on an outer timeout, and accepts `SSH_BASE_CMD` (default
   `"ssh"`) and `SSH_TARGET` (`"amdserver"` in the window; in the Proving Ground rehearsal, set `SSH_BASE_CMD` to
   `ssh -p 2222 -i /var/lib/proving-ground/ssh/id_ed25519 …` with a `ControlMaster` socket and
   `SSH_TARGET="rehearsal@127.0.0.1"` so the exact same text runs over a multiplexed SSH connection):

```bash
set -euo pipefail
for MODE in no_tty pty; do
  AISERVER_IP_FILE="$AISERVER_IP_FILE" AMDSERVER_IP_FILE="$AMDSERVER_IP_FILE" \
    SSH_BASE_CMD="${SSH_BASE_CMD:-ssh}" SSH_TARGET="${SSH_TARGET:-amdserver}" \
    /usr/bin/python3 -IB - "$MODE" <<'PY'
import os, pathlib, pty, select, shlex, signal, subprocess, sys, time

_in_signal = False
def _handle_term(signum, _frame):
    global _in_signal
    if not _in_signal:
        _in_signal = True
        sys.exit(128 + signum)

for _sig in (signal.SIGTERM, signal.SIGHUP):
    signal.signal(_sig, _handle_term)

mode = sys.argv[1]
assert mode in ("no_tty", "pty"), f"bad mode: {mode!r}"
ssh_base = shlex.split(os.environ.get("SSH_BASE_CMD", "ssh"))
assert ssh_base, "SSH_BASE_CMD must not be empty"
target = os.environ["SSH_TARGET"]
ai_ip = pathlib.Path(os.environ["AISERVER_IP_FILE"]).read_text(encoding="utf-8").strip()
amd_ip = pathlib.Path(os.environ["AMDSERVER_IP_FILE"]).read_text(encoding="utf-8").strip()
assert ai_ip and amd_ip, "AISERVER_IP_FILE and AMDSERVER_IP_FILE must both be non-empty"

def redact(text: str) -> str:
    return text.replace(ai_ip, "<aiserver-lan>").replace(amd_ip, "<amdserver-lan>")

def ssh_root(script: str, *, check: bool = True) -> subprocess.CompletedProcess[str]:
    res = subprocess.run(
        [*ssh_base, "-T", target, "sudo", "bash", "-s"],
        input=script,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=60,
    )
    if check and res.returncode != 0:
        sys.stderr.write(redact(res.stdout or "") + "\n")
        raise SystemExit(f"remote script failed rc={res.returncode} in mode={mode}")
    return res

# 1. Pre-check on AMDServer: refuse if real marks or non-failed_download last-run.json exist;
#    clean dnf metadata; return AMDServer's own epoch timestamp for journal filtering.
pre = ssh_root("""
set -euo pipefail
[[ ! -e /var/lib/gs-update/unreviewed && ! -L /var/lib/gs-update/unreviewed ]]
[[ ! -e /var/lib/gs-update/installing && ! -L /var/lib/gs-update/installing ]]
if [[ -f /var/lib/gs-update/last-run.json ]]; then
  grep '"result":"failed_download"' /var/lib/gs-update/last-run.json >/dev/null
  rm -f /var/lib/gs-update/last-run.json
fi
dnf clean metadata >/dev/null 2>&1
date +%s
""")
t_drop = int(pre.stdout.strip().splitlines()[-1])

master_fd = -1
proc = None
passed = False

def drain_pty() -> None:
    if master_fd < 0:
        return
    while True:
        r, _, _ = select.select([master_fd], [], [], 0)
        if not r:
            break
        try:
            if not os.read(master_fd, 4096):
                break
        except OSError:
            break

def close_client() -> None:
    global master_fd
    if master_fd >= 0:
        drain_pty()
        try:
            os.close(master_fd)
        except OSError:
            pass
        master_fd = -1
    if proc is not None and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()

KNOWN_GUARD_WORDS = frozenset({
    "NO_INSTALL_DETECTED",
    "STOP_STILL_RUNNING",
    "STOP_REAL_MARK_PRESENT",
    "STOP_REAL_INSTALL_RESULT",
})

def guard_and_kill_backstop() -> str:
    # Kill any lingering download unit, then wait on /run/gs-update.lock in place so gs-update
    # has finished writing marks/last-run.json before inspecting them. Return GUARD_UNCONFIRMED
    # on any SSH/sudo error or unexpected output.
    try:
        res = ssh_root("""
set -uo pipefail
systemctl kill -s SIGKILL gs-update-dl.service 2>/dev/null || true
LOCK_OK=1
(
  umask 077
  exec 9>>/run/gs-update.lock
  flock -w 30 9 || exit 75
) || LOCK_OK=0
if [[ "$LOCK_OK" -ne 1 ]]; then
  echo "STOP_STILL_RUNNING"
  exit 0
fi
if [[ -e /var/lib/gs-update/unreviewed || -L /var/lib/gs-update/unreviewed || -e /var/lib/gs-update/installing || -L /var/lib/gs-update/installing ]]; then
  echo "STOP_REAL_MARK_PRESENT"
  exit 0
fi
if [[ -f /var/lib/gs-update/last-run.json ]] && grep -E '"result":"(ok_installed|failed_install)"' /var/lib/gs-update/last-run.json >/dev/null 2>&1; then
  echo "STOP_REAL_INSTALL_RESULT"
  exit 0
fi
echo "NO_INSTALL_DETECTED"
""", check=False)
    except Exception:
        return "GUARD_UNCONFIRMED"
    if res.returncode != 0:
        return "GUARD_UNCONFIRMED"
    lines = [ln.strip() for ln in redact(res.stdout or "").splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    return last if last in KNOWN_GUARD_WORDS else "GUARD_UNCONFIRMED"

try:
    # 2. Spawn SSH client without pipeline or local pipe read (DEVNULL in no_tty avoids blocking on
    #    OpenSSH mux master stdout/stderr copies; detached PTY in pty mode avoids SIGTTIN).
    if mode == "no_tty":
        proc = subprocess.Popen(
            [*ssh_base, "-T", target, "sudo", "/usr/local/sbin/gs-update"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
        )
    else:
        master_fd, slave_fd = pty.openpty()
        proc = subprocess.Popen(
            [*ssh_base, "-tt", target, "sudo", "/usr/local/sbin/gs-update"],
            stdin=slave_fd,
            stdout=slave_fd,
            stderr=slave_fd,
            start_new_session=True,
            close_fds=True,
        )
        os.close(slave_fd)

    # 3. Poll up to 20s for gs-update-dl.service to become active
    saw_active = False
    deadline = time.monotonic() + 20.0
    while time.monotonic() < deadline:
        drain_pty()
        probe = subprocess.run(
            [*ssh_base, "-n", target, "systemctl is-active gs-update-dl.service || true"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        )
        if (probe.stdout or "").strip() == "active":
            saw_active = True
            break
        if proc.poll() is not None:
            break
        time.sleep(0.4)

    # 4. Cut the SSH client immediately (no blocking read)
    close_client()

    if not saw_active:
        status = guard_and_kill_backstop()
        raise SystemExit(f"INCONCLUSIVE_NEVER_SAW_ACTIVE mode={mode} guard={status}")

    # 5. Wait up to 25s for gs-update-dl.service to stop and /run/gs-update.running to vanish
    #    (5s poll interval + 10s TimeoutStopSec + 10s update_cg wait)
    settled = False
    settle_deadline = time.monotonic() + 25.0
    while time.monotonic() < settle_deadline:
        chk = ssh_root("""
set -uo pipefail
st=$(systemctl is-active gs-update-dl.service 2>/dev/null || true)
if [[ "$st" != "active" && "$st" != "activating" && "$st" != "deactivating" && ! -e /run/gs-update.running ]]; then
  echo "SETTLED"
fi
""", check=False)
        if "SETTLED" in (chk.stdout or ""):
            settled = True
            break
        time.sleep(1.0)

    if not settled:
        status = guard_and_kill_backstop()
        raise SystemExit(f"FAIL_DISCONNECT_TIMEOUT mode={mode} guard={status}")

    # 6. Accidental-install guard + mode-specific journal & SIGKILL verification
    expected_jpat = (
        r"stdout disconnect or signal during download; aborting"
        if mode == "no_tty"
        else r"stdout disconnect or signal during download; aborting|download failed rc="
    )
    verify = ssh_root(f"""
set -euo pipefail
if [[ -e /var/lib/gs-update/unreviewed || -L /var/lib/gs-update/unreviewed || -e /var/lib/gs-update/installing || -L /var/lib/gs-update/installing ]]; then
  echo "STOP_REAL_MARK_PRESENT" >&2
  exit 2
fi
if [[ -f /var/lib/gs-update/last-run.json ]] && grep -E '"result":"(ok_installed|failed_install)"' /var/lib/gs-update/last-run.json >/dev/null 2>&1; then
  echo "STOP_REAL_INSTALL_RESULT" >&2
  exit 2
fi
RC_DL=0; systemctl is-active --quiet gs-update-dl.service || RC_DL=$?
[[ "$RC_DL" -ne 0 ]]
SET=$(nft list set inet egress update_cg)
[[ "$SET" != *"elements = {{"* ]]
[[ ! -e /run/gs-update.running ]]
grep '"result":"failed_download"' /var/lib/gs-update/last-run.json >/dev/null
journalctl --sync
JOUT=$(journalctl -t gs-update --since "@{t_drop}" --no-pager -o cat)
if grep 'stdout disconnect before offline install; aborting' <<<"$JOUT" >/dev/null 2>&1; then
  rm -f /var/lib/gs-update/last-run.json
  echo "INCONCLUSIVE_FINISHED_BEFORE_KILL" >&2
  exit 3
fi
grep -E '{expected_jpat}' <<<"$JOUT" >/dev/null
UOUT=$(journalctl -u gs-update-dl.service --since "@{t_drop}" --no-pager -o cat)
grep -E 'Sent signal SIGKILL|code=killed, status=9' <<<"$UOUT" >/dev/null
rm -f /var/lib/gs-update/last-run.json
echo "CHECK_8_{mode.upper()}_PASS"
""")
    passed = True
    print(redact((verify.stdout or "").strip()))
finally:
    close_client()
    if not passed:
        try:
            bstat = guard_and_kill_backstop()
            sys.stderr.write(f"backstop_on_exit mode={mode} guard={bstat}\n")
        except Exception as exc:
            sys.stderr.write(f"backstop_on_exit_error mode={mode} err={type(exc).__name__}\n")
PY
done
```

   Expect **both** `CHECK_8_NO_TTY_PASS` and `CHECK_8_PTY_PASS`.
   - **Strict repeat rule (R4 finding 1, notes 5–6; R5 notes 1–2):** Repeat an `INCONCLUSIVE_NEVER_SAW_ACTIVE` or
     `INCONCLUSIVE_FINISHED_BEFORE_KILL` mode **only if every printed `guard=` line says `NO_INSTALL_DETECTED`** and
     `sudo journalctl -t gs-update -n 20 --no-pager` on AMDServer shows no line ending in `; refused` after 8a's
     `download failed rc=` line (earlier `; refused` lines come from B3 and C1). Anything else (`GUARD_UNCONFIRMED`,
     `STOP_REAL_MARK_PRESENT`, `STOP_REAL_INSTALL_RESULT`, `STOP_STILL_RUNNING`, or `backstop_on_exit_error`) means
     **stop** — delete nothing and inspect with the owner. If a repeat's pre-check fails (for example `last-run.json`
     recorded `ok_none`), **stop and read `last-run.json`**; do not delete it to get past the pre-check.
   - If `no_tty` is repeated individually (`for MODE in no_tty`) after `sudo dnf clean all`, **`pty` must still be run
     afterwards** (`for MODE in pty`): both `CHECK_8_NO_TTY_PASS` and `CHECK_8_PTY_PASS` are required before C3.

#### C3. Check 3 — `download` mode (`DOWNLOAD_ONLY_OK`)

```bash
sudo bash -s <<'EOF'
set -euo pipefail
source /root/run/s1_1/baseline.env
RC=0; OUT=$(/usr/local/sbin/gs-update download) || RC=$?
printf 'OUT=%s BYTES=%d RC=%d\n' "$OUT" "${#OUT}" "$RC"
[[ "$RC" -eq 0 && "$OUT" == "DOWNLOAD_ONLY_OK" && "${#OUT}" -le 64 ]]
SET=$(nft list set inet egress update_cg)
[[ "$SET" != *"elements = {"* ]]
[[ ! -e /var/lib/gs-update/last-run.json && ! -e /var/lib/gs-update/unreviewed && ! -e /var/lib/gs-update/installing && ! -e /run/gs-update.running ]]
journalctl --sync
journalctl -t gs-update --since "@$EPOCH_START" --no-pager | tail -n 10
EOF
```

#### C4. Checks 9 & 11 — Deleted-`/usr/` stack scan (with S1.1 `forebuilding` + `.wants/` fallback) and `gsmon` refresh independence

Test both deterministically without disturbing any running v0.1 service or altering `/etc` unit files:

1. **Check 9 (deleted-`/usr/` mapping scan + S1.1 active AND `.wants/` fallback unit discovery):**
   Pre-checks `LoadState == not-found` for `forebuilding.service` and absence of `/usr/local/bin/gs-s1-deltest-sleep`
   **before** arming `cleanup()`, so the trap can never stop a real unit:

```bash
sudo bash -s <<'EOF'
set -euo pipefail
[[ "$(systemctl show -p LoadState --value forebuilding.service)" == "not-found" ]]
[[ ! -e /usr/local/bin/gs-s1-deltest-sleep && ! -L /usr/local/bin/gs-s1-deltest-sleep ]]

cleanup() {
  rm -f /usr/local/bin/gs-s1-deltest-sleep
  systemctl stop forebuilding.service 2>/dev/null || true
}
trap cleanup EXIT

install -o root -g root -m 0755 /usr/bin/sleep /usr/local/bin/gs-s1-deltest-sleep

/usr/bin/python3 -IB - <<'PY'
import importlib.machinery, importlib.util, subprocess, sys
ldr = importlib.machinery.SourceFileLoader("gsu", "/usr/local/sbin/gs-update")
spec = importlib.util.spec_from_loader("gsu", ldr)
gsu = importlib.util.module_from_spec(spec)
sys.modules["gsu"] = gsu
ldr.exec_module(gsu)

cfg = gsu.Config()
# 1. Active discovery returns llm-chat@hauhau.service
active_unit = gsu.select_llm_chat_unit(cfg)
assert active_unit == "llm-chat@hauhau.service", f"unexpected active_unit={active_unit!r}"

# 2. S1.1 .wants/ symlink fallback (when list-units returns 0 active instances)
empty_cfg = gsu.Config(run_cmd=lambda *a, **k: subprocess.CompletedProcess(a[0], 0, "", ""))
fallback_unit = gsu.select_llm_chat_unit(empty_cfg)
assert fallback_unit == "llm-chat@hauhau.service", f"unexpected fallback_unit={fallback_unit!r}"

# 3. Baseline deleted-/usr/ count and needs-restarting count
n0 = gsu.scan_stack_deleted_usr(cfg)
reb0, wait0 = gsu.check_needs_restarting(cfg)

# 4. Start transient forebuilding.service (--service-type=exec guarantees exec before return)
subprocess.run(
    ["/usr/bin/systemd-run", "--quiet", "--collect", "--service-type=exec",
     "--unit=forebuilding.service", "/usr/local/bin/gs-s1-deltest-sleep", "600"],
    check=True,
)
subprocess.run(["/usr/bin/rm", "-f", "/usr/local/bin/gs-s1-deltest-sleep"], check=True)

n1 = gsu.scan_stack_deleted_usr(cfg)
reb1, wait1 = gsu.check_needs_restarting(cfg)
print(f"n0={n0} n1={n1} wait0={wait0} wait1={wait1} reb1={reb1}")
assert n1 == n0 + 1, f"expected n1 == {n0 + 1}, got {n1}"
assert wait1 == wait0 + 1, f"expected wait1 == {wait0 + 1}, got {wait1}"
assert (reb1 or wait1 > 0) is True

subprocess.run(["/usr/bin/systemctl", "stop", "forebuilding.service"], check=True)
n2 = gsu.scan_stack_deleted_usr(cfg)
assert n2 == n0, f"expected n2 == {n0} after stop, got {n2}"
print("C4.1 CHECK 9 + S1.1 DISCOVERY: PASS")
PY

cleanup
trap - EXIT
EOF
```

2. **Check 11 (`gsmon` refresh independence — cases 11b and 11c, checked via `InvocationID` + `journalctl --sync`):**
   - *Scope note:* Case **11a** (neither `gsmon-hash` nor `gsmon-status` present) and "`running` removed before
     refresh" are covered by `nobility/steward/tests/test_s1.py` and the Proving Ground rehearsal (W1's
     `gsmon-status.service` is permanently installed on live AMDServer and is not removed here; C5 also checks
     `running` is absent after a real run). Pre-checks `LoadState == not-found` for `gsmon-hash.service` before
     setting `cleanup()`, so no real `/etc` unit can exist or be masked:

```bash
sudo bash -s <<'EOF'
set -euo pipefail
[[ "$(systemctl show -p LoadState --value gsmon-hash.service)" == "not-found" ]]
[[ ! -e /run/systemd/system/gsmon-hash.service && ! -L /run/systemd/system/gsmon-hash.service ]]

cleanup() {
  rm -f /run/systemd/system/gsmon-hash.service
  systemctl reset-failed gsmon-hash.service 2>/dev/null || true
  systemctl daemon-reload
}
trap cleanup EXIT

/usr/bin/python3 -IB - <<'PY'
import importlib.machinery, importlib.util, pathlib, subprocess, sys
ldr = importlib.machinery.SourceFileLoader("gsu", "/usr/local/sbin/gs-update")
spec = importlib.util.spec_from_loader("gsu", ldr)
gsu = importlib.util.module_from_spec(spec)
sys.modules["gsu"] = gsu
ldr.exec_module(gsu)
cfg = gsu.Config()

def inv_id() -> str:
    return subprocess.check_output(
        ["/usr/bin/systemctl", "show", "-p", "InvocationID", "--value", "gsmon-status.service"],
        text=True,
    ).strip()

# Case 11b: only gsmon-status.service present
id0 = inv_id()
gsu.refresh_gsmon_units(cfg)
id1 = inv_id()
assert id1 and id1 != id0, f"11b: InvocationID did not advance ({id0!r} -> {id1!r})"

# Case 11c: failing /run/systemd/system/gsmon-hash.service does not block gsmon-status.service
unit_path = pathlib.Path("/run/systemd/system/gsmon-hash.service")
unit_path.write_text(
    "[Unit]\nDescription=S1 check 11c synthetic failing gsmon-hash\n"
    "[Service]\nType=oneshot\nExecStart=/usr/bin/false\n",
    encoding="utf-8",
)
subprocess.run(["/usr/bin/systemctl", "daemon-reload"], check=True)

t_mark = subprocess.check_output(["/usr/bin/date", "+%s"], text=True).strip()
gsu.refresh_gsmon_units(cfg)
id2 = inv_id()
assert id2 and id2 != id1, f"11c: InvocationID did not advance ({id1!r} -> {id2!r})"
subprocess.run(["/usr/bin/journalctl", "--sync"], check=True)
j_out = subprocess.check_output(
    ["/usr/bin/journalctl", "-t", "gs-update", "--since", f"@{t_mark}", "--no-pager", "-o", "cat"],
    text=True,
)
assert "gsmon-hash.service refresh failed" in j_out, f"11c: missing failure log in {j_out!r}"
print("C4.2 CHECK 11b + 11c: PASS")
PY

cleanup
trap - EXIT
[[ "$(systemctl --failed --no-legend | wc -l)" -eq 0 ]]
EOF
```

#### C5. Check 10 — Live `sudo /usr/local/sbin/gs-update` (direct non-PTY pipe, redacted stderr) + W1/W2 end-to-end check

1. Record `sudo nft list table inet egress` drop counters right before C5.
2. Run directly from **aiserver** over plain non-PTY SSH (`ssh -n -T`, **never** `-tt`, and **not** wrapped in a
   remote `OUT=$(…)` subshell on AMDServer so `gs-update`'s stdout fd 1 on AMDServer stays `sshd`'s direct pipe and
   its download-phase `POLLHUP` disconnect guard stays active; `-n` prevents consuming local stdin, and SSH stderr
   goes to a `0600` scratch file redacted against non-empty IP files before display). **Timeout requirement (R4
   finding 2):** run this step with **no tool wall-clock cap, or a timeout of at least 100 minutes (`6000 s`)**
   (`gs-update` itself bounds download to `3000 s` and offline install to `1800 s` + `300 s` grace, so a shorter runner
   timeout on aiserver could cut the download or orphan the result while offline install continues):

```bash
set -euo pipefail
AI_IP=$(cat "$AISERVER_IP_FILE")
AMD_IP=$(cat "$AMDSERVER_IP_FILE")
[[ -n "$AI_IP" && -n "$AMD_IP" ]]
TMP_ERR=$(mktemp)
chmod 0600 "$TMP_ERR"
trap 'rm -f "$TMP_ERR"' EXIT
RC=0; OUT=$(ssh -n -T amdserver 'sudo /usr/local/sbin/gs-update' 2>"$TMP_ERR") || RC=$?
if [[ -s "$TMP_ERR" ]]; then
  sed -e "s/${AI_IP//./\\.}/<aiserver-lan>/g" -e "s/${AMD_IP//./\\.}/<amdserver-lan>/g" "$TMP_ERR" >&2
fi
rm -f "$TMP_ERR"
trap - EXIT
printf 'OUT=%s RC=%d\n' "$OUT" "$RC"
```

   *(If the SSH connection itself drops mid-run during C5, reconnect and read `/var/lib/gs-update/last-run.json`,
   `/var/lib/gs-update/{unreviewed,installing}`, and `sudo journalctl -t gs-update -n 100 --no-pager` first — never
   blindly re-run `gs-update`.)*
   Handle all possible outcomes explicitly:
   - **`OUT=OK_INSTALLED RC=0`** (new Fedora packages were available since 2026-12-29):
     - Confirm marks, refresh, `versionlock.toml`, and exact locked package NEVRAs inside `sudo bash -s`:

```bash
sudo bash -s <<'EOF'
set -euo pipefail
[[ -f /var/lib/gs-update/unreviewed && -f /var/lib/gs-update/last-run.json ]]
[[ ! -e /var/lib/gs-update/installing && ! -e /run/gs-update.running ]]
grep '"result":"ok_installed"' /var/lib/gs-update/last-run.json >/dev/null
sha256sum -c --quiet /root/run/s1_1/versionlock.toml.sha256
dnf -C versionlock list | LC_ALL=C sort | diff -u /root/run/s1_1/versionlock.before -
/usr/bin/python3 -IB - <<'PY' | diff -u /root/run/s1_1/locked_rpms.before -
import pathlib, subprocess, tomllib
data = tomllib.loads(pathlib.Path("/etc/dnf/versionlock.toml").read_text(encoding="utf-8"))
names = sorted({pkg["name"] for pkg in data.get("packages", []) if "name" in pkg})
lines = []
for n in names:
    r = subprocess.run(["/usr/bin/rpm", "-q", "--qf", "%{NEVRA}\n", n], capture_output=True, text=True)
    if r.returncode == 0:
        for ln in sorted(x for x in r.stdout.splitlines() if x.strip()):
            lines.append(f"INSTALLED:{n}:{ln}")
    else:
        lines.append(f"ABSENT:{n}")
print("\n".join(lines))
PY
RC_CP=0; rpm -q cockpit-packagekit >/dev/null 2>&1 || RC_CP=$?
[[ "$RC_CP" -ne 0 ]]
echo "C5 OK_INSTALLED LOCK & MARK CHECKS: PASS"
EOF
```

     - Confirm `/var/lib/gsmon/status.json` shows `update.unreviewed == true`, `update.last_result == "ok_installed"`,
       and `/var/lib/gsmon/detail/update_packages.txt` is populated.
     - **Leave `/var/lib/gs-update/unreviewed` in place** until the owner reviews the package list in `unreviewed`!
       Only if the owner explicitly says in the window to mark this update reviewed after reading the package list,
       run `PLAN.md`'s flock-guarded clearing command and record the reviewed update in `amdserver/AGENT.md`.
   - **`OUT=OK_NONE RC=0`** (0 new packages available):
     - `/var/lib/gs-update/last-run.json` (`"result":"ok_none"`, `"packages_count":0`) exists; `unreviewed`,
       `installing`, and `/run/gs-update.running` are absent;
     - Run `sudo systemctl start gsmon-status.service` once so `status.json` picks up `last_result == "ok_none"`.
   - **`OUT=FAILED_INSTALL RC=80`** (offline `dnf upgrade` failed, timed out, or post-install `rpm -qa` failed):
     - **Preserve both `/var/lib/gs-update/unreviewed` and any `/var/lib/gs-update/installing` mark.** Do **not**
       clear marks, do **not** re-run `gs-update`, and do **not** reboot. Inspect `sudo dnf -C history info last`
       and `sudo journalctl -t gs-update -n 100 --no-pager`, verify E2's fresh login, and decide next steps with the
       owner (`PLAN.md` interim mark-clearing warning).
   - **Any other outcome (`FAILED_DOWNLOAD` `78`, `FAILED_CG_NOT_EMPTY` `79`, or exit `1`):**
     - Stop, inspect `sudo journalctl -t gs-update -n 100 --no-pager` and `sudo nft list set inet egress update_cg`,
       and apply section D.
3. **Verify egress counters, W1 32 `[PASS]`, stack health, and 0 AVCs:**
   - Compare `sudo nft list table inet egress` counters against C5 step 1: confirm **0** service-account drops, and
     check host-wide drops (offline `dnf -C needs-restarting` adds 0 drops; if unrelated traffic incremented the
     host-wide drop counter during the download window, inspect journal `egress-drop ` timestamps rather than
     assuming `needs-restarting` caused it).
   - Run W1's check (in W1.4.1, `w1_build.sh` lines 338–341 reads `/root/w1-backup/aiserver_ip` automatically when
     `AISERVER_IP` is unset, and with W2's key installed in `authorized_keys/gsmon` prints **32** `[PASS]` lines per
     `amdserver/AGENT.md`, 2027-01-01): capture via `RC_W1=0; OUT=$(sudo bash /root/w1_build.sh check 2>&1) || RC_W1=$?`
     (redacted before display), confirm `RC_W1 == 0`, `printf '%s\n' "$OUT" | grep -c '^\[PASS\]'` equals **32**,
     and `\[FAIL\]`/`\[SKIP\]` counts are **0**.
   - Check SELinux denials since A1:
     `sudo bash -c 'source /root/run/s1_1/baseline.env; RC=0; LC_ALL=C ausearch --input-logs -m avc,user_avc -ts today "$T_START" || RC=$?; echo "ausearch_rc=$RC"'`:
     expect `<no matches>` (`ausearch_rc=1`, **0 AVCs**).
   - Stack health: all 6 stack units + `egress-rules` + `tailscaled` `active`; `spm-postgres` `populated 1` and
     `pg_isready` `accepting connections`; `systemctl --failed` `0` units.

### D. Which failures roll back (decided before the window)

- **Any unresolved failure in B or C1–C4 aborts before C5:** first ensure that step's `EXIT` trap removed any
  synthetic marks, `/run` drop-ins/units, or test binaries, confirm all stack units + `egress-rules` + `spm-postgres`
  are `active`, then apply the rules below.
- **Revert S1.1 → S1 immediately** (`sudo bash /root/run/w1s1/s1_gs_update_deploy.sh apply && sudo bash
  /root/run/w1s1/s1_gs_update_deploy.sh check`, keeping S1's `72187d3e…` guards) if:
  - B2 (`s1_gs_update_deploy.sh check`) fails or `/usr/local/sbin/gs-update` is not `bin_t`;
  - any SELinux AVC denial comes from `gs-update` or `gs-update-dl.service`;
  - an S1.1 change regresses (`select_llm_chat_unit()` fails active or `.wants/` fallback discovery, or Check 9's
    `forebuilding.service` scan fails).
- **Do NOT roll back to unguarded pre-S1 (`b2f1c494…`) and do NOT re-run failed network checks against S1 in the
  window:** if checks 3, 7, 8, or 10 reveal a defect in shared S1/S1.1 logic (`update_cg` not emptying, SSH
  disconnect failing to kill `gs-update-dl.service`, or `FAILED_INSTALL`), keep the guarded `gs-update` (`f0eabecb…`
  or `72187d3e…`), preserve any real marks, **block Steward S2**, and send the finding to the Steward chat for a
  reviewed fix and fresh Proving Ground rehearsal. Full pre-S1 rollback (`section 5`) is strictly break-glass if both
  S1.1 and S1 are broken in a way that blocks recovery.
- **Keep S1.1, record as a follow-up** (advisory telemetry, not safety): `dnf -C needs-restarting` reporting
  `needs_reboot: true` (already true since 2026-12-31).

### E. After

1. Remove the user staging folder and temporary baseline files on AMDServer:
   `rm -rf /home/amdserveradmin/staging-s1_1` and
   `sudo rm -f /root/run/s1_1/baseline.env /root/run/s1_1/versionlock.toml.sha256 /root/run/s1_1/versionlock.before /root/run/s1_1/locked_rpms.before`.
   Keep `/root/run/s1_1/{s1_gs_update_deploy.sh,h1/gs-update}` and `/root/run/w1s1/`.
2. **Fresh login and `sudo` check before closing the window (R1 finding 10, R2 note 8):** prove from a brand-new,
   non-multiplexed SSH connection (1 owner Titan touch) that `sshd` and `sudo` work before closing the lifeline
   master socket:
   `ssh -n -S none -o ControlMaster=no amdserver 'sudo -n true && echo FRESH_LOGIN_SUDO_OK'`.
   **If this fresh login or `sudo` check fails:** **do NOT run `ssh -O exit amdserver`!** Keep the open multiplexed
   master session alive to inspect `sudo sshd -t`, `sudo journalctl -u sshd -n 50 --no-pager`, `ausearch`, and
   `/etc/sudoers*` with the owner and fix the login issue first.
3. Record the window in `amdserver/AGENT.md` (live `~/AGENT.md` on AMDServer and repo mirror `amdserver/AGENT.md`,
   verified identical by `sha256sum`), update `amdserver/e8/s1_expression_record.md`, record runtime `dnf5` / timing
   findings in `nobility/steward/SPEC.md` section 9 (or `nobility/steward/ANSWERS.md` for the Steward chat), and
   update `royalty/STATE_OF_THE_REALM.md` — all LAN addresses redacted.
4. Close the Titan window immediately once E2 has passed: `ssh -O exit amdserver` (confirm `~/.ssh/cm/` has no socket
   left).
5. Once S1.1 is live on AMDServer, brief the Proving Ground to apply S1.1 on `castle` and `save-castle` so `castle`
   matches AMDServer again, and unblock Steward S2 (on the owner's go, including accepting Check 11a's rehearsal
   coverage per C4.2).

## 5. Rollback commands

- **S1.1 → S1 (`72187d3e…`, preserves S1's marks and guards):**

```bash
sudo bash /root/run/w1s1/s1_gs_update_deploy.sh apply
sudo bash /root/run/w1s1/s1_gs_update_deploy.sh check
```

- **Break-glass full rollback to pre-S1 (`b2f1c494…`, refuses if `/etc/sudoers.d/gsstew` exists; preserves any marks
  in `/var/lib/gs-update/`):**

```bash
sudo bash /root/run/w1s1/s1_gs_update_deploy.sh rollback
sudo sha256sum /usr/local/sbin/gs-update
```

## 6. Review

Root, network, and AMDServer: one independent cross-family review (plan D, `AGENTS.md`). Because Generation 2 of the
royal chat runs on Gemini, the reviewer is Claude (`claude-goldfish` applying `docs/reviewers/security-architect.md`):
Round 1 on 0.1 (`docs/audits/s1_1_window_0.1_r1_claude.md`, section 8), Round 2 on 0.2
(`docs/audits/s1_1_window_0.2_r2_claude.md`, section 9), Round 3 on 0.3
(`docs/audits/s1_1_window_0.3_r3_claude.md`, section 10), Round 4 on 0.4
(`docs/audits/s1_1_window_0.4_r4_claude.md`, `LGTM with changes`, section 11), Round 5 on 0.5
(`docs/audits/s1_1_window_0.5_r5_claude.md`, **clean `LGTM`**, 2 optional prose notes applied). Then the Proving Ground
rehearsal (P0), the owner's hash check and go, and a quiet window time.

## 7. Timing

About 35 minutes: staging & A 5, B 5, C1–C4 15, C5 5, E 5. Brief (~30–45 s) chat interruption during C1
(`egress-rules` stop/start reloads the chat model).

## 8. Claude Opus Round 1 (on 0.1): where each finding is handled

| # | Severity | Finding | Verified & handled in 0.2 |
|---|---|---|---|
| 1 | Blocking | `exec_module(gsu)` without `sys.modules["gsu"] = gsu` | Tested on Fedora 45 Python 3.14; added `sys.modules["gsu"] = gsu` in C4.1 and C4.2 |
| 2 | Blocking | `set -euo pipefail` aborts on expected nonzero exits; lost `T_START`; nested single quotes; cleanup on abort | Section 3 (`<<'EOF'` heredocs, `RC=0; OUT=$(…) \|\| RC=$?`, `EXIT` traps); A1 persists `baseline.env`; B3, C2.8a, C3, C4, C5 updated |
| 3 | Blocking | C2 8b/8c `ssh … \| sed &` tracks `sed` PID; background `ssh -tt` job control stop; accidental install risk | Real `ssh` PID without pipeline, detached PTY via `pty.openpty()`, 15 s SIGKILL backstop, accidental-install stop rule |
| 4 | Should-fix | C1 failed rules reload neither prevented nor gated | A4 runs `nft -c -f /etc/nftables/egress.nft`; C1.1 & C1.2 retry `egress-rules` once and require `is-active` + `nft list table inet egress` before starting `tailscaled` or the stack |
| 5 | Should-fix | C1 recovery order (`user@986` / Postgres before stack), explicit `spm-postgres` start, set comparison, downtime wording | P3 & C1 (~10–15 s rules cycle, ~30–45 s model reload); A4 & C1.3 check `tailscaled_cg` and `update_cg` (`user@986` uses `Requires=`); C1.1 & C1.2 start `egress-rules` → `tailscaled` + `user@986` + `spm-postgres` → stack |
| 6 | Should-fix | C4.1 `systemd-run` exec race, `sleep 120` lifetime, `wait1 == wait0 + 1`, S1.1 `.wants/` fallback | C4.1 uses `--service-type=exec`, `sleep 600`, asserts `n1 == n0 + 1` and `wait1 == wait0 + 1`, and tests `select_llm_chat_unit` with both live `Config()` and empty `list-units` `Config(run_cmd=…)` |
| 7 | Should-fix | C4.2 Check 11b skipped if C5 returns `OK_NONE`; 11a scope unstated | C4.2 runs 11b before placing `/run/systemd/system/gsmon-hash.service` for 11c, and states 11a + `running`-before-refresh rely on `test_s1.py` + Proving Ground rehearsal (noted for S2 in E5) |
| 8 | Should-fix | C5.3 `w1_build.sh check` `AISERVER_IP`, `32` count, `/tmp/w1_chk.out` | Verified `w1_build.sh` lines 338–341 reads `/root/w1-backup/aiserver_ip` and live AMDServer prints 32 `[PASS]` (`amdserver/AGENT.md`); C5.3 counts in memory without `/tmp` |
| 9 | Should-fix | C5 failure branches (`FAILED_INSTALL` 80, etc.) and section D abort gates | C5.2 handles `FAILED_INSTALL` (`80`, preserve marks, no clear/rerun/reboot) and `78`/`79`/`1`; C intro & section D stop before C5 on any C1–C4 failure |
| 10 | Should-fix | Prove fresh login + `sudo` before `ssh -O exit`; run C5 without `-tt` | C5.2 forbids `-tt`; E2 runs `ssh -n -S none -o ControlMaster=no amdserver 'sudo -n true …'` before E4's `ssh -O exit` |
| 11–16 | Notes | Exact versionlock + locked-RPM diff; 8c journal string; Check 11 `InvocationID`; drop-counter scope; `staging-s1_1` creation & 5-file hash; `--collect` on dead-man switch | Applied across Section 3, A1, C1.1, C2, C4.2, C5 |

## 9. Claude Opus Round 2 (on 0.2): where each finding is handled

| # | Severity | Finding | Verified & handled in 0.3 |
|---|---|---|---|
| 1 | Blocking | `! nft list set … \| grep …` is exempt from `set -e` in bash and masks `nft` errors | Verified in bash; replaced in C2.8a, C2.2, and C3 with `SET=$(nft list set inet egress update_cg); [[ "$SET" != *"elements = {"* ]]`; negative assertion added to P0 |
| 2 | Blocking | C2.8b/8c lacked executable code and left "active never seen" undefined | Added complete, flush-left executable Python driver in C2.2 covering both `no_tty` (8b) and `pty` (8c), treating "active never seen" as `INCONCLUSIVE_NEVER_SAW_ACTIVE` after running `close_client()` and `guard_and_kill_backstop()` |
| 3 | Should-fix | B3, C1.2, and C2.8a guard tests could trigger/erase real install evidence | B3 calls `gs-update download` and deletes only our exact synthetic `SYNTH_BODY` / symlink; C1.2 calls `gs-update` only after confirming `egress-rules` is inactive and the table is absent; C2.8a & C2.2 delete `last-run.json` only if `result == "failed_download"` and neither mark exists |
| 4 | Should-fix | Inner `sudo -u spm` in C1.2 could read heredoc stdin | Added `</dev/null` to `sudo -u spm` in C1.1 and C1.2 |
| 5 | Should-fix | C5 `diff` ran unprivileged against `0700` `/root/run/s1_1/*.before` | Wrapped C5's `OK_INSTALLED` verification in `sudo bash -s <<'EOF'` |
| 6 | Should-fix | C4.1 and C4.2 didn't pre-check `LoadState == not-found` before arming `cleanup()` | C4.1 asserts `LoadState == not-found` for `forebuilding.service` and C4.2 asserts `LoadState == not-found` for `gsmon-hash.service` before setting `trap cleanup EXIT` |
| 7 | Note | Remote `OUT=$(…)` in C5 disabled `gs-update`'s SSH disconnect guard | C5.2 runs `OUT=$(ssh -n -T amdserver 'sudo /usr/local/sbin/gs-update' …)` on aiserver so fd 1 on AMDServer stays `sshd`'s direct pipe, and documents reconnect inspection on drop |
| 8 | Note | Missing operator instructions on C1.2 `FATAL` and E2 fresh-login failure | Added explicit stop/keep-session rules in C1.2 (`FATAL`) and E2 (never run `ssh -O exit` if fresh login fails) |
| 9 | Note | `journalctl --sync` before reading journal | Added `journalctl --sync` in C2.2, C3, and C4.2 |
| 10 | Note | Wildcard patterns could match unlocked RPMs | Verified `man 8 dnf5-versionlock` (`/etc/dnf/versionlock.toml`); A1 parses exact locked `packages[].name` entries via stdlib `tomllib` and hashes `versionlock.toml` |
| 11 | Note | Indented Markdown code blocks broke heredoc terminators and Python indentation | Moved every fenced code block in the runbook to column 0 |

## 10. Claude Opus Round 3 (on 0.3): where each finding is handled

| # | Severity | Finding | Verified & handled in 0.4 |
|---|---|---|---|
| 1 | Blocking | C2.2 `proc.stdout.read(4096)` could block indefinitely on OpenSSH mux master pipe if remote command didn't exit, preventing the 15 s SIGKILL backstop | Removed `captured` and `proc.stdout.read(...)`; `no_tty` uses `stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL`; P0 adds a mux + disconnect-ignoring stub test for the backstop |
| 2 | Should-fix | C2.2 backstop didn't wait for `/run/gs-update.lock` before checking marks, and wasn't called on probe/`ssh_root` exception exits | `guard_and_kill_backstop()` waits up to 30 s on `/run/gs-update.lock` (`flock -w 30 9`, reporting `STOP_STILL_RUNNING` on timeout), and `finally:` runs `guard_and_kill_backstop()` whenever `not passed` |
| 3 | Should-fix | C2.2 `for MODE` loop continued to `pty` on `no_tty` failure and pre-check deleted `last-run.json` unconditionally | Added `set -euo pipefail` to C2.2's outer loop and restricted the pre-check to delete `last-run.json` only if it matches `"result":"failed_download"` |
| 4 | Should-fix | C2.2 accepted `download failed rc=` in `no_tty` and didn't verify `gs-update-dl.service` was killed by `SIGKILL` | Probed Fedora 45 systemd 262 journal (`Sent signal SIGKILL` / `code=killed, status=9/KILL`); `no_tty` requires `stdout disconnect or signal during download; aborting`, and both modes require `Sent signal SIGKILL\|code=killed, status=9` in `journalctl -u gs-update-dl.service` |
| 5 | Should-fix | C2.2 hardcoded `"ssh"`, preventing Proving Ground transport override | Verified `proving-ground` `ssh_base`; C2.2 reads `SSH_BASE_CMD` (`shlex.split`, default `"ssh"`) + `SSH_TARGET` |
| 6 | Should-fix | C5 `ssh -T` lacked `-n` and left SSH stderr unredacted | C5.2 uses `ssh -n -T` and captures stderr to a `0600` `mktemp` file redacted against non-empty IP files before display |
| 7 | Note | Fast (<5 s) download hitting `stdout disconnect before offline install; aborting` reported as failure | C2.2 checks for `stdout disconnect before offline install; aborting` and exits `3` (`INCONCLUSIVE_FINISHED_BEFORE_KILL`) with instructions to run `dnf clean all` and repeat that mode |
| 8 | Note | Empty scratch IP files made `redact()` a no-op | C2.2 and C5.2 assert both IP strings are non-empty before running |
| 9 | Note | `t_drop` used aiserver's clock to filter AMDServer's journal | C2.2 step 1 prints `date +%s` on AMDServer and sets `t_drop` from AMDServer's own clock |
| 10 | Note | `dnf clean metadata` clears all repos' metadata | Noted in C2 intro |
| 11 | Note | P0 named only C2–C4 blocks; A1 `rpm -q` needed every locked name installed | P0 lists `A1`, `B3`, `C1`, `C2`, `C3`, `C4`, and `C5` verification; A1 & C5 record `INSTALLED:<name>:<nevra>` vs `ABSENT:<name>` per locked name in Python (with `EXPECTED_LOCK_NAMES` passed via `sudo env` in 0.5) |

## 11. Claude Opus Round 4 (on 0.4): where each finding is handled

| # | Severity | Finding | Handled in 0.5 |
|---|---|---|---|
| 1 | Should-fix | `guard_and_kill_backstop()` ignored nonzero SSH/sudo exit codes; repeat rule checked only `STOP_*` words | `guard_and_kill_backstop()` returns `GUARD_UNCONFIRMED` unless `returncode == 0` and the last line is one of the 4 known words; repeat rule requires every `guard=` line to be `NO_INSTALL_DETECTED` |
| 2 | Should-fix | Tool timeout (`SIGTERM`/`SIGHUP`) on aiserver skipped Python `finally:` in C2.2 or cut C5 mid-run | C2.2 installs `SIGTERM`/`SIGHUP` → `sys.exit(128 + signum)` handler (with re-entrancy guard) and requires a `>= 10 min` (`600 s`) runner timeout; C5 requires no runner cap or `>= 100 min` (`6000 s`) |
| 3 | Note | `sudo` drops `EXPECTED_LOCK_NAMES` override in A1 | A1 uses `sudo env EXPECTED_LOCK_NAMES="${EXPECTED_LOCK_NAMES:-40}" bash -s <<'EOF'` |
| 4 | Note | 15 s settle deadline in C2.2 was tight against 5 s poll + 10 s stop + `update_cg` wait | Increased `settle_deadline` to `25.0` s |
| 5 | Note | Repeating `no_tty` alone could leave `pty` unrun | C2.2 requires running `pty` afterwards so both `CHECK_8_NO_TTY_PASS` and `CHECK_8_PTY_PASS` appear |
| 6 | Note | Early refusal (`REFUSED_LOCKED`) in `no_tty` shows as `INCONCLUSIVE_NEVER_SAW_ACTIVE` | Repeat rule checks `journalctl -t gs-update -n 20` on AMDServer before repeating |
