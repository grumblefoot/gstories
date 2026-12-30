# Steward cell spec

Version 0.3 (draft), 2026-12-29. Format and wording rules: [`docs/specs/README.md`](../../docs/specs/README.md)
(adapted to machine-specific cell DNA per [`cells/README.md`](../README.md)).

## 1. Purpose and boundary

The steward (`gs-steward` on aiserver, `gsstew` on AMDServer) is a small, deterministic basic cell
(seed 2a) that runs AMDServer's routine maintenance and containment jobs under the owner's standing
approvals. **At runtime it runs no model and exercises no judgment beyond fixed rules.**

What the steward does:
- **Weekly OS update (`gs-update`)**: runs on the steward's own weekly timer on aiserver, never on
  the watcher's word, and only when no alert or trigger is open and no earlier run is unreviewed.
- **Close the front door (`gs-stop-front`)**: persistently marks the front door closed, stops
  `stfront.service` immediately, and confirms its stopped state over SSH when the watcher's state
  file reports a host-level cell-death trigger.
- **Stop or restart a listed unit (`gs-svc`)**: stops or restarts one service from a fixed
  allowlist when requested by the watcher's state file, enforcing its own per-unit restart count
  and cooldown (one restart, then stop and wait for the owner).

What is **not** the steward's job:
- Watching AMDServer, checking hashes, or sending alerts/heartbeats (the watcher's job). The
  steward holds **no ntfy token**; its results appear in the watcher's next status pull.
- Clearing `/var/lib/gs-update/unreviewed`, `/var/lib/gs-steward/unreviewed`,
  `/var/lib/gs-front/closed`, or refreshing H2's hash baselines (owner-only paths).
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
| G6 | Connection flooding (`MaxStartups`) on AMDServer port 22 from a compromised `osmon` or goldfish web cell sharing aiserver's IP could still delay SSH logins even with `PerSourcePenaltyExemptList` set. | B1 step 2 (aiserver per-account firewall blocks `osmon` and web cell from AMDServer port 22). |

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
- Persistence of front-door containment once closed.
- Service availability on AMDServer (preventing restart loops or unauthorized service stops).
- The steward's SSH private keys and local state on aiserver.

| Attacker | Reaches | Threat to steward | Main controls |
|---|---|---|---|
| Tricked agent or compromised `osmon` on aiserver (A6) | Dev account, repos, staging | Read `gs-steward` keys, forge state file, edit steward code, trigger `PerSourcePenalties` lockout against aiserver's shared IP | ST-R1–R3, ST-R5 (`PerSourcePenaltyExemptList`), ST-R13; later B1 steps 2, 4, 5 |
| Compromised `gs-watch` (watcher cell) | State file written to steward | Request front-door close, unit stop/restart, or hold back updates (accepted blast radius, seed 2f); try to inject arguments/paths, force restart loops, or trigger `gs-update` | ST-R13–R17 |
| Compromised `gs-steward` on aiserver | `gs-steward`'s SSH keys and local state | Try to gain shell, pass arbitrary args, clear `unreviewed` or `closed` marks, reopen a closed front door via `restart-stfront`, stop protected units, or pivot via SSH forwarding / LAN | ST-R4–R8, ST-R11, ST-R12, ST-R18 (`IPAddressDeny=any`) |
| Compromised service account on AMDServer (`st`, `spm`, `llm`, `stfront`) | Service data, chats, logs | Inject hostile text via `dnf`/systemd/logs into steward's SSH stdout; tamper with service units | ST-R9, ST-R10, ST-R17 |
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
    `/etc/gstories/steward_known_hosts` (`root:gs-steward 0640`, holding AMDServer's SSH host key
    under fixed alias `amdserver-castle`, obtained directly from AMDServer's console or a verified
    Titan session — NEVER copied from `osmon`'s `~/.ssh/known_hosts`). Switching from LAN to
    tailnet at 9b changes only `steward.local.conf` (and the systemd `IPAddressAllow=` drop-in).
- **ST-R3 (Key generation and isolation):** The steward's SSH keys (Ed25519, one distinct keypair
  per job token in ST-R6) MUST be generated inside `gs-steward` (via the owner's root route until
  `gs-run` exists) in `/var/lib/gs-steward/keys/` (`gs-steward:gs-steward 0700`, private keys
  `0600`). Only the public halves leave. `osmon` MUST have zero read, list, or write access to
  `/var/lib/gs-steward/` or any of its subdirectories, sockets, logs, or state files. Only the
  `update` public key is installed onto AMDServer at S3; the remaining action keys are installed
  when S4 is ready to arm (minimizing standing touchless keys before S4).
- **ST-R4 (No ntfy token and no extra credentials):** `gs-steward` MUST NOT hold an ntfy token, an
  admin key, a `gsmon` key, or any credential other than its own per-job `gsstew` SSH keys.

### B. AMDServer `gsstew` SSH, dispatch, persistent front-door closure, and sudoers boundary (S2)

- **ST-R5 (Isolated `sshd_config.d` drop-in and root-owned `authorized_keys`):**
  - `gsstew`'s keys MUST live in root-owned `/etc/ssh/authorized_keys/gsstew` (`root:gsstew 0640`,
    directory `/etc/ssh/authorized_keys` `0755`, SELinux `etc_t`).
  - `gsstew`'s SSH settings MUST live in a dedicated drop-in `/etc/ssh/sshd_config.d/25-gsstew.conf`
    (`root:root 0600`, SELinux `etc_t`), never by editing `10-e7a-hardening.conf` directly (so W1
    and S2 can deploy and roll back independently).
  - `25-gsstew.conf` MUST start in the global section with:
    - `AllowUsers gsstew@<aiserver-addr>` (pre-wipe: LAN IPv4; post-9b: tailnet IPv4);
    - `PerSourcePenaltyExemptList <aiserver-addr>/32` (preventing a compromised `osmon` or web cell
      sharing aiserver's IP from triggering OpenSSH 9.8+ `PerSourcePenalties` and locking out
      containment, watcher pulls, or Titan admin logins).
  - Followed by `Match User gsstew` setting:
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

  **Unit dependency coupling:** `spm-proxy.service` has `Requires=spm-engine.service`
  (`amdserver/e7/p3_spm.sh`). `gs-svc` enforces dependency isolation so restarting `spm-proxy`
  never resurrects a stopped `spm-engine` (ST-R7).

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

