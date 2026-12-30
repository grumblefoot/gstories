# Steward cell spec

Version 0.2 (draft), 2026-12-29. Format and wording rules: [`docs/specs/README.md`](../../docs/specs/README.md)
(adapted to machine-specific cell DNA per [`cells/README.md`](../README.md)).

## 1. Purpose and boundary

The steward (`gs-steward` on aiserver, `gsstew` on AMDServer) is a small, deterministic basic cell
(seed 2a) that runs AMDServer's routine maintenance and containment jobs under the owner's standing
approvals. **At runtime it runs no model and exercises no judgment beyond fixed rules.**

What the steward does:
- **Weekly OS update (`gs-update`)**: runs on the steward's own weekly timer on aiserver, never on
  the watcher's word, and only when no alert or trigger is open and no earlier run is unreviewed.
- **Close the front door (`gs-stop-front`)**: stops `stfront.service` immediately and confirms its
  stopped state over SSH when the watcher's state file reports a host-level cell-death trigger.
- **Stop or restart a listed unit (`gs-svc`)**: stops or restarts one service from a fixed
  allowlist when requested by the watcher's state file, enforcing its own per-unit restart count
  and cooldown (one restart, then stop and wait for the owner).

What is **not** the steward's job:
- Watching AMDServer, checking hashes, or sending alerts/heartbeats (the watcher's job). The
  steward holds **no ntfy token**; its results appear in the watcher's next status pull.
- Clearing `/var/lib/gs-update/unreviewed`, clearing `/var/lib/gs-steward/unreviewed`, or refreshing
  H2's hash baselines (owner-only path; interface 3).
- Rebooting AMDServer or restarting services after an OS update (recommended; see Open Decision 4).
- Updating the kernel, ROCm, Tailscale, the model engine, SillyTavern, SPM, or any repository
  outside Fedora's `fedora` and `updates` repos (all require the owner's go).
