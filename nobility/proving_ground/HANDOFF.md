# Proving Ground: hand-off to the Proving Ground cell

Started 2026-12-30 by the royal chat (owner named it). The Proving Ground is a disposable Fedora 45 VM on
aiserver where AMDServer deploys are rehearsed as root, with SELinux enforcing, before they touch the real
box. It will also rehearse the rebuild (plan E 9a). It manages nothing on AMDServer.

## How this doc works

The royal chat writes the job, rules and decided points here, and answers in [ANSWERS.md](ANSWERS.md) on
`main`. This cell writes its status and numbered questions below, newest first, dated. The owner carries
messages.

## What exists (version 0.3, in this folder)

| File | Runs as | Job |
|---|---|---|
| `pg_host_setup.sh` | root (owner's root route) | `apply`/`check`/`rollback`: installs `qemu-kvm-core` + `qemu-img`, the `gs-proving` account, `/var/lib/proving-ground` (2770), the unit, the run script, the polkit rule; adds `osmon` to the group |
| `proving-ground.service` | `gs-proving` | Runs qemu + passt. **The fence:** `IPAddressAllow=localhost`, `IPAddressDeny=` tailnet, LAN, private, link-local, multicast and all IPv6; public IPv4 allowed (package installs). Sockets in `/run/proving-ground` (0700). Not enabled at boot |
| `proving-ground-run` | `gs-proving` | The unit's ExecStart/ExecStop: passt (`-4 --no-map-gw`, SSH only on `127.0.0.1:2222`, public DNS) then qemu in the foreground |
| `50-proving-ground.rules` | polkit | `osmon` may start/stop/restart `proving-ground.service`, nothing else |
| `proving-ground` | `osmon` | Operator tool: `fetch` (Fedora image verified against the signed CHECKSUM payload), `create` (first boot, **fence check**, clean snapshot), `start`/`stop`/`reset`/`ssh`/`status`/`destroy` |

Review so far (Claude wrote 0.1–0.3, so Gemini reviewed): `docs/audits/rehearsal_vm_0.1_review_gemini.md`
and `rehearsal_vm_0.2_review_gemini.md` (old names; the royal chat's notes are in each header). Round 2's
finding 1 was wrong (systemd allows by default after the deny list; checked in the installed man page);
findings 2–5 are applied in 0.3.

**Why a system unit:** the guest's traffic leaves through passt as aiserver, so without a fence it would
carry aiserver's tailnet identity (AMDServer's port 8000). systemd ignores `IPAddressDeny=` in user units
(tested 2026-12-30), so the VM runs as its own account in a system unit.

## The job

1. **Final review of 0.3** under the build-chat flow. It runs as root, so the final round is
   `claude-goldfish` with `docs/reviewers/security-architect.md`. Fix, loop (at most 5 rounds), return with
   the reviewed commit and SHA-256s. Then the owner runs `pg_host_setup.sh apply` through the root route,
   and `proving-ground fetch` + `create` (the fence check must pass).
2. **Rehearsal runbooks**, one per AMDServer step, in this folder: how to make the guest look enough like
   AMDServer for that step (accounts such as `amdserveradmin`, the sshd layout, the egress table, the
   stand-in units), run the step's `apply`/`check`/`rollback` exactly as in the window, and record the
   result (numbers and fixed words only). Order: **W1 + S1** first (the next window), then W2 against the
   guest as a stand-in AMDServer, then G1, then B0/B1.
3. Each rehearsal ends with `proving-ground reset`.

## Decided: don't reopen

- The VM runs as `gs-proving` in a system unit with the address fence; nothing in it reaches the tailnet
  or the LAN. The fence check in `create` must pass before any rehearsal.
- No libvirt, no bridge, no port beyond `127.0.0.1:2222`. No GPU in the guest: model-backed checks stay
  deploy-window checks on AMDServer.
- Root inside the guest is fine (disposable). Root on aiserver is the owner's root route only.
- Nothing from AMDServer's live data goes into the guest (E-D4 when testers exist); rehearsals use the
  repo's scripts and stand-in data.

## Rules

- Branch `proving_ground`, jj workspace `~/Desktop/Experiments/gstories-worktrees/proving_ground`. Use
  `jj`; commit explicit paths, then `jj bookmark set proving_ground -r @-`. Merge `main` with
  `jj new proving_ground main`, `jj commit -m "Merge main into proving_ground"`, then move the bookmark.
- Never `ssh amdserver` or anything under `~/.ssh/cm/`; never `.env` or secrets; no push; no ports,
  tunnels or Cloudflare changes. The guest (`proving-ground ssh`) is fine once the owner has installed it.
- Hermes for text rounds; Claude goldfish for the final round of root or network work. Let `--out` write
  every report; if a run exits non-zero, say so and re-run.

## Builder's status

### 2026-12-31 — W8a acceptance cycle passed (all 4 refreshes + final reset)

Ran the W8a.1 acceptance cycle (`nobility/watcher/W8A_NOTES.md` §2 step 4) via `sg gs-proving` + `systemctl start gs-aiserver-status.service`. Every expectation passed:

| Step / Refresh | `generated_at` (UTC) | `window.since_at` | `proving_ground.fence` | `proving_ground.last_stop` | `collector_health` (`parse`/`collector` errs) | `lines_capped` | `avc_since_last.proving_ground` (`since_boot`) | `ip_filter_unsupported_since_boot` (`since_last`) | `selinux.enforcing` | `warn_or_worse.proving-ground` |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 (`reset` → `start`) | `2026-12-31T07:54:11Z` | `2026-12-31T07:51:58Z` | `verified` | `forced` | `ok` (`0`/`0`) | `false` | `0` (`0`) | `0` (`0`) | `true` | `0` |
| 2 (`stop`) | `2026-12-31T07:54:22Z` | `2026-12-31T07:54:11Z` | `stopped` | `graceful` | `ok` (`0`/`0`) | `false` | `0` (`0`) | `0` (`0`) | `true` | `0` |
| 3a (`start` → `restart` → `stop`) | `2026-12-31T07:56:24Z` | `2026-12-31T07:54:22Z` | `stopped` | `forced` | `ok` (`0`/`0`) | `false` | `0` (`0`) | `0` (`0`) | `true` | `0` |
| 3b (+73 s refresh) | `2026-12-31T07:57:37Z` | `2026-12-31T07:56:24Z` | `stopped` | `forced` | `ok` (`0`/`0`) | `false` | `0` (`0`) | `0` (`0`) | `true` | `0` |

- Other fields constant across all 4 refreshes: `schema_version: 1`, `window.cursor_reset: false`, `avc_since_last.{system_other,user_session,other}: 0`, `avc_since_boot.user_session: 420` (pre-existing desktop session), `system.failed_units_count: 1`, `auth_failures_since_last.{sudo,su,other}: 0`.
- Step 4 (`proving-ground reset`): `reset to clean`; `status` shows `ready: yes`, `state: inactive`, `fence: unverified`.
- **Job 2 rehearsals remain on hold** until Royalty confirms the cycle.

### 2026-12-30 — First boot, fence check, clean snapshot, and check 4 passed (Proving Ground ready)

- **`pg_host_setup.sh check`:** Owner confirmed `check: OK` after root-route `apply` and `osmon` re-login. (`getent group gs-proving` → `gs-proving:x:964:osmon`; `/var/lib/proving-ground` is `drwxrws--- gs-proving:gs-proving`; ran `proving-ground` via `sg gs-proving` because the IDE tool shell predated group refresh.)
- **`proving-ground fetch`:** Verified `Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2` (`50bdc5e70f6a24f540932d15411c1c6ae9fcfa40fb990d876d83c5cc823b2ad0`) against the clearsigned Fedora 45 CHECKSUM.
- **`proving-ground create` (31 s, exit 0):**
  - Unit rules reported:
    - `IPAddressAllow=::1/128 127.0.0.0/8`
    - `IPAddressDeny=192.168.0.0/16 240.0.0.0/4 172.16.0.0/12 224.0.0.0/4 ::/0 192.88.99.0/24 10.0.0.0/8 169.254.0.0/16 198.18.0.0/15 100.64.0.0/10 0.0.0.0/8`
  - Four fence lines + summary:
    - `proving-ground: fence probe 100.100.100.100/53: blocked (host reachable)`
    - `proving-ground: fence probe 192.168.1.1/80: blocked (host unreachable — inconclusive alone)`
    - `proving-ground: fence probe 10.0.0.1/80: blocked (host unreachable — inconclusive alone)`
    - `proving-ground: fence probe 169.254.169.254/80: blocked (host unreachable — inconclusive alone)`
    - `proving-ground: fence: loopback-gw and host-reachable targets (100.100.100.100/53) blocked, internet ok`
  - Guest: SELinux `Enforcing`, `Fedora release 45 (Forty Five)`, `cloud-init` finished (exit 2 recoverable warnings), graceful shutdown succeeded, `clean` snapshot taken (`ready: yes`).
- **Logs (`journalctl -u proving-ground`, `ausearch -m avc -ts recent`):** Not readable as unprivileged `osmon` (`osmon` is not in `adm`/`systemd-journal`/`wheel`; `/var/log/audit/audit.log` Permission denied). No boot, qemu `-sandbox`, or `passt` failures occurred during `create`. (Owner may inspect `journalctl -u proving-ground` and `ausearch -m avc -ts recent` via the root route if desired.)
- **First-boot check 4:** `systemctl restart proving-ground.service` succeeded via polkit; `proving-ground ssh true` refused with exit 1 (`proving-ground: VM is not running with a verified fence; run: proving-ground start`). Stopped cleanly afterwards (`state: inactive`, `ready: yes`, `fence: unverified`).
- **Proving Ground is ready for Job 2 (rehearsal runbooks, W1 + S1 first).**

### 2026-12-30 — Job 1 complete: clean Claude LGTM (Round 4)

- **Reviewed commit:** `78396b34ebe8` (`78396b34ebe81a40f853a1716b4e3df5c3c4121e`, change `lylqqzwz`) on branch `proving_ground`.
- **SHA-256 of all five reviewed files:**
  - `4378e04e549721295176746548839cc2d27123e6dbc486f22604bfb0a629ad6f`  `nobility/proving_ground/pg_host_setup.sh`
  - `00fbd32cdece981e46daf54124c874ec7f93d43bb6748cd0408b4801b1b00207`  `nobility/proving_ground/proving-ground.service`
  - `4f3f898c52ae0f8fe5f6b50d14a82fb52131405fecf36195f2cbd10248f4b52d`  `nobility/proving_ground/proving-ground-run`
  - `381675f15748c8c8837949fe241cbfa8ff4c04e15ede381f174ad1b12b1b63f6`  `nobility/proving_ground/50-proving-ground.rules`
  - `dcf661411b3203784c9d1503dcd5714db0a43eb47dc1e13bc52680219b4f4b5d`  `nobility/proving_ground/proving-ground`
- **Tests run (non-root; `apply`, `fetch`, `create` not run):**
  - `bash -n nobility/proving_ground/pg_host_setup.sh nobility/proving_ground/proving-ground-run nobility/proving_ground/proving-ground` → `OK` (exit 0).
  - `systemd-analyze verify nobility/proving_ground/proving-ground.service` → zero directive/syntax warnings (only expected `Command /usr/local/libexec/proving-ground/run is not executable: No such file or directory` before `apply`).
- **Review reports (`docs/reviewers/security-architect.md` criteria):**
  - Round 1 (`hermes-goldfish`): `docs/audits/proving_ground_r1_hermes.md` (Changes required; B1/B2 verified false positives on Fedora 45; real non-blocking fixes applied).
  - Round 2 (`claude-goldfish`): `docs/audits/proving_ground_r2_claude.md` (Changes required: B1 + N1–N12; all fixed).
  - Round 3 (`claude-goldfish`): `docs/audits/proving_ground_r3_claude.md` (Changes required: remaining B1 gap + R3-1..R3-4 in `proving-ground`; all fixed).
  - Round 4 (`claude-goldfish`): `docs/audits/proving_ground_r4_claude.md` (**Clean LGTM**, 0 blocking findings; 4 non-blocking notes R4-1..R4-4 and first-boot checks recorded).
- **Ready for Royalty inspection and owner root-route `apply` → `fetch` → `create`.**

*(Antigravity: newest first, dated.)*

## Questions for the royal chat

### 2026-12-30 — Answer: 16:13 `passt` run from desktop session

- **What ran at 16:13:** This cell ran `passt --help 2>&1 | grep -E 'search|-S'` (after Round 2 Claude review flagged N4) to verify the `-S none` / `--no-dhcp-search` CLI syntax on the installed `passt` binary.
- **Why SELinux logged denials on Antigravity's log files:** Executing `/usr/bin/passt` from the Antigravity tool shell triggered a normal SELinux domain transition (`unconfined_t` → `passt_t`), and `passt_t` was denied inherited file-descriptor access to Antigravity's internal command-output log file.
- **No unfenced networking occurred:** `passt --help` only printed help text and exited immediately (no socket, no daemon, no guest, no traffic). Going forward, this cell will check `man 1 passt` only and will not invoke `/usr/bin/passt` directly outside `proving-ground.service`.
- **16:47 forced stop confirmation:** Confirmed that the 16:47 `graceful powerdown timed out after 80s` was check 4 (`proving-ground stop` ran ~1 s after `systemctl restart proving-ground.service`, while the guest was still in early boot before ACPI power-button handling was ready; `create`'s stop after full boot completed cleanly in seconds).
- **Hold acknowledged:** No rehearsals and no `proving-ground start` until Royalty confirms W8a is in.

*(Numbered; answers come in ANSWERS.md.)*