- **ST-R7 (Exact `sudoers.d` rules, persistent front-door closure, and wrapper guards):**
  - `/etc/sudoers.d/gsstew` (`root:root 0440`, validated with `visudo -cf` on a temporary copy
    *before* installation) MUST set
    `Defaults:gsstew !requiretty, !fqdn, env_reset, !mail_badpass, !lecture, secure_path="/usr/sbin:/usr/bin"`
    and list ONLY exact `gsstew ALL=(root) NOPASSWD: NOSETENV:` entries matching the capability
    table above — using trailing `""` on zero-argument commands (`/usr/local/sbin/gs-update ""`,
    `/usr/local/sbin/gs-stop-front ""`) so `sudo` enforces zero arguments, and exact literal two-arg
    lines for `/usr/local/sbin/gs-svc <stop|restart> <slug>`. No wildcards, no shell, no direct
    `systemctl`.
  - **Persistent front-door closure:**
    - `stfront.service` MUST receive a systemd drop-in
      `/etc/systemd/system/stfront.service.d/20-gs-front-closed.conf` (`root:root 0644`, bucket P)
      containing `[Unit]` + `AssertPathExists=!/var/lib/gs-front/closed`, so `stfront.service` stays
      stopped across reboots or accidental starts until the owner explicitly clears the mark.
    - `/usr/local/sbin/gs-stop-front` MUST verify `$# -eq 0`, FIRST atomically write
      `/var/lib/gs-front/closed` (`root:root 0644`, dir `/var/lib/gs-front` `0755`, UTC epoch
      timestamp), THEN stop `stfront.service`, query `systemctl is-active -- stfront.service`, map
      the output through a strict hardcoded `case` (`active|inactive|failed|activating|deactivating`,
      else `unknown`), and print only `gs-stop-front state=<word>`.
  - `/usr/local/sbin/gs-svc` MUST verify `$# -eq 2`, validate `$1` in `{stop, restart}` and `$2`
    against the hardcoded slug map (explicitly refusing `stfront` on `stop` so front-door closure
    uses `gs-stop-front` alone, and refusing `egress-rules`, `tailscaled`, `sshd`, `gpu-tune`,
    `gs-heat-guard`, and any unknown name with exit `64` and `gs-svc result=refused_unit`).
  - Before `restart`, `gs-svc` MUST enforce unit-specific guards without invoking `systemctl`:
    - `restart stfront`: if `[[ -e /var/lib/gs-front/closed || -L /var/lib/gs-front/closed ]]`,
      refuse with exit `78` (`gs-svc action=restart unit=stfront result=refused_front_closed`).
    - `restart llm-chat-hauhau`: if `[[ -e /var/lib/gsmon/heat-trip || -L
      /var/lib/gsmon/heat-trip ]]`, refuse with exit `77` (`gs-svc action=restart
      unit=llm-chat-hauhau result=refused_heat_trip`).
    - `restart spm-proxy`: if `spm-engine.service` is NOT `active` (`! systemctl is-active --quiet
      -- spm-engine.service`), refuse with exit `79` (`gs-svc action=restart unit=spm-proxy
      result=refused_dependency`) so restarting `spm-proxy` can never start a contained or
      limit-reached `spm-engine`.
  - On allowed `restart`, `gs-svc` MUST run `systemctl reset-failed -- "$UNIT" >/dev/null 2>&1 ||
    true` before `systemctl restart -- "$UNIT"`, then emit a single fixed-word line
    `gs-svc action=<stop|restart> unit=<slug> result=<ok|failed> state=<word>`.
  - No wrapper reachable by `gsstew` MAY delete, truncate, or modify `/var/lib/gs-update/unreviewed`,
    `/var/lib/gs-update/installing`, `/var/lib/gs-front/closed`, or H2's baselines.
- **ST-R8 (AMDServer egress block and bucket P):**
  - `table inet egress` rule 2 MUST block `gsstew` from all outbound and loopback traffic
    (`meta skuid "gsstew" counter drop`; jumping to `drop_other` once watcher W6 splits the drop
    counters).
  - `/etc/ssh/authorized_keys/gsstew`, `/etc/ssh/sshd_config.d/25-gsstew.conf` *(note: E8 rev 0.12
    places `/etc/ssh/` in bucket U; propose a narrow bucket-P override for `25-gsstew.conf` to the
    royal chat per `cells/README.md`)*, `/etc/sudoers.d/gsstew`,
    `/etc/systemd/system/stfront.service.d/20-gs-front-closed.conf`,
    `/usr/local/bin/gsstew-dispatch`, `/usr/local/sbin/gs-update`, `/usr/local/sbin/gs-stop-front`,
    and `/usr/local/sbin/gs-svc` MUST all sit in H2's bucket P (project-only; any unexpected change
    is a host-level trigger even during an update week).

### C. `gs-update` castle-side guards and output (S1)