- Taking arbitrary arguments, unit names, commands, or file paths from any caller or state file.
- Checking port 8000 from outside AMDServer after closing the front door (watcher's job, after B1
  step 2 and the owner's grant).
- Deploying code or changing host configuration (royal chat / owner via `gs-run`).

### Pre-wipe discovery phase and accepted interim gaps

The steward starts on today's AMDServer before the 9a wipe (`cells/README.md`, "When"). Every file
placed on AMDServer or aiserver comes from a reviewed file in this repo and enters E8 H4's rebuild
recipe. Operational findings are recorded in section 9 ("Found on the live box").

Because internal testers use today's AMDServer, closing the front door or stopping a unit affects
live sessions. Build increments S1–S3 are tested in quiet windows the owner picks; S4 (arming the
weekly timer and automated actions) is enabled only after `cells/CONTRACT_state_file.md` is frozen,
watcher W7 is deployed, and the watcher's idle-counter week (W6) completes.

Accepted pre-wipe gaps (from `cells/README.md`) and what closes each before go-live:

| # | Gap during pre-wipe phase | Closed by (go-live dependency) |
|---|---|---|
| G1 | No per-account outbound walls on aiserver (any `osmon` process or goldfish web cell can reach AMDServer ports 22/9090 over LAN; only unreadable keys keep `osmon` out of `gsstew`). | B1 step 2 (aiserver per-account firewall, verified as `osmon`) and Cockpit removal at 9a. |
| G2 | Touchless SSH keys on aiserver (`gsstew` runs without a Titan touch; until `su` from `osmon` ends, a hijacked `su` session reaching root on aiserver could read `gs-steward`'s keys). | Plan E rev 0.5 section 4 switch (`pam_u2f`, `pam_wheel`, `gs-run`, manifest) and watcher W8 (aiserver self-watch). |
| G3 | No `gs-run` or owner manifest yet; code installs and key generation use the owner's root route and an interim root-owned path. Owner verifies hashes against the independent reviewer's output. | B1 steps 4–5 (`gs-run`, manifest, root-owned export). |
| G4 | Front-door closure is confirmed over SSH only (best effort; no external port-8000 connect check). | Watcher's outside port-8000 check after B1 step 2 and owner's tailnet grant. |
| G5 | Pre-wipe SSH path uses AMDServer's LAN address (`from=<aiserver-LAN>`). | Move to tailnet (`from=<aiserver-tailnet>`) at 9b (Plan E rev 0.5 section 5.8). |

## 2. Inherits

1. [`docs/specs/00_context.md`](../../docs/specs/00_context.md) (shared rules, data rules, attackers).
2. Plan E revision 0.5 ([`docs/plans/drafts/11_plan_E_rev_admin_seat.md`](../../docs/plans/drafts/11_plan_E_rev_admin_seat.md)), sections 3, 5.2, 5.3, 5.8, 5.9, and 8 (governs where it differs from earlier drafts).
3. E8 controls rev 0.12 ([`docs/plans/drafts/09_plan_E8_controls_v0.1.md`](../../docs/plans/drafts/09_plan_E8_controls_v0.1.md)), H1 (`gs-update`, egress rules), H2 (bucket P, update drift, front-door closure), and H3.
4. Royal seed 0.8 ([`docs/plans/drafts/nobility_seed.md`](../../docs/plans/drafts/nobility_seed.md)), sections 2a, 2d, 2f step 1(b), and 4.
5. [`cells/README.md`](../README.md) and [`cells/CONTRACT_state_file.md`](../CONTRACT_state_file.md) (once drafted by the watcher chat, reviewed here, and frozen by the owner).

## 3. Assets and attackers

**Protects:**
- AMDServer's package and configuration integrity under the weekly update standing approval.
- The privilege boundary of `gsstew` on AMDServer (root wrappers and `sudoers.d` rules).
- Service availability on AMDServer (preventing restart loops or unauthorized service stops).
- The steward's SSH private keys and local state on aiserver.

| Attacker | Reaches | Threat to steward | Main controls |
|---|---|---|---|
| Tricked agent or compromised `osmon` on aiserver (A6) | Dev account, repos, staging | Read `gs-steward` keys, forge state file, edit steward code, trigger unauthorized updates or stops | ST-R1, ST-R2, ST-R3, ST-R13; later B1 steps 2, 4, 5 |
| Compromised `gs-watch` (watcher cell) | State file written to steward | Request front-door close, unit stop/restart, or hold back updates (accepted blast radius, seed 2f); try to inject arguments/paths, force restart loops, or trigger `gs-update` | ST-R13, ST-R14, ST-R15, ST-R16, ST-R17 |
| Compromised `gs-steward` on aiserver | `gs-steward`'s SSH keys and local state | Try to gain shell, pass arbitrary args, clear `unreviewed` mark, stop protected units (`egress-rules`, `tailscaled`, `sshd`), or pivot via SSH forwarding | ST-R4–ST-R8, ST-R11, ST-R12 |
| Compromised service account on AMDServer (`st`, `spm`, `llm`, `stfront`) | Service data, chats, logs | Inject hostile text via `dnf`/systemd/logs into steward's SSH stdout; tamper with service units | ST-R9, ST-R10, ST-R18 |
| Compromised `root` on AMDServer | Whole castle | Forge `gs-update` output or ignore `stfront` stop | Out of scope for the cell itself (stated limit, E8 H2 / seed 2d); mitigated by off-host views, outside port-8000 check (post-B1), and 9a rebuild |

## 4. Requirements

### A. Accounts, keys, and code ownership

- **ST-R1 (Separate accounts):** The steward MUST run on aiserver under its own dedicated system
  account `gs-steward` (no `sudo`, no `wheel`, no desktop login, login shell `/usr/sbin/nologin`)
  and connect to AMDServer as its own dedicated system account `gsstew` (`--no-create-home
  --home-dir /`, zero writable home folder on AMDServer, password field `*` in `/etc/shadow` so
  pubkey auth works while password auth is impossible, login shell `/usr/local/bin/gsstew-dispatch`).
- **ST-R2 (Root-owned code and untracked host config):** All steward programs and wrappers on both
  aiserver and AMDServer MUST be root-owned (`root:root`, mode `0755` for executables, `0644` for
  data) and MUST NOT live in `gs-steward`'s state folder, `gsstew`'s home, or `osmon`'s tree.
  - *Interim aiserver code path (until B1 steps 4–5 export):* `/usr/local/lib/gs-steward/`
    (`root:root 0755`).
  - *Target aiserver code path (after B1 steps 4–5):* the root-owned export of the manifest-approved
    commit.
  - *Untracked aiserver host config (never in git):* `/etc/gstories/steward.local.conf`
    (`root:gs-steward 0640`, holding AMDServer's target IPv4 address) and
    `/etc/gstories/steward_known_hosts` (`root:gs-steward 0640`, holding AMDServer's verified SSH
    host key under fixed alias `amdserver-castle`). Switching from LAN to tailnet at 9b changes
    only `steward.local.conf`.
- **ST-R3 (Key generation and isolation):** The steward's SSH keys (Ed25519, one distinct keypair
  per job token in ST-R6) MUST be generated inside `gs-steward` (via the owner's root route until
  `gs-run` exists) in `/var/lib/gs-steward/keys/` (`gs-steward:gs-steward 0700`, private keys
  `0600`). Only the public halves leave. `osmon` MUST have zero read, list, or write access to
  `/var/lib/gs-steward/` or any of its subdirectories, sockets, logs, or state files.
- **ST-R4 (No ntfy token and no extra credentials):** `gs-steward` MUST NOT hold an ntfy token, an
  admin key, a `gsmon` key, or any credential other than its own per-job `gsstew` SSH keys.

### B. AMDServer `gsstew` SSH, dispatch, and sudoers boundary (S2)

- **ST-R5 (Isolated `sshd_config.d` drop-in and root-owned `authorized_keys`):**
  - `gsstew`'s keys MUST live in root-owned `/etc/ssh/authorized_keys/gsstew` (`root:gsstew 0640`,
    directory `/etc/ssh/authorized_keys` `0755`, SELinux `etc_t`).
  - `gsstew`'s SSH settings MUST live in a dedicated drop-in `/etc/ssh/sshd_config.d/25-gsstew.conf`
    (`root:root 0600`, SELinux `etc_t`), never by editing `10-e7a-hardening.conf` directly (so W1
    and S2 can deploy and roll back independently).
  - `25-gsstew.conf` MUST start with `AllowUsers gsstew@<aiserver-addr>` (pre-wipe: LAN IPv4;
    post-9b: tailnet IPv4), followed by `Match User gsstew` setting:
    `AuthorizedKeysFile /etc/ssh/authorized_keys/%u`, `DisableForwarding yes`,
    `AllowTcpForwarding no`, `AllowStreamLocalForwarding no`, `GatewayPorts no`, `PermitTunnel no`,
    `AllowAgentForwarding no`, `X11Forwarding no`, `PermitTTY no`, and `PermitUserRC no`, and MUST
    end with `Match all` so the `Match` block cannot bleed into subsequent drop-ins.
  - Every key line in `/etc/ssh/authorized_keys/gsstew` MUST carry
    `restrict,from="<aiserver-addr>",command="<exact-job-token>"`.
- **ST-R6 (Fixed dispatch shell and capability table, zero client arguments):** `gsstew`'s login
  shell MUST be a root-owned fixed dispatcher `/usr/local/bin/gsstew-dispatch` (`root:root 0755`,
  SELinux `bin_t`).
  - It MUST `unset SSH_ORIGINAL_COMMAND` and ignore all client-supplied command strings.
  - It MUST accept only `argc == 2` with `$1 == "-c"` and `$2` matching one exact `[a-z0-9-]` job
    token from the hardcoded `case` table below (no word splitting, no `eval`, no variable expansion
    of client input). Any other invocation MUST exit `64` with zero output.
  - Each `case` arm MUST `exec /usr/bin/sudo -n` on one exact root-owned wrapper with fixed literal
    arguments.

  Fixed capability table (13 keys under recommended Open Decision 1; slugs use `[a-z0-9-]` only,
  avoiding `@` in tokens, filenames, and `sudoers`):

  | Job token (`command=`) | Key filename (`id_ed25519_<token>`) | Exact `sudo -n` command | Target systemd unit |
  |---|---|---|---|
  | `update` | `id_ed25519_update` | `/usr/local/sbin/gs-update` (0 args) | (`gs-update-dl.service`) |
  | `stop-front` | `id_ed25519_stop-front` | `/usr/local/sbin/gs-stop-front` (0 args) | `stfront.service` |
  | `restart-stfront` | `id_ed25519_restart-stfront` | `/usr/local/sbin/gs-svc restart stfront` | `stfront.service` |
  | `stop-sillytavern` | `id_ed25519_stop-sillytavern` | `/usr/local/sbin/gs-svc stop sillytavern` | `sillytavern.service` |
  | `restart-sillytavern` | `id_ed25519_restart-sillytavern` | `/usr/local/sbin/gs-svc restart sillytavern` | `sillytavern.service` |
  | `stop-spm-proxy` | `id_ed25519_stop-spm-proxy` | `/usr/local/sbin/gs-svc stop spm-proxy` | `spm-proxy.service` |
  | `restart-spm-proxy` | `id_ed25519_restart-spm-proxy` | `/usr/local/sbin/gs-svc restart spm-proxy` | `spm-proxy.service` |
  | `stop-spm-engine` | `id_ed25519_stop-spm-engine` | `/usr/local/sbin/gs-svc stop spm-engine` | `spm-engine.service` |
  | `restart-spm-engine` | `id_ed25519_restart-spm-engine` | `/usr/local/sbin/gs-svc restart spm-engine` | `spm-engine.service` |
  | `stop-llm-chat-hauhau` | `id_ed25519_stop-llm-chat-hauhau` | `/usr/local/sbin/gs-svc stop llm-chat-hauhau` | `llm-chat@hauhau.service` |
  | `restart-llm-chat-hauhau` | `id_ed25519_restart-llm-chat-hauhau` | `/usr/local/sbin/gs-svc restart llm-chat-hauhau` | `llm-chat@hauhau.service` |
  | `stop-llm-embed` | `id_ed25519_stop-llm-embed` | `/usr/local/sbin/gs-svc stop llm-embed` | `llm-embed.service` |
  | `restart-llm-embed` | `id_ed25519_restart-llm-embed` | `/usr/local/sbin/gs-svc restart llm-embed` | `llm-embed.service` |

- **ST-R7 (Exact `sudoers.d` rules and wrapper allowlists):**
  - `/etc/sudoers.d/gsstew` (`root:root 0440`, validated with `visudo -cf`) MUST set
    `Defaults:gsstew !requiretty, !fqdn, env_reset, !mail_badpass, !lecture, secure_path="/usr/sbin:/usr/bin"`
    and list ONLY exact `NOPASSWD:` entries matching the capability table above — using trailing
    `""` on zero-argument commands (`/usr/local/sbin/gs-update ""`,
    `/usr/local/sbin/gs-stop-front ""`) so `sudo` enforces zero arguments, and exact literal two-arg
    lines for `/usr/local/sbin/gs-svc <stop|restart> <slug>`. No wildcards, no shell, no direct
    `systemctl`.
  - `/usr/local/sbin/gs-stop-front` MUST verify `$# -eq 0`, stop `stfront.service`, query
    `systemctl is-active -- stfront.service`, map the output through a strict hardcoded `case`
    (`active|inactive|failed|activating|deactivating`, else `unknown`), and print only
    `gs-stop-front state=<word>`.
  - `/usr/local/sbin/gs-svc` MUST verify `$# -eq 2`, validate `$1` in `{stop, restart}` and `$2`
    against the hardcoded slug map (explicitly refusing `stfront` on `stop` so front-door closure
    uses `gs-stop-front` alone, and refusing `egress-rules`, `tailscaled`, `sshd`, `gpu-tune`,
    `gs-heat-guard`, and any unknown name with exit `64` and `gs-svc result=refused_unit`).
  - Before `restart llm-chat-hauhau`, `gs-svc` MUST check `[[ -e /var/lib/gsmon/heat-trip || -L
    /var/lib/gsmon/heat-trip ]]`; if present, it MUST refuse (exit `77`,
    `gs-svc action=restart unit=llm-chat-hauhau result=refused_heat_trip`) without calling
    `systemctl`, in addition to systemd's `AssertPathExists=!`.
  - On `restart`, `gs-svc` MUST run `systemctl reset-failed -- "$UNIT" >/dev/null 2>&1 || true`
    before `systemctl restart -- "$UNIT"`, then emit a single fixed-word line
    `gs-svc action=<stop|restart> unit=<slug> result=ok state=<word>` (or `result=failed` on
    non-zero `systemctl` exit).
  - No wrapper reachable by `gsstew` MAY delete, truncate, or modify `/var/lib/gs-update/unreviewed`
    or H2's baselines.
- **ST-R8 (AMDServer egress block and bucket P):**
  - `table inet egress` rule 2 MUST block `gsstew` from all outbound and loopback traffic
    (`meta skuid "gsstew" counter drop`; jumping to `drop_other` once watcher W6 splits the drop
    counters).
  - `/etc/ssh/authorized_keys/gsstew`, `/etc/ssh/sshd_config.d/25-gsstew.conf`,
    `/etc/sudoers.d/gsstew`, `/usr/local/bin/gsstew-dispatch`, `/usr/local/sbin/gs-update`,
    `/usr/local/sbin/gs-stop-front`, and `/usr/local/sbin/gs-svc` MUST all sit in H2's bucket P
    (project-only; any unexpected change is a host-level trigger even during an update week).

### C. `gs-update` castle-side guards and output (S1)

- **ST-R9 (Unreviewed mark, refusal, and `set -e`-safe post-install handling):**
  - `gs-update` MUST set `export LC_ALL=C PATH=/usr/sbin:/usr/bin` and accept only `""` (default
    `run`) or `"download"` (manual test mode; `gsstew` is restricted to `""` by `sudoers`).
  - `gs-update` MUST acquire `/run/gs-update.lock` (`flock -n 9`; exit `75` if locked) first, then
    check `[[ -e /var/lib/gs-update/unreviewed || -L /var/lib/gs-update/unreviewed ]]`. If present,
    it MUST refuse immediately (exit `76`), leave both `/var/lib/gs-update/unreviewed` and
    `last-result.json` untouched, log to the journal, and emit only
    `gs-update result=refused_unreviewed changed=0 reboot_waiting=false restart_waiting=false`.
  - Before and after `dnf upgrade -y --cacheonly`, `gs-update` MUST snapshot installed RPMs
    (`rpm -qa --qf '%{NEVRA}\n' | LC_ALL=C sort`). The offline `dnf upgrade` exit code MUST be
    captured without `set -e` aborting (`install_rc=0; ... || install_rc=$?`) so the post-install
    snapshot and marks always run.
  - `changed` MUST be computed deterministically (distinct `NAME.ARCH` packages added, upgraded, or
    removed between before/after snapshots; exact rule frozen in Interface 2):
    1. `changed == 0` and `install_rc == 0`: `result=no_updates`; do NOT create `unreviewed`.
    2. `changed == 0` and `install_rc != 0`: `result=install_failed`; do NOT create castle
       `unreviewed` (nothing was installed, so H2 keeps bucket-U triggers strict).
    3. `changed > 0` and `install_rc == 0`: atomically write `/var/lib/gs-update/unreviewed`
       (`root:root 0644`, temp file in `/var/lib/gs-update/`, sync, rename) BEFORE running
       `needs-restarting`; `result=ok`.
    4. `changed > 0` and `install_rc != 0`: atomically write `/var/lib/gs-update/unreviewed` BEFORE
       running `needs-restarting`; `result=install_failed`.
  - On `download_failed` or `cgroup_not_empty` (before offline install starts), nothing is installed
    and `/var/lib/gs-update/unreviewed` MUST NOT be created.
- **ST-R10 (Numbers-only SSH output, offline `dnf5 needs-restarting`, and Interface 2 marks):**
  - `gs-update` MUST send full `dnf` output to the systemd journal (`logger -t gs-update`) ONLY —
    never to stdout/stderr over SSH (`logger -s` and `tail -40` removed).
  - Post-install restart/reboot checks MUST run strictly offline using two separate DNF5 calls with
    `-C --repo=fedora --repo=updates` (so zero network/DNS packets leave `root`, preventing false
    `drop_other` host-level triggers), with exit codes guarded under `set -e`:
    - `dnf -C --repo=fedora --repo=updates needs-restarting`: `rc == 1` → `reboot_waiting=true`,
      `rc == 0` → `false`, `rc > 1` → fail-safe `true` + journal log.
    - `dnf -C --repo=fedora --repo=updates needs-restarting -s`: `rc == 1` → `restart_waiting=true`,
      `rc == 0` → `false`, `rc > 1` → fail-safe `true` + journal log.
  - On stdout, `gs-update` MUST emit a single bounded line (<= 256 bytes) of fixed-word `key=value`
    pairs with no package names and no free text:
    ```
    gs-update result=<word> changed=<int> reboot_waiting=<true|false> restart_waiting=<true|false>
    ```
    where `<word>` is strictly one of: `ok`, `no_updates`, `download_only_ok`,
    `refused_unreviewed`, `refused_locked`, `refused_no_egress`, `download_failed`,
    `cgroup_not_empty`, `install_failed`.
  - While holding `/run/gs-update.lock`, `gs-update` MUST atomically write
    `/var/lib/gs-update/last-result.json` (`root:root 0644`, directory `/var/lib/gs-update` `0755`)
    for the watcher's root status writer (W1/W4), EXCEPT on `refused_locked`, `refused_unreviewed`,
    and `download` test mode (`download_only_ok`), which MUST NOT overwrite `last-result.json`.
  - `gs-update` MUST NOT reboot AMDServer or restart services automatically (Open Decision 4).

### D. Weekly update gating on aiserver (S3, S4)

- **ST-R11 (Independent weekly timer):** The weekly update MUST be triggered ONLY by `gs-steward`'s
  own systemd timer (`gs-steward-update.timer`), never by a word in the watcher's state file.
  Until S4 is deployed and armed, `gs-steward-update.timer` MUST remain disabled and stopped.
- **ST-R12 (Dual unreviewed marks and alerts-open gate):**
  - Before invoking `gs-update` over SSH, `gs-steward` MUST acquire `/var/lib/gs-steward/update.lock`
    and verify all of:
    1. Local unreviewed mark `/var/lib/gs-steward/unreviewed` does NOT exist (check `-e` / `-L`).
    2. Watcher state file passes all ST-R13 checks (present, safe permissions, schema-valid, fresh).
    3. State file explicitly reports `alerts == "clear"` (exact contract word; absent or stale means
       open) and `front_door_action == "none"`.
  - If any check fails, `gs-steward` MUST NOT connect to AMDServer and MUST log a fixed-word skip
    reason to its local log/journal.
  - After invoking `gs-update`, `gs-steward` MUST read at most 256 bytes of stdout and validate it
    against the strict fixed-word grammar of ST-R10.
  - `gs-steward` MUST atomically write `/var/lib/gs-steward/unreviewed` on `result=ok`,
    `result=install_failed`, `result=refused_unreviewed`, `result=download_only_ok`, OR any
    unexpected exit code, malformed output, or dropped SSH connection (fail-closed: if the castle
    may have installed packages or behaved unexpectedly, pause until the owner inspects). Only
    `no_updates`, `refused_locked`, `refused_no_egress`, `download_failed`, and `cgroup_not_empty`
    leave the local mark unset.
  - `gs-steward`'s code MUST NOT include any path that removes `/var/lib/gs-steward/unreviewed`.
    Only the owner's baseline refresh (Interface 3) clears both marks.

### E. State file consumption, front door, and unit actions (S4)

- **ST-R13 (Fail-closed state file validation):** The watcher-to-steward state file MUST live in a
  dedicated neutral `setgid` directory outside `/var/lib/gs-watch/`:
  `/var/lib/gstories/cell-state/steward_state.json` (parent `/var/lib/gstories` `root:root 0755`;
  `/var/lib/gstories/cell-state` `gs-watch:gs-steward 2750` so files created by `gs-watch` inherit
  group `gs-steward` without `CAP_CHOWN`; file `gs-watch:gs-steward 0640`). Whenever `gs-steward`
  reads it, it MUST:
  - open it with `O_RDONLY | O_NOFOLLOW` (refusing symlinks);
  - verify via `fstat(fd)` that it is a regular file, `st_nlink == 1`, owned by `gs-watch`, with
    `(st_mode & 0o027) == 0` (no group-write and no world bits);
  - read at most `4097` bytes from `fd` and reject if `size == 0` or `size > 4096`;
  - parse strictly against the frozen JSON schema (rejecting unknown keys, wrong types,
    non-allowlisted words, paths, or free text);
  - verify freshness: the state file's timestamp MUST be within the contract's max age (proposed:
    45 minutes / `2700 s`, aligned with 15-minute pulls and 1-hour missed-pull alert) and not more
    than `60 s` in the future.
  - On ANY failure (missing, unreadable, bad owner/mode/nlink, oversized, malformed, schema error,
    or stale): **fail closed** — perform NO update, NO front-door close, NO unit stop, and NO unit
    restart, and log a fixed-word refusal.
- **ST-R14 (Host-level trigger precedence and front-door closure):**
  - If the validated state file has `front_door_action == "close"` (host-level trigger),
    `gs-steward` MUST immediately invoke `gs-stop-front` using `id_ed25519_stop-front`.
  - Both `state=inactive` and `state=failed` from `gs-stop-front` count as confirmed stopped.
  - While `front_door_action == "close"` is active, `gs-steward` MUST NOT restart `stfront.service`
    or any other unit, and MUST NOT run `gs-update`.
  - Deduplication via `/var/lib/gs-steward/acted.json` (`gs-steward:gs-steward 0600`): if
    `gs-stop-front` fails over SSH or returns `active`/`activating`/`deactivating`/`unknown`,
    `gs-steward` retries on the next 5-minute tick; once confirmed stopped (`inactive` or `failed`),
    `gs-steward` re-sends `gs-stop-front` only if a **newer** `pull_id` reports
    `stfront_active == true`.
- **ST-R15 (Per-unit stop and restart with pull deduplication and steward-owned cooldown):**
  - For each unit slug in the capability table marked `desired == "stop"`: invoke `stop-<slug>`
    once when transitioning to `stop` (or if a newer `pull_id` still reports
    `observed_active == true`), retrying on 5-minute ticks only if the prior SSH call failed or did
    not confirm `inactive`/`failed`.
  - For each unit slug marked `desired == "restart"`:
    - Check `/var/lib/gs-steward/acted.json` first so the same `(unit, pull_id)` is never replayed
      on 5-minute fallback ticks.
    - Check `gs-steward`'s own `/var/lib/gs-steward/restarts.json` (`gs-steward:gs-steward 0600`)
      and MUST NEVER trust any restart count from the watcher.
    - **Limit:** at most **1 restart per unit per cooldown window** (proposed: 24 hours / `86400 s`;
      Open Decision 2).
    - Record the restart timestamp in `restarts.json` (and `pull_id` in `acted.json`) atomically
      *before* invoking SSH (so a crash or timeout cannot bypass the limit).
    - If the unit is already at its limit within the cooldown window, `gs-steward` MUST NOT restart
      it; the unit stays stopped, `gs-steward` logs `restart_limit_reached` once for that `pull_id`,
      and the watcher reports the stopped unit on its next pull.
- **ST-R16 (Serialization, split locks, and responsiveness):**
  - `gs-steward-act.service` MUST be triggered by `gs-steward-act.path` (`PathChanged=` on
    `/var/lib/gstories/cell-state/steward_state.json`) with a 5-minute fallback timer
    (`gs-steward-act.timer`).
  - `gs-steward` MUST use two separate lockfiles in `/var/lib/gs-steward/`: `act.lock` (serializes
    `gs-steward-act` runs) and `update.lock` (serializes `gs-steward-update`).
  - If `update.lock` is held when `gs-steward-act` runs, `gs-stop-front` and `gs-svc stop` MUST
    still execute immediately (no 70-minute containment delay), while `gs-svc restart` MUST defer to
    the next 5-minute tick without consuming `restarts.json` or `acted.json`.
- **ST-R17 (SSH client hardening, timeouts, and output handling):**
  - Every SSH invocation from `gs-steward` MUST pass `-F /dev/null`, `-o BatchMode=yes`,
    `-o IdentitiesOnly=yes`, `-o IdentityAgent=none`, `-o AddressFamily=inet`,
    `-o StrictHostKeyChecking=yes`, `-o HostKeyAlias=amdserver-castle`,
    `-o UserKnownHostsFile=/etc/gstories/steward_known_hosts`, `-o GlobalKnownHostsFile=/dev/null`,
    `-o ClearAllForwardings=yes`, `-o ForwardAgent=no`, `-o ForwardX11=no`, `-o RequestTTY=no`,
    `-o ControlMaster=no`, `-o ConnectTimeout=15`, `-o ServerAliveInterval=30`,
    `-o ServerAliveCountMax=3`.
  - Execution timeouts: `gs-steward-act.service` `TimeoutStartSec=180` (with a `120 s` per-SSH
    subprocess timeout, accommodating `spm-proxy`'s 90 s `ExecStartPre` startup wait);
    `gs-steward-update.service` `TimeoutStartSec=4200`.
  - `gs-steward` MUST cap and schema-check all stdout from AMDServer (<= 256 bytes, fixed-word
    grammar) and discard stderr (counting bytes only), never logging raw text from AMDServer.
- **ST-R18 (systemd unit hardening on aiserver):** `gs-steward`'s systemd services MUST run with
  `User=gs-steward`, `Group=gs-steward`, `NoNewPrivileges=yes`, `PrivateTmp=yes`,
  `PrivateDevices=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `ProtectKernelTunables=yes`,
  `ProtectKernelModules=yes`, `ProtectControlGroups=yes`, `RestrictNamespaces=yes`,
  `RestrictSUIDSGID=yes`, `ReadWritePaths=/var/lib/gs-steward`, `CapabilityBoundingSet=`,
  `AmbientCapabilities=`, `LockPersonality=yes`, `MemoryDenyWriteExecute=yes`, `UMask=0077`, and
  `RestrictAddressFamilies=AF_INET AF_UNIX` (no unprefixed `ReadOnlyPaths=`, since
  `ProtectSystem=strict` already mounts the rest of the filesystem read-only).

## 5. Checks

Every increment is verified against the checks below and recorded in an expression record
([`docs/specs/templates/expression_record.md`](../../docs/specs/templates/expression_record.md)).

| Check | Proves | What must be observed |
|---|---|---|
| ST-C1 | ST-R5, ST-R6 | `sshd -T -C user=gsstew,addr=<aiserver>` shows `authorizedkeysfile /etc/ssh/authorized_keys/gsstew`, `disableforwarding yes`, `allowtcpforwarding no`, `permitty no`, `permituserrc no`. Connecting as `gsstew` from any other address is refused. `25-gsstew.conf` ends with `Match all`. |
| ST-C2 | ST-R5, ST-R6 | Using a `gsstew` key with extra SSH command arguments (`ssh ... 'id'`), a shell request (`-t`), agent forwarding (`-A`), or port forwarding (`-L`/`-R`) produces no shell, no forward, ignores `SSH_ORIGINAL_COMMAND`, and logs 0 SELinux AVCs. |
| ST-C3 | ST-R7 | `visudo -cf /etc/sudoers.d/gsstew` passes and `sudo -l -U gsstew` lists ONLY the exact root-owned wrappers (`gs-update ""`, `gs-stop-front ""`, and exact `gs-svc <stop\|restart> <slug>` lines) with `NOPASSWD:`; no wildcards, no bare zero-arg entries, no `systemctl`, no shell. |
| ST-C4 | ST-R7 | Calling `/usr/local/sbin/gs-svc` directly (as root in a test) with `egress-rules`, `tailscaled`, `sshd`, `gpu-tune`, `gs-heat-guard`, `stop stfront`, or an unknown/traversal name exits `64` (`result=refused_unit`) without touching any unit. |
| ST-C5 | ST-R7 | With a test `/var/lib/gsmon/heat-trip` file present, `gs-svc restart llm-chat-hauhau` refuses (exit `77`, `result=refused_heat_trip`) without invoking `systemctl`, leaving the unit stopped. |
| ST-C6 | ST-R8 | `nft list table inet egress` contains `gsstew` in rule 2 (drop; `drop_other` after W6). Running a test outbound/loopback connection as `gsstew` fails and increments the drop counter; normal `gsstew` wrapper invocations increment zero drops and 0 AVCs. |
| ST-C7 | ST-R9, ST-R10 | `gs-update` with `/var/lib/gs-update/unreviewed` (file or symlink) exits `76` (`result=refused_unreviewed`) without downloading or touching `last-result.json`. A concurrent run exits `75` (`result=refused_locked`) without touching `last-result.json`. A 0-package run emits `result=no_updates` and creates no `unreviewed` mark. A run installing packages creates `unreviewed` + `last-result.json`, sends full `dnf` output to the journal only, prints only the single `<= 256 B` fixed-word line, and causes **0 `drop_other` drops** during offline `dnf5 needs-restarting`. |
| ST-C8 | ST-R7, ST-R12 | No `gsstew` wrapper and no `gs-steward` code path can remove `/var/lib/gs-update/unreviewed` or `/var/lib/gs-steward/unreviewed`. |
| ST-C9 | ST-R1, ST-R2, ST-R3, ST-R4 | On aiserver, `osmon` cannot list or read `/var/lib/gs-steward/` or its keys, and cannot write to `/usr/local/lib/gs-steward/` or `/var/lib/gstories/cell-state/`. `gs-steward` cannot read ntfy's config/tokens or `/var/lib/gs-watch/`. |
| ST-C10 | ST-R11, ST-R12, ST-R13 | Missing, symlinked, wrong-owner, group-writable (`0660`), world-readable (`0644`), oversized (`> 4096 B`), malformed, schema-invalid, future (`> +60 s`), or stale (`> 2700 s`) state files block BOTH `gs-update` and all unit/front-door actions. `alerts != "clear"` or either `unreviewed` mark alone blocks `gs-update`. |
| ST-C11 | ST-R14, ST-R16 | A valid state file with `front_door_action == "close"` (even alongside a unit `restart` and/or an active `update.lock`) stops `stfront.service` via `gs-stop-front`, accepts `inactive` or `failed` as stopped, leaves all other stack units active, skips unit restarts and updates, and does not spam SSH on subsequent 5-min ticks for the same `pull_id`. |
| ST-C12 | ST-R15, ST-R16 | A valid state file requesting restart of a listed unit (`pull_id: N`) restarts it once, records `restarts.json` + `acted.json`, and does not replay on 5-min ticks for `pull_id: N`. A second request on a newer `pull_id: N+1` within 24 h is refused (`restart_limit_reached`, 0 SSH calls) and leaves the unit stopped regardless of any watcher count. |
| ST-C13 | ST-R17 | A simulated oversized (`> 256 B`) or non-schema SSH reply is rejected by `gs-steward` without logging raw text; an unexpected exit/disconnect during `gs-update` sets `/var/lib/gs-steward/unreviewed` (fail-closed). |

## 6. Interfaces

1. **Watcher -> Steward state file (Interface 1):** Defined in `cells/CONTRACT_state_file.md`
   (drafted by the watcher chat, reviewed by this chat, frozen by the owner before S4). Fixed words
   only; located at `/var/lib/gstories/cell-state/steward_state.json` (`gs-watch:gs-steward 0640`
   inside `2750` `setgid` dir). Required fields: `schema_version`, monotonic `pull_id`, UTC
   timestamp (epoch seconds and/or ISO-8601 UTC), `alerts` (`"clear"` | `"open"`),
   `front_door_action` (`"none"` | `"close"`), `stfront_active` (`bool`), and `units` mapping each
   `[a-z0-9-]` slug in ST-R6 to `{"desired": "none"|"stop"|"restart", "observed_active": bool}`.
2. **`gs-update` -> Watcher status writer (Interface 2):** Defined in `cells/CONTRACT_state_file.md`
   (section 2). Written by `gs-update` (S1) under `/var/lib/gs-update/`:
   - `/var/lib/gs-update/unreviewed` (`root:root 0644`): presence means an unreviewed install is
     waiting; contains UTC timestamp, change count, and sorted NEVRA diff for owner review.
   - `/var/lib/gs-update/last-result.json` (`root:root 0644`): fixed-word JSON with
     `schema_version`, `timestamp_utc`, `result` (ST-R10 enum), `changed_count` (distinct
     `NAME.ARCH` packages changed), `reboot_waiting` (`bool`), `restart_waiting` (`bool`).
3. **Owner baseline refresh (Interface 3):** Specified by the watcher chat (Settle #6), reviewed by
   this chat. Owner-only (root route until `gs-run`). Refreshes H2's baselines first, then
   idempotently (`rm -f`) clears BOTH `/var/lib/gs-update/unreviewed` on AMDServer and
   `/var/lib/gs-steward/unreviewed` on aiserver (succeeding cleanly even if only one side's mark was
   set, e.g. after an SSH drop or a `changed=0` `install_failed`).

## 7. Proposed build increments

Detailed build, verification, and rollback procedures live in [`cells/steward/PLAN.md`](PLAN.md).
Each increment gets one independent review (Claude, using `.claude/agents/security-architect.md`)
and the owner's go before building. All root-route scripts on aiserver follow the `apply` / `check`
/ `rollback` pattern (`aiserver/hardening/gs_interim_harden.sh`).

| # | Increment | Where | Deployed by | Dependencies | Rollback |
|---|---|---|---|---|---|
| S1 | `gs-update`: unreviewed mark, refusal while set, RPM before/after diff, offline `dnf5 needs-restarting`, `last-result.json`, fixed-word stdout only, journal-only `dnf` output | AMDServer (`amdserver/e8/h1/gs-update`) | Royal chat, in a Titan window | Interface 2 format agreed with watcher; Open Decision 4 | Restore previous `/usr/local/sbin/gs-update`, remove `/var/lib/gs-update/` |
| S2 | `gsstew`: account (`--home-dir /`), root-owned `authorized_keys`, `25-gsstew.conf` (`Match all`), `gsstew-dispatch`, `gs-stop-front`, `gs-svc`, `/etc/sudoers.d/gsstew` (`""`), `egress.nft` rule 2 (5-min dead-man's switch) | AMDServer | Royal chat, in a quiet Titan window | Open Decision 1 *(optional: run S3 aiserver keygen first to install real pubkeys in one Titan window)* | Remove `gsstew` drop-in/sudoers/wrappers/account, restore `egress.nft`, restart stack + `spm-postgres` |
| S3 | `gs-steward` account, 13 per-job keys generated inside it, public keys installed on AMDServer, interim root-owned code dir, untracked `/etc/gstories/steward.{local.conf,known_hosts}`, `gs-steward-update.timer` (installed **disabled**) | aiserver (+ pubkeys to AMDServer) | Owner (root route) + Royal chat (pubkeys) | S1, S2; Open Decisions 3, 4, 5 | Stop/disable timer, remove `/usr/local/lib/gs-steward`, `/var/lib/gs-steward`, `gs-steward` |
| S4 | State-file reader (`PathChanged=` + 5-min timer, `acted.json`, split locks), alerts-open gate wired into `gs-steward-update`, timer armed, front-door close, unit stop/restart with steward-owned cooldown | aiserver | Owner (root route) | Frozen `CONTRACT_state_file.md`, watcher W1–W4, W6 (idle week), W7; Open Decision 2 | `disarm` (disable path/timers) or `rollback` (revert to S3) |

## 8. Open decisions for the owner

1. **Unit allowlists for `gs-stop` and `gs-restart` (Settle #1):**
   Proposed starting list from `amdserver/AGENT.md` (protected units `egress-rules.service`,
   `tailscaled.service`, `sshd.service`, `gpu-tune.service`, and `gs-heat-guard.service` are
   permanently excluded):

   | Unit | Slug | `gs-stop` | `gs-restart` | Notes |
   |---|---|---|---|---|
   | `stfront.service` | `stfront` | Dedicated `gs-stop-front` | Yes (blocked during host trigger) | Front door |
   | `sillytavern.service` | `sillytavern` | Yes | Yes | Chat frontend |
   | `spm-proxy.service` | `spm-proxy` | Yes | Yes | SPM proxy |
   | `spm-engine.service` | `spm-engine` | Yes | Yes | SPM engine |
   | `llm-chat@hauhau.service` | `llm-chat-hauhau` | Yes | Yes (blocked if `heat-trip` exists) | Chat model |
   | `llm-embed.service` | `llm-embed` | Yes | Yes | CPU embeddings |
   | `spm-postgres.service` | — | *Owner choice* | *Owner choice* | User Quadlet under `spm` (uid 986); controlling it from a root wrapper requires talking to `spm`-owned `/run/user/986/bus` (crossing from root into an untrusted service account's D-Bus), and it already has `Restart=on-failure` inside `user@986.service`. **Recommendation:** omit from steward automation and handle Postgres by hand. |

2. **Restart cooldown window (Settle #2):**
   **Recommendation:** **1 restart per unit per 24 hours** (counted solely by `gs-steward`). At the
   limit, the unit stays stopped and the watcher alerts the owner. Confirm 24 h (or pick another
   window, e.g. 6 h or 12 h).
3. **Weekly update schedule (Settle #3):**
   **Recommendation:** **Sunday 04:00 local time**, `RandomizedDelaySec=1800` (30 min),
   `Persistent=false` (avoids catching up during peak household hours after a reboot). Confirm day
   and time.
4. **Post-install restarts/reboots (Settle #4):**
   **Recommendation:** The steward **never reboots** AMDServer and **never restarts services** for
   updates; it records `reboot_waiting` and `restart_waiting` for the status file, and the owner
   decides. Confirm.
5. **How the update's package list reaches the owner (Settle #5):**
   - **Option A (Recommended):** `status.json` and ntfy carry only counts (`changed_count`),
     `unreviewed`, `result`, and `reboot_waiting`/`restart_waiting`. The owner reads the NEVRA
     package list via the owner-only `detail` pull (or during the baseline-refresh session). Keeps
     package names completely out of the numbers-only channel and ntfy.
   - **Option B:** Watcher relays sanitized package names in the ntfy message.
   Confirm Option A or B.

## 9. Found on the live box (DNA log)

*None yet — steward not deployed. Record here as S1–S4 run on today's AMDServer:*
- Actual `gs-update` runtime (download + offline install) and empirical verification of offline `dnf5 -C --repo=fedora --repo=updates needs-restarting` (and `-s`) exit codes on AMDServer.
- Behavior of each listed unit on `stop` and `restart` (including `spm-proxy` startup duration and whether `sudo -n` as `gsstew` triggers 0 `egress` drops and 0 SELinux AVCs).
- Any discrepancies with `amdserver/AGENT.md` or E8 H1/H2.

## 10. Changelog

- **0.2 (2026-12-29):** Applied Carbon internal pre-review findings F1–F9: offline `dnf5 -C needs-restarting` (two calls) and `set -e`-safe post-install handling in `gs-update` (F1); `pull_id` + `acted.json` deduplication and `stfront_active`/`observed_active` in Interface 1 (F2); isolated `/etc/ssh/sshd_config.d/25-gsstew.conf` with `Match all`, `etc_t` label, and `sudoers` zero-arg `""` syntax (F3); `180 s` act timeout, split `act.lock`/`update.lock`, `failed` stopped state, and `reset-failed` before restart (F4); neutral `setgid` `/var/lib/gstories/cell-state/` dir, `fstat`/`nlink`/`0o027` check, and cleaned `ProtectSystem=strict` unit hardening (F5); `last-result.json` overwrite protection, `changed=0` failure path, `cgroup_not_empty` alignment, and idempotent Interface 3 clearing (F6); explicit 13-key `[a-z0-9-]` capability table and `gsstew` `--home-dir /` (F7); untracked `/etc/gstories/steward_known_hosts` with `HostKeyAlias` and `-F /dev/null` + `AddressFamily=inet` (F8); header note and `spm-postgres` D-Bus rationale (F9). Added companion [`cells/steward/PLAN.md`](PLAN.md).
- **0.1 (2026-12-29):** Initial draft from `cells/README.md`, `cells/steward/HANDOFF.md`, Plan E rev 0.5, E8 rev 0.12, and Seed 0.8.