- **ST-R9 (Crash-safe `installing` / `unreviewed` marks and refusal):**
  - `gs-update` MUST set `export LC_ALL=C PATH=/usr/sbin:/usr/bin`, preserve
    `--setopt=install_weak_deps=False` (and rely on `/etc/dnf/libdnf5.conf.d/50-gs-exclude.conf`
    unchanged), and accept only `""` (default `run`) or `"download"` (manual test mode; `gsstew` is
    restricted to `""` by `sudoers`). Invalid arguments exit `64` (`result=refused_args`).
  - `gs-update` MUST acquire `/run/gs-update.lock` (`flock -n 9`; exit `75` if locked, never
    touching `last-result.json`).
  - Immediately after acquiring the lock, if `/var/lib/gs-update/installing` exists (`-e` or `-L`,
    leftover from an interrupted prior run), `gs-update` MUST atomically promote it to
    `/var/lib/gs-update/unreviewed` (`root:root 0644`, noting `interrupted_install`), remove
    `/var/lib/gs-update/installing`, and refuse as below.
  - Next, if `/var/lib/gs-update/unreviewed` exists (`-e` or `-L`), `gs-update` MUST refuse
    immediately (exit `76`), leave both `unreviewed` and `last-result.json` untouched, log to the
    journal, and emit only `gs-update result=refused_unreviewed changed=0 reboot_waiting=false
    restart_waiting=false`.
  - Download unit (`gs-update-dl.service`) uses `RuntimeMaxSec=3000` (50 min, fitting comfortably
    within aiserver's `3900 s` SSH timeout and `4500 s` unit timeout), `StandardOutput=journal`,
    `StandardError=journal` (NO `| logger` pipeline so `wait "$!"` returns `systemd-run`'s exact
    exit code directly). To preserve E8 H1's rule that a closed SSH session stops an in-flight
    download without leaking raw `dnf` output to stdout, `gs-update` keeps its `INT`/`TERM`/`HUP`/
    `EXIT` traps killing `gs-update-dl.service` AND verifies caller connectivity (peer/pipe still
    alive) before proceeding to the offline install.
  - Immediately BEFORE `dnf upgrade -y --cacheonly`, `gs-update` MUST atomically write
    `/var/lib/gs-update/installing` (`root:root 0644`, UTC epoch timestamp). (H2 treats `installing`
    identically to `unreviewed` for bucket-U update drift so a mid-install H2 hash never fires a
    false host-level trigger.)
  - Before and after `dnf upgrade -y --cacheonly`, `gs-update` MUST snapshot installed RPMs
    (`rpm -qa --qf '%{NEVRA}\n' | LC_ALL=C sort`). The offline `dnf` output MUST be routed to the
    journal while capturing `dnf`'s own exit code cleanly (not `logger`'s exit code under
    `pipefail`) and without `set -e` aborting.
  - `changed` is the count of distinct `NAME.ARCH` packages added, upgraded, or removed:
    1. `changed == 0` and `install_rc == 0`: `result=no_updates`; do NOT create `unreviewed`.
    2. `changed > 0` and `install_rc == 0`: atomically write `/var/lib/gs-update/unreviewed` BEFORE
       `needs-restarting`; `result=ok`.
    3. `install_rc != 0` (whether `changed > 0` or `changed == 0`, because RPM scriptlets may have
       run before failing): atomically write `/var/lib/gs-update/unreviewed` BEFORE
       `needs-restarting`; `result=install_failed`.
  - `/var/lib/gs-update/installing` MUST be removed ONLY AFTER `/var/lib/gs-update/unreviewed` (if
    written) and `/var/lib/gs-update/last-result.json` are synced and renamed on disk.
  - On `download_failed` or `cgroup_not_empty` (before offline install starts), nothing is installed
    and neither `installing` nor `unreviewed` is created.
- **ST-R10 (Numbers-only stdout, exit-code table, offline `needs-restarting` + stack check, and Interface 2):**
  - `gs-update`'s `log()` helper MUST write strictly to the journal (`logger -t gs-update -- "$*"`)
    with NO `echo` to stdout; stdout is reserved solely for the single final `<= 256 B` fixed-word
    line:
    ```
    gs-update result=<word> changed=<int> reboot_waiting=<true|false> restart_waiting=<true|false>
    ```
  - **Deterministic exit-code and field table:**

    | `result=` word | Exit code | Default fields | Writes `last-result.json` | Castle `unreviewed` | Aiserver `unreviewed` (ST-R12) |
    |---|---|---|---|---|---|
    | `ok` | `0` | actual | Yes | Yes | Yes |
    | `no_updates` | `0` | `0/actual/actual` | Yes | No | No |
    | `download_only_ok` | `0` | `0/false/false` | No | No | Yes (unexpected for `gsstew`) |
    | `refused_args` | `64` | `0/false/false` | No | No | Yes (unexpected) |
    | `refused_locked` | `75` | `0/false/false` | No | No | No |
    | `refused_unreviewed` | `76` | `0/false/false` | No | Kept | Yes (sync) |
    | `refused_no_egress` | `77` | `0/false/false` | Yes | No | No |
    | `download_failed` | `78` | `0/false/false` | Yes | No | No |
    | `cgroup_not_empty` | `79` | `0/false/false` | Yes | No | No |
    | `install_failed` | `80` | actual | Yes | Yes | Yes |

  - **Post-install `reboot_waiting` and `restart_waiting`:**
    - Run strictly offline with `-C --repo=fedora --repo=updates` (zero network/DNS packets, no
      false `drop_other` trigger), guarding exit codes under `set -e` and logging raw `rc` to the
      journal:
      - `dnf -C --repo=fedora --repo=updates needs-restarting`: `rc == 0` → `reboot_waiting=false`;
        non-zero → `reboot_waiting=true`.
      - `dnf -C --repo=fedora --repo=updates needs-restarting -s` (covers RPM-owned system
        services): `rc != 0` → `restart_waiting=true`.
    - Because `dnf5 needs-restarting -s` only checks services whose unit files belong to an RPM
      (missing hand-written units in `/etc/systemd/system/`), `gs-update` MUST ALSO scan the
      running processes in the cgroups of the active stack units (`stfront`, `sillytavern`,
      `spm-proxy`, `spm-engine`, `llm-chat@hauhau`, `llm-embed`) via `/proc/<pid>/maps` for any
      `(deleted)` mapping under `/usr/`. If any match is found, set `restart_waiting=true` (never
      emit paths or process names, only the boolean).
  - While holding `/run/gs-update.lock`, `gs-update` MUST atomically write
    `/var/lib/gs-update/last-result.json` (`root:root 0644`, dir `/var/lib/gs-update` `0755`) for
    the table rows marked `Yes` above.
  - `gs-update` MUST NOT reboot AMDServer or restart services automatically (Open Decision 4).

### D. Weekly update gating on aiserver (S3, S4)

- **ST-R11 (Independent weekly timer):** The weekly update MUST be triggered ONLY by `gs-steward`'s
  own systemd timer (`gs-steward-update.timer`), never by a word in the watcher's state file.
  Until S4 is deployed and armed, `gs-steward-update.timer` MUST remain disabled and stopped.
- **ST-R12 (Crash-safe `update-inflight`, dual `unreviewed` marks, and alerts-open gate):**
  - Before invoking `gs-update` over SSH, `gs-steward` MUST acquire `/var/lib/gs-steward/update.lock`.
  - If `/var/lib/gs-steward/update-inflight` exists (`-e` or `-L`, leftover from a crash, reboot,
    or timeout kill), `gs-steward` MUST immediately promote it to `/var/lib/gs-steward/unreviewed`,
    remove `update-inflight`, log `promoted_inflight_to_unreviewed`, and exit without connecting.
  - `gs-steward` MUST then verify all of:
    1. Local unreviewed mark `/var/lib/gs-steward/unreviewed` does NOT exist (`-e` / `-L`).
    2. Watcher state file passes all ST-R13 checks (present, safe permissions, schema-valid, fresh).
    3. State file explicitly reports `alerts == "clear"` and `front_door_action == "none"`.
  - If any check fails, `gs-steward` MUST NOT connect to AMDServer and MUST log a fixed-word skip
    reason to its local log/journal.
  - Immediately BEFORE invoking `ssh`, `gs-steward` MUST atomically write
    `/var/lib/gs-steward/update-inflight` (`gs-steward:gs-steward 0600`).
  - After invoking `ssh` (with subprocess timeout `3900 s`, strictly below unit `TimeoutStartSec=4500`),
    `gs-steward` MUST read at most 256 bytes of stdout and verify BOTH the strict ST-R10 grammar AND
    that the exit code matches the ST-R10 table for the reported `result=` word.
  - `gs-steward` MUST atomically write `/var/lib/gs-steward/unreviewed` per the ST-R10 table — AND
    on ANY exit-code/result mismatch, malformed/oversized stdout, timeout, or SSH disconnect
    (fail-closed). Only AFTER `unreviewed` is safely on disk (or a clean non-marking outcome from
    the table is verified) MAY `gs-steward` remove `/var/lib/gs-steward/update-inflight`.
  - `gs-steward`'s code MUST NOT include any path that removes `/var/lib/gs-steward/unreviewed`.
    Only the owner's baseline refresh (Interface 3) clears both marks.

### E. State file consumption, front door, and unit actions (S4)

- **ST-R13 (Fail-closed state file validation):** The watcher-to-steward state file MUST live in a
  dedicated neutral `setgid` directory outside `/var/lib/gs-watch/`:
  `/var/lib/gstories/cell-state/steward_state.json` (parent `/var/lib/gstories` `root:root 0755`;
  `/var/lib/gstories/cell-state` `gs-watch:gs-steward 2750` so files created by `gs-watch` inherit
  group `gs-steward` without `CAP_CHOWN`; file `gs-watch:gs-steward 0640`). Whenever `gs-steward`
  reads it, it MUST:
  - open it with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC` (refusing symlinks and preventing
    a FIFO hang);
  - verify via `fstat(fd)` that it is a regular file, `st_nlink == 1`, owned by `gs-watch`, with
    `(st_mode & 0o027) == 0` (no group-write and no world bits);
  - read at most `4097` bytes from `fd` and reject if `size == 0` or `size > 4096`;
  - parse strictly against the frozen JSON schema (rejecting unknown keys, wrong types,
    non-allowlisted words, paths, or free text);
  - verify freshness: `timestamp_epoch` (integer UTC epoch seconds, single frozen format) MUST be
    within `2700 s` (45 min) of current time and not more than `60 s` in the future.
  - On ANY failure (missing, unreadable, bad owner/mode/nlink, oversized, malformed, schema error,
    or stale): **fail closed** — perform NO update, NO front-door close, NO unit stop, and NO unit
    restart, and log a fixed-word refusal.
- **ST-R14 (Host-level trigger precedence and resilient front-door closure):**
  - If the validated state file has `front_door_action == "close"` (host-level trigger),
    `gs-steward` MUST immediately invoke `gs-stop-front` using `id_ed25519_stop-front`.
  - Both `state=inactive` and `state=failed` from `gs-stop-front` count as confirmed stopped.
  - While `front_door_action == "close"` is active, `gs-steward` MUST NOT restart `stfront.service`
    or any other unit, and MUST NOT run `gs-update`.
  - **Containment resilience:** `gs-steward` MUST invoke `gs-stop-front` once for every **different**
    `pull_id` (`pull_id != last_closed_pull_id`) while `close` is active AND on every `none` →
    `close` transition (so a watcher reinstall resetting `pull_id` to `1` never suppresses closure),
    retrying on 5-minute ticks if SSH failed or did not confirm `inactive`/`failed`. Corrupt or
    unreadable `acted.json` / `restarts.json` MUST NEVER block `gs-stop-front` or `gs-svc stop`.
- **ST-R15 (Per-unit stop, restart cooldown, and stopping looping units at limit):**
  - For each unit slug marked `desired == "stop"`: invoke `stop-<slug>` once for every different
    `pull_id` where `observed_active == true` or on transition to `stop`, retrying on 5-minute ticks
    if prior SSH failed or did not confirm `inactive`/`failed`. Corrupt local state NEVER blocks
    `stop`.
  - For each unit slug marked `desired == "restart"`:
    - If `acted.json` or `restarts.json` is unreadable or corrupt JSON: **block all restarts**
      (fail-closed) and log `local_state_corrupt`.
    - Require strictly newer `pull_id` (`pull_id > last_restarted_pull_id[unit]`) so 5-minute
      fallback ticks never replay the same pull.
    - Check `gs-steward`'s own `/var/lib/gs-steward/restarts.json` (`gs-steward:gs-steward 0600`)
      and MUST NEVER trust any restart count from the watcher. Any stored restart timestamp in the
      future (`ts > now`) counts as inside the cooldown window. Entries older than the cooldown
      window (`86400 s`) are pruned on write.
    - **Limit:** at most **1 restart per unit per cooldown window** (proposed: 24 hours / `86400 s`;
      Open Decision 2). Note: restarting `spm-engine` cascades a systemd restart of `spm-proxy`,
      which does NOT count against `spm-proxy`'s own budget.
    - Record the restart timestamp in `restarts.json` (and `pull_id` in `acted.json`) atomically
      *before* invoking SSH (so a crash or timeout cannot bypass the limit).
    - **At the limit (preventing endless crash loops):** If the unit is already at its limit within
      the cooldown window, `gs-steward` MUST NOT restart it, MUST log `restart_limit_reached`, and
      MUST invoke `stop-<slug>` (once per `pull_id`, except `stfront` which uses `gs-stop-front`
      only on host triggers) so a broken unit with `Restart=on-failure` actually stays stopped until
      the owner intervenes (seed 2d).
- **ST-R16 (Serialization, action ordering, re-reads, and split locks):**
  - `gs-steward-act.service` MUST be triggered by `gs-steward-act.path` (`PathChanged=` on
    `/var/lib/gstories/cell-state/steward_state.json`) with a 5-minute fallback timer
    (`gs-steward-act.timer`).
  - `gs-steward` MUST use two separate lockfiles in `/var/lib/gs-steward/`: `act.lock` (serializes
    `gs-steward-act`) and `update.lock` (serializes `gs-steward-update`).
  - **Ordering and re-read:** Each `gs-steward-act` run executes in strict priority order:
    (1) `gs-stop-front` if `front_door_action == "close"` (stop run if active),
    (2) unit `stop` actions,
    (3) at most **one** unit `restart` per run.
    `gs-steward-act` MUST re-read and re-validate `steward_state.json` before each action AND once
    more right before exiting, so a `close` written while a slow restart was in flight executes
    immediately rather than waiting for the 5-minute fallback timer.
  - If `update.lock` is held when `gs-steward-act` runs, `gs-stop-front` and `gs-svc stop` MUST
    still execute immediately, while `gs-svc restart` MUST defer to the next 5-minute tick without
    consuming `restarts.json` or `acted.json`.
- **ST-R17 (SSH client hardening, timeouts, and output handling):**
  - Every SSH invocation from `gs-steward` MUST pass `-F /dev/null`, `-o BatchMode=yes`,
    `-o IdentitiesOnly=yes`, `-o IdentityAgent=none`, `-o AddressFamily=inet`,
    `-o StrictHostKeyChecking=yes`, `-o HostKeyAlias=amdserver-castle`,
    `-o UserKnownHostsFile=/etc/gstories/steward_known_hosts`, `-o GlobalKnownHostsFile=/dev/null`,
    `-o ClearAllForwardings=yes`, `-o ForwardAgent=no`, `-o ForwardX11=no`, `-o RequestTTY=no`,
    `-o ControlMaster=no`, `-o ConnectTimeout=15`, `-o ServerAliveInterval=30`,
    `-o ServerAliveCountMax=3`.
  - **Timeout budgets:**
    - `gs-steward-act.service`: `TimeoutStartSec=360`; per-SSH subprocess timeout `60 s` for
      `stop-front`/`stop`, `150 s` for `restart` (covering `spm-proxy`'s 90 s `ExecStartPre` + stop
      time).
    - `gs-steward-update.service`: `TimeoutStartSec=4500`; per-SSH subprocess timeout `3900 s`
      (above `gs-update-dl.service`'s `RuntimeMaxSec=3000` + offline install + checks, and strictly
      below `4500 s` so `steward.py` can finalize `update-inflight` → `unreviewed` cleanly).
  - `gs-steward` MUST cap and schema-check all stdout from AMDServer (<= 256 bytes, fixed-word
    grammar) and discard stderr (counting bytes only), never logging raw text from AMDServer.
- **ST-R18 (systemd unit hardening on aiserver):** `gs-steward`'s systemd services MUST run with
  `User=gs-steward`, `Group=gs-steward`, `NoNewPrivileges=yes`, `PrivateTmp=yes`,
  `PrivateDevices=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `ProtectKernelTunables=yes`,
  `ProtectKernelModules=yes`, `ProtectControlGroups=yes`, `RestrictNamespaces=yes`,
  `RestrictSUIDSGID=yes`, `ReadWritePaths=/var/lib/gs-steward`, `CapabilityBoundingSet=`,
  `AmbientCapabilities=`, `LockPersonality=yes`, `MemoryDenyWriteExecute=yes`, `UMask=0077`,
  `RestrictAddressFamilies=AF_INET AF_UNIX`, and an untracked drop-in
  `/etc/systemd/system/gs-steward-*.service.d/10-addr.conf` setting `IPAddressDeny=any` and
  `IPAddressAllow=<AMDServer-IPv4>/32` (defense in depth before B1 step 2; no unprefixed
  `ReadOnlyPaths=`).

## 5. Checks

Every increment is verified against the checks below and recorded in an expression record
([`docs/specs/templates/expression_record.md`](../../docs/specs/templates/expression_record.md)).

| Check | Proves | What must be observed |
|---|---|---|
| ST-C1 | ST-R5, ST-R6 | `sshd -T -C user=gsstew,addr=<aiserver>` shows `authorizedkeysfile /etc/ssh/authorized_keys/%u`, `disableforwarding yes`, `allowtcpforwarding no`, `permitty no`, `permituserrc no`, and `persourcepenaltyexemptlist <aiserver>/32`. Connecting as `gsstew` from any other address is refused. Admin login from a new Titan session still succeeds (`AllowUsers` accumulation verified). `25-gsstew.conf` ends with `Match all`. |
| ST-C2 | ST-R5, ST-R6 | Using a `gsstew` key with extra SSH command arguments (`ssh ... 'id'`), a shell request (`-t`), agent forwarding (`-A`), or port forwarding (`-L`/`-R`) produces no shell, no forward, ignores `SSH_ORIGINAL_COMMAND`, and logs 0 SELinux AVCs. |
| ST-C3 | ST-R7 | `visudo -cf` passes on a temp copy before install; `sudo -l -U gsstew` lists ONLY the exact `(root) NOPASSWD: NOSETENV:` root-owned wrappers (`gs-update ""`, `gs-stop-front ""`, and exact `gs-svc <stop\|restart> <slug>` lines); no wildcards, no bare zero-arg entries, no `systemctl`, no shell. |
| ST-C4 | ST-R7 | Calling `/usr/local/sbin/gs-svc` directly (as root in a test) with `egress-rules`, `tailscaled`, `sshd`, `gpu-tune`, `gs-heat-guard`, `stop stfront`, or an unknown/traversal name exits `64` (`result=refused_unit`) without touching any unit. |
| ST-C5 | ST-R7 | With a test `/var/lib/gsmon/heat-trip` file present, `gs-svc restart llm-chat-hauhau` exits `77` (`result=refused_heat_trip`) without invoking `systemctl`, leaving the unit stopped. |
| ST-C6 | ST-R8 | `nft list table inet egress` contains `gsstew` in rule 2 (drop; `drop_other` after W6). A test outbound/loopback connection as `gsstew` fails and increments the drop counter; normal `gsstew` wrapper runs increment 0 drops and 0 AVCs. |
| ST-C7 | ST-R9, ST-R10 | `gs-update`: (a) with `unreviewed` (file or symlink) exits `76` without touching `last-result.json`; (b) with leftover `installing` promotes it to `unreviewed` and exits `76`; (c) concurrent run exits `75` without touching `last-result.json`; (d) `download` mode exits `0` (`download_only_ok`), leaves `last-result.json` untouched, creates no `unreviewed`; (e) `egress-rules` stopped exits `77` (`refused_no_egress`); (f) SSH drop mid-download kills `gs-update-dl.service` and installs nothing; (g) forced download failure exits `78` and installs nothing; (h) 0-package run exits `0` (`no_updates`, no `unreviewed`); (i) package install writes `installing` → `unreviewed` + `last-result.json` → removes `installing`, logs raw `dnf` to journal only, emits `<= 256 B` stdout, causes **0 `drop_other` drops** during offline `needs-restarting`, and a known-positive deleted-`/usr/` mapping flips `restart_waiting=true`. |
| ST-C8 | ST-R7, ST-R12 | No `gsstew` wrapper and no `gs-steward` code path can remove `/var/lib/gs-update/unreviewed`, `/var/lib/gs-front/closed`, or `/var/lib/gs-steward/unreviewed`. |
| ST-C9 | ST-R1–R4 | On aiserver, `osmon` cannot list or read `/var/lib/gs-steward/`, its keys, or `/etc/gstories/steward.*`, and cannot write `/usr/local/lib/gs-steward/` or `/var/lib/gstories/cell-state/`. `gs-steward` cannot read ntfy's config/tokens or `/var/lib/gs-watch/`. |
| ST-C10 | ST-R11–R13 | Missing, symlinked, FIFO, wrong-owner, group-writable (`0660`), world-readable (`0644`), oversized (`> 4096 B`), malformed, schema-invalid, future (`> +60 s`), or stale (`> 2700 s`) state files block BOTH `gs-update` and all unit/front-door actions. `alerts != "clear"`, leftover `update-inflight`, or either `unreviewed` mark alone blocks `gs-update`. |
| ST-C11 | ST-R7, ST-R14, ST-R16 | `front_door_action == "close"` writes `/var/lib/gs-front/closed`, stops `stfront.service` (`inactive` or `failed` accepted), leaves other stack units active, skips restarts and updates, and survives a reboot (or `systemctl start stfront` fails `AssertPathExists=!`). Direct `gs-svc restart stfront` exits `78` (`refused_front_closed`). A `close` arriving mid-restart is caught by the re-read before exit; corrupt `acted.json` never blocks `close`; a `pull_id` reset still executes `close`. |
| ST-C12 | ST-R7, ST-R15, ST-R16 | Restart of a listed unit (`pull_id: N`) runs once, records `restarts.json` + `acted.json`, and does not replay on 5-min ticks for `pull_id: N`. A second request (`pull_id: N+1`) within 24 h logs `restart_limit_reached`, makes 0 restart calls, and invokes `stop-<slug>` so a looping unit stays stopped. With `spm-engine` stopped, `gs-svc restart spm-proxy` exits `79` (`refused_dependency`) and leaves `spm-engine` stopped. Corrupt `restarts.json` or future timestamp blocks restarts. |
| ST-C13 | ST-R12, ST-R17 | Oversized (`> 256 B`) or non-schema SSH reply is rejected with 0 raw bytes logged; exit-code/result mismatch, SSH timeout (`3900 s`), or disconnect during `gs-update` promotes `update-inflight` to `/var/lib/gs-steward/unreviewed`. |
| ST-C14 | ST-R18 | `systemctl show` on `gs-steward-update.service` and `gs-steward-act.service` confirms `NoNewPrivileges=yes`, `ProtectSystem=strict`, `PrivateDevices=yes`, `MemoryDenyWriteExecute=yes`, `UMask=0077`, `IPAddressDeny=any`, and `IPAddressAllow=<AMDServer>/32`. |
| ST-C15 | ST-R16 | Holding `/var/lib/gs-steward/update.lock` while a state file requests a unit `restart` makes 0 SSH calls and leaves `restarts.json` and `acted.json` unchanged; releasing `update.lock` allows the restart on the next tick. Holding `update.lock` while `front_door_action == "close"` still executes `gs-stop-front` immediately. |

## 6. Interfaces

1. **Watcher -> Steward state file (Interface 1):** Defined in `cells/CONTRACT_state_file.md`
   (drafted by the watcher chat, reviewed by this chat, frozen by the owner before S4). Fixed words
   only; located at `/var/lib/gstories/cell-state/steward_state.json` (`gs-watch:gs-steward 0640`,
   explicitly `chmod 0640` after atomic write inside `2750` `setgid` dir). Required fields:
   `schema_version` (`1`), monotonic `pull_id` (int), `timestamp_epoch` (integer UTC epoch
   seconds), `alerts` (`"clear"` | `"open"`), `front_door_action` (`"none"` | `"close"`),
   `stfront_active` (`bool`), and `units` mapping each `[a-z0-9-]` slug in ST-R6 to
   `{"desired": "none"|"stop"|"restart", "observed_active": bool}`.
2. **`gs-update` -> Watcher status writer (Interface 2):** Defined in `cells/CONTRACT_state_file.md`
   (section 2). Written by `gs-update` (S1) under `/var/lib/gs-update/`:
   - `/var/lib/gs-update/installing` (`root:root 0644`): present while offline install is running;
     H2 treats it like `unreviewed` for bucket-U update drift.
   - `/var/lib/gs-update/unreviewed` (`root:root 0644`): presence means an unreviewed install is
     waiting; contains UTC timestamp, change count, and sorted NEVRA diff for owner review.
   - `/var/lib/gs-update/last-result.json` (`root:root 0644`): fixed-word JSON with
     `schema_version`, `timestamp_epoch`, `result` (ST-R10 enum), `changed_count` (distinct
     `NAME.ARCH` packages changed), `reboot_waiting` (`bool`), `restart_waiting` (`bool`).
3. **Owner baseline refresh (Interface 3):** Specified by the watcher chat (Settle #6), reviewed by
   this chat. Owner-only (root route until `gs-run`). Refreshes H2's baselines first, then
   idempotently (`rm -f`) clears BOTH `/var/lib/gs-update/unreviewed` on AMDServer and
   `/var/lib/gs-steward/unreviewed` on aiserver (succeeding cleanly even if only one side's mark was
   set). Clearing `/var/lib/gs-front/closed` is a separate explicit owner step after investigating a
   front-door closure.

## 7. Proposed build increments

Detailed build, verification, and rollback procedures live in [`cells/steward/PLAN.md`](PLAN.md)
(v0.2). Each increment gets one independent review (Claude, using
`.claude/agents/security-architect.md`) and the owner's go before building. All root-route scripts
on aiserver follow the `apply` / `check` / `rollback` pattern
(`aiserver/hardening/gs_interim_harden.sh`).

| # | Increment | Where | Deployed by | Dependencies | Rollback |
|---|---|---|---|---|---|
| S1 | `gs-update`: `installing` + `unreviewed` marks, refusal while set, exit-code table, RPM diff, offline `dnf5 needs-restarting` + deleted-`/usr/` stack check, `last-result.json`, journal-only `log()` and `dnf` output | AMDServer (`amdserver/e8/h1/gs-update`) | Royal chat, in a Titan window | Interface 2 format agreed with watcher; Open Decision 4 | Refuse if `sudoers.d/gsstew` exists; preserve real `unreviewed`; restore pre-S1 `gs-update` |
| S2 | `gsstew`: account (`--home-dir /`), root-owned `authorized_keys`, `25-gsstew.conf` (`PerSourcePenaltyExemptList`, `Match all`), `stfront` `AssertPathExists=!` drop-in, `gsstew-dispatch`, `gs-stop-front`, `gs-svc` (incl. `refused_front_closed` + `refused_dependency`), `/etc/sudoers.d/gsstew` (`visudo -cf` pre-install), `egress.nft` rule 2 (5-min dead-man's switch) | AMDServer | Royal chat, in a quiet Titan window | Open Decision 1 | Refuse `egress.nft` restore if live hash != S2; remove `gsstew` rule before `userdel`; restore stack + `spm-postgres` |
| S3 | `gs-steward` account, 13 per-job keys generated inside it (only `update.pub` installed on AMDServer at S3), interim root-owned code dir, untracked `steward.{local.conf,known_hosts}` + `10-addr.conf`, `gs-steward-update.timer` (installed **disabled**), `update-inflight` + `unreviewed` | aiserver (+ `update.pub` to AMDServer) | Owner (root route) + Royal chat (`update.pub`) | S1, S2; Open Decisions 3, 4, 5 | Stop/disable timer, remove `/usr/local/lib/gs-steward`, `/etc/gstories/steward.*`, `/var/lib/gs-steward`, `gs-steward` |
| S4 | Install remaining 12 action pubkeys on AMDServer; state-file reader (`PathChanged=` + 5-min timer, re-reads, `acted.json`, split locks, stop-at-limit), alerts-open gate wired into `gs-steward-update`, timer armed | aiserver (+ action pubkeys to AMDServer) | Owner (root route) + Royal chat (pubkeys) | Frozen `CONTRACT_state_file.md`, watcher W1–W4, W6 (idle week), W7; Open Decision 2 | `disarm` (disable path/timers) or `rollback` (revert to S3) |

## 8. Open decisions for the owner

1. **Unit allowlists for `gs-stop` and `gs-restart` (Settle #1):**
   Proposed starting list from `amdserver/AGENT.md` (protected units `egress-rules.service`,
   `tailscaled.service`, `sshd.service`, `gs-heat-guard.service`, and — added beyond HANDOFF —
   `gpu-tune.service` are permanently excluded):

   | Unit | Slug | `gs-stop` | `gs-restart` | Notes |
   |---|---|---|---|---|
   | `stfront.service` | `stfront` | Dedicated `gs-stop-front` (writes `/var/lib/gs-front/closed`) | Yes (refused if `/var/lib/gs-front/closed` exists) | Front door |
   | `sillytavern.service` | `sillytavern` | Yes | Yes | Chat frontend |
   | `spm-proxy.service` | `spm-proxy` | Yes | Yes (refused unless `spm-engine` is active) | SPM proxy |
   | `spm-engine.service` | `spm-engine` | Yes | Yes | SPM engine |
   | `llm-chat@hauhau.service` | `llm-chat-hauhau` | Yes | Yes (refused if `heat-trip` exists) | Chat model |
   | `llm-embed.service` | `llm-embed` | Yes | Yes | CPU embeddings |
   | `spm-postgres.service` | — | *Owner choice* | *Owner choice* | User Quadlet under `spm` (uid 986); controlling it from a root wrapper crosses from root into `spm`'s untrusted user D-Bus (`/run/user/986/bus`), and it already has `Restart=on-failure` inside `user@986.service`. **Recommendation:** omit from steward automation and handle Postgres by hand. |

2. **Restart cooldown window (Settle #2):**
   **Recommendation:** **1 restart per unit per 24 hours** (counted solely by `gs-steward`; note
   that a failed first SSH attempt still consumes the 24 h budget, and at the limit the steward
   stops the unit so a broken unit with `Restart=on-failure` does not loop indefinitely). Confirm
   24 h (or pick another window).
3. **Weekly update schedule (Settle #3):**
   **Recommendation:** **Sunday 04:00 local time**, `RandomizedDelaySec=1800` (30 min),
   `Persistent=false` (avoids catching up during peak household hours after a reboot). Confirm day
   and time.
4. **Post-install restarts/reboots (Settle #4):**
   **Recommendation:** The steward **never reboots** AMDServer and **never restarts services** for
   updates; it records `reboot_waiting` and `restart_waiting` (combining offline `dnf5
   needs-restarting -s` with direct deleted-`/usr/` scan on stack units), and the owner decides.
   Confirm.
5. **How the update's package list reaches the owner (Settle #5):**
   - **Option A (Recommended):** `status.json` and ntfy carry only counts (`changed_count`),
     `unreviewed`, `result`, and `reboot_waiting`/`restart_waiting`. The owner reads the NEVRA
     package list via the owner-only `detail` pull (or during the baseline-refresh session). Keeps
     package names completely out of the numbers-only channel and ntfy.
   - **Option B:** Watcher relays sanitized package names in the ntfy message.
   Confirm Option A or B.

## 9. Found on the live box (DNA log)

*None yet — steward not deployed. Record here as S1–S4 run on today's AMDServer:*
- Actual `gs-update` runtime (download + offline install), empirical `dnf5 -C --repo=fedora --repo=updates needs-restarting` (and `-s`) exit codes, and verification of the deleted-`/usr/` stack scan on AMDServer.
- Behavior of each listed unit on `stop` and `restart` (including `spm-proxy` startup duration, `PerSourcePenalties` / `PerSourcePenaltyExemptList` output from `sshd -T`, and 0 `egress` drops / 0 SELinux AVCs).
- Any discrepancies with `amdserver/AGENT.md` or E8 H1/H2.

## 10. Changelog

- **0.3 (2026-12-29):** Applied Claude Opus D6 review (`steward_spec_0.2_review_claude.md`: B1–B3, F1–F10, N1–N7) and Hermes review (`steward_spec_0.2_review_hermes.md`): persistent `/var/lib/gs-front/closed` + `AssertPathExists=!` drop-in on `stfront.service` + `refused_front_closed` (B1); pre-install `/var/lib/gs-update/installing` + `/var/lib/gs-steward/update-inflight` crash-safe marks + non-zero `install_rc` always sets castle `unreviewed` + aligned timeout budgets `3000/3900/4500 s` (B2, Hermes); `spm-proxy` `refused_dependency` check when `spm-engine` inactive (B3); `PerSourcePenaltyExemptList` + gap G6 (F1); containment resilience on `pull_id` resets & corrupt local state + future-timestamp cooldown + state pruning (F2, Hermes); `gs-steward-act` ordering (close → stops → max 1 restart), re-reads before each action/exit, `TimeoutStartSec=360` (F3); journal-only `log()` and `systemd-run` output with SSH-drop check and clean `dnf` rc capture (F4, Hermes); direct deleted-`/usr/` mapping scan for hand-written stack units (F5); stop looping unit at restart limit (F7); complete exit-code table (F9); S1/S2 rollback & pre-install validation guards (F6, F10); `O_NONBLOCK|O_CLOEXEC`, `IPAddressDeny=any` drop-in, S3 `update`-only pubkey install, `NOSETENV:`, literal `%u` check, console-verified host key, E8 bucket-P note (N1–N7); added `ST-C14` and `ST-C15` and froze `timestamp_epoch` (Hermes).
- **0.2 (2026-12-29):** Applied Carbon internal pre-review findings F1–F9 and added companion `cells/steward/PLAN.md`.
- **0.1 (2026-12-29):** Initial draft from `cells/README.md`, `cells/steward/HANDOFF.md`, Plan E rev 0.5, E8 rev 0.12, and Seed 0.8.
