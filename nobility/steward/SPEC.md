# Steward cell spec

Version 0.10 (draft), 2026-12-30. Format and wording rules: [`docs/specs/README.md`](../../docs/specs/README.md)
(adapted to machine-specific cell DNA per [`nobility/README.md`](../README.md)).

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
- Rebooting AMDServer or restarting services after an OS update (Decision 4, approved 2026-12-30).
- Updating the kernel, ROCm, Tailscale, the model engine, SillyTavern, SPM, or any repository
  outside Fedora's `fedora` and `updates` repos (all require the owner's go).
- Taking arbitrary arguments, unit names, commands, or file paths from any caller or state file.
- Checking port 8000 from outside AMDServer after closing the front door (watcher's job, after B1
  step 2 and the owner's grant).
- Deploying code or changing host configuration (royal chat / owner via `gs-run`).

### Pre-wipe discovery phase and accepted interim gaps

The steward starts on today's AMDServer before the 9a wipe (`nobility/README.md`, "When"). Every file
placed on AMDServer or aiserver comes from a reviewed file in this repo and enters E8 H4's rebuild
recipe. Operational findings are recorded in section 9 ("Found on the live box").

Because internal testers use today's AMDServer, closing the front door or stopping a unit affects
live sessions. Build increments S1–S3 are tested in quiet windows the owner picks; S4 (arming the
weekly timer and automated actions) is enabled only after `nobility/CONTRACT_state_file.md` is frozen,
watcher W7 is deployed, and the watcher's idle-counter week (W6) completes.

Accepted pre-wipe gaps (from `nobility/README.md`) and what closes each before go-live:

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
3. E8 controls rev 0.14 ([`docs/plans/drafts/09_plan_E8_controls_v0.1.md`](../../docs/plans/drafts/09_plan_E8_controls_v0.1.md)), H1 (`gs-update` with stdout polling and `RuntimeMaxSec=3000`, egress rules), H2 (bucket P including `25-gsstew.conf` and `20-gsmon.conf`, update drift covering both `unreviewed` and `installing`, front-door closure), and H3.
4. Royal seed 0.8 ([`docs/plans/drafts/nobility_seed.md`](../../docs/plans/drafts/nobility_seed.md)), sections 2a, 2d, 2f step 1(b), and 4.
5. [`nobility/README.md`](../README.md), [`nobility/steward/ANSWERS.md`](ANSWERS.md) (owner decisions and royal E8 sign-off, 2026-12-30), and [`nobility/CONTRACT_state_file.md`](../CONTRACT_state_file.md) (authoritative Steward review in [`docs/audits/contract_state_file_0.7_review_steward.md`](../../docs/audits/contract_state_file_0.7_review_steward.md); pending v0.8 reconciliation and owner freeze as v1.0).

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
| Compromised service account on AMDServer (`st`, `spm`, `llm`, `stfront`) | Service data, chats, logs | Fill disk to block containment mark write; inject hostile text via `dnf`/systemd/logs into steward's SSH stdout; tamper with service units | ST-R7 (stop always runs even if mark write fails), ST-R9, ST-R10, ST-R17 |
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
    tailnet at 9b changes only `steward.local.conf` and the two systemd `10-addr.conf` drop-ins.
- **ST-R3 (Key generation and isolation):** The steward's SSH keys (Ed25519, one distinct keypair
  per job token in ST-R6) MUST be generated inside `gs-steward` (via the owner's root route until
  `gs-run` exists) in `/var/lib/gs-steward/keys/` (`gs-steward:gs-steward 0700`, private keys
  `0600`). Only the public halves leave. `osmon` MUST have zero read, list, or write access to
  `/var/lib/gs-steward/` or any of its subdirectories, sockets, logs, or state files. Only the
  `update` public key is installed onto AMDServer at S3; the remaining 12 action keys are installed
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
    `AllowAgentForwarding no`, `X11Forwarding no`, `PermitTTY no`, `PermitUserRC no`,
    `ClientAliveInterval 30`, and `ClientAliveCountMax 3` (so AMDServer detects silent network loss
    during `gs-update`), and MUST end with `Match all` so the `Match` block cannot bleed into
    subsequent drop-ins.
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

  Fixed capability table (13 keys under owner-approved Decision 1; slugs use `[a-z0-9-]` only,
  avoiding `@` in tokens, filenames, and `sudoers`, and using Contract's model-agnostic `llm-chat`
  slug):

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
  | `stop-llm-chat` | `id_ed25519_stop-llm-chat` | `/usr/local/sbin/gs-svc stop llm-chat` | all loaded `llm-chat@*.service` |
  | `restart-llm-chat` | `id_ed25519_restart-llm-chat` | `/usr/local/sbin/gs-svc restart llm-chat` | single enabled `llm-chat@*.service` |
  | `stop-llm-embed` | `id_ed25519_stop-llm-embed` | `/usr/local/sbin/gs-svc stop llm-embed` | `llm-embed.service` |
  | `restart-llm-embed` | `id_ed25519_restart-llm-embed` | `/usr/local/sbin/gs-svc restart llm-embed` | `llm-embed.service` |

- **ST-R7 (Exact `sudoers.d` rules, persistent front-door closure, wrapper guards, and exit codes):**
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
    - `/usr/local/sbin/gs-stop-front` MUST verify `$# -eq 0` (else exit `64`,
      `gs-stop-front result=refused_args`). If `/var/lib/gs-front/closed` already exists, it MUST
      leave the existing mark untouched (preserving original closure time) and treat the mark as
      `mark=ok`. Otherwise, it MUST attempt to atomically write `/var/lib/gs-front/closed`
      (`root:root 0644`, dir `/var/lib/gs-front` `0755`, UTC epoch timestamp). **A failed mark write
      MUST NOT prevent the stop**: `gs-stop-front` MUST capture `mark=ok` or `mark=failed` without
      aborting, ALWAYS attempt `systemctl stop -- stfront.service`, query
      `systemctl is-active -- stfront.service`, map the output through a strict hardcoded `case`
      (`active|inactive|failed|activating|deactivating`, else `unknown`), and emit
      `gs-stop-front state=<word> mark=<ok|failed>`.
  - `/usr/local/sbin/gs-svc` MUST verify `$# -eq 2`, validate `$1` in `{stop, restart}` and `$2`
    against the hardcoded slug map (explicitly refusing `stfront` on `stop` so front-door closure
    uses `gs-stop-front` alone, and refusing `egress-rules`, `tailscaled`, `sshd`, `gpu-tune`,
    `gs-heat-guard`, and any unknown name with exit `64`).
  - **Dynamic `llm-chat` profile resolution (Owner N1, Contract §1.3):**
    - `stop llm-chat`: enumerate every loaded `llm-chat@*.service` via
      `systemctl list-units --type=service --all --no-legend --plain 'llm-chat@*.service'`
      (matching `gs-heat-guard`), stop each, and verify every loaded `llm-chat@*.service` is
      `inactive` or `failed` (if zero loaded, report `result=ok state=inactive`, exit `0`).
    - `restart llm-chat`: after checking `/var/lib/gsmon/heat-trip`, enumerate enabled
      `llm-chat@*.service` instances via
      `systemctl list-unit-files --type=service --state=enabled --no-legend --plain 'llm-chat@*.service'`
      (validating each name strictly against `^llm-chat@[A-Za-z0-9._-]+\.service$`). If the count
      is **not exactly 1**, refuse with exit `83`
      (`gs-svc action=restart unit=llm-chat result=failed state=unknown`, logging the reason to the
      journal — never guessing `hauhau`). Otherwise target that single enabled unit.
  - Before `restart`, `gs-svc` MUST enforce unit-specific guards without invoking `systemctl`:
    - `restart stfront`: if `/var/lib/gs-front/closed` exists (`-e` or `-L`), refuse (`78`,
      `refused_front_closed`).
    - `restart llm-chat`: if `/var/lib/gsmon/heat-trip` exists (`-e` or `-L`), refuse (`77`,
      `refused_heat_trip`).
    - `restart spm-proxy`: if `spm-engine.service` is NOT `active`, refuse (`79`,
      `refused_dependency`).
  - On allowed `restart`, `gs-svc` MUST run `systemctl reset-failed -- "$UNIT" >/dev/null 2>&1 ||
    true` before `systemctl restart -- "$UNIT"`. `gs-svc` maps `systemctl is-active -- "$UNIT"`
    through the same fixed state words (`active|inactive|failed|activating|deactivating`, else
    `unknown`), reporting `result=ok` (exit `0`) ONLY when `state=active` after `restart` or
    `state` in `{inactive, failed}` after `stop` (otherwise `result=failed`, exit `83`).
  - **Deterministic exit-code table for `gs-stop-front` and `gs-svc`:**

    | Wrapper | Stdout line (`<= 256 B`) | Exit code |
    |---|---|---|
    | `gs-stop-front` | `gs-stop-front state=<inactive\|failed> mark=ok` | `0` |
    | `gs-stop-front` | `gs-stop-front result=refused_args` | `64` |
    | `gs-stop-front` | `gs-stop-front state=<inactive\|failed> mark=failed` | `81` |
    | `gs-stop-front` | `gs-stop-front state=<active\|activating\|deactivating\|unknown> mark=<ok\|failed>` | `82` |
    | `gs-svc` | `gs-svc action=<stop\|restart> unit=<slug> result=ok state=<word>` | `0` |
    | `gs-svc` | `gs-svc result=refused_args` or `gs-svc result=refused_unit` | `64` |
    | `gs-svc` | `gs-svc action=restart unit=llm-chat result=refused_heat_trip` | `77` |
    | `gs-svc` | `gs-svc action=restart unit=stfront result=refused_front_closed` | `78` |
    | `gs-svc` | `gs-svc action=restart unit=spm-proxy result=refused_dependency` | `79` |
    | `gs-svc` | `gs-svc action=<stop\|restart> unit=<slug> result=failed state=<word>` | `83` |

  - **Mark-immutability rule:** No `gsstew` wrapper MAY remove or overwrite an existing
    `/var/lib/gs-update/unreviewed`, `/var/lib/gs-front/closed`, or H2's baselines. Only
    `gs-update` MAY create `/var/lib/gs-update/installing`, and it MAY remove ONLY the
    `installing` mark that its own run created (never a pre-existing `installing` mark left by an
    interrupted prior run).
- **ST-R8 (AMDServer egress block and bucket P):**
  - `table inet egress` rule 2 MUST block `gsstew` from all outbound and loopback traffic
    (`meta skuid "gsstew" counter drop`; jumping to `drop_other` once watcher W6 splits the drop
    counters).
  - `/etc/ssh/authorized_keys/gsstew`, `/etc/ssh/sshd_config.d/25-gsstew.conf` *(bucket P per E8
    rev 0.13, `ANSWERS.md`)*, `/etc/sudoers.d/gsstew`,
    `/etc/systemd/system/stfront.service.d/20-gs-front-closed.conf`,
    `/usr/local/bin/gsstew-dispatch`, `/usr/local/sbin/gs-update`, `/usr/local/sbin/gs-stop-front`,
    and `/usr/local/sbin/gs-svc` MUST all sit in H2's bucket P (project-only; any unexpected change
    is a host-level trigger even during an update week).

### C. `gs-update` castle-side guards and output (S1)

- **ST-R9 (Crash-safe `installing` / `unreviewed` marks, SSH-drop polling, and refusal):**
  - `gs-update` MUST set `export LC_ALL=C PATH=/usr/sbin:/usr/bin`, preserve
    `--setopt=install_weak_deps=False` (with `/etc/dnf/libdnf5.conf.d/50-gs-exclude.conf`
    unchanged), and accept only `""` (default `run`) or `"download"` (manual test mode; `gsstew` is
    restricted to `""` by `sudoers`). Invalid arguments print `REFUSED_ARGS` and exit `64`.
  - `gs-update` MUST enforce mode `0600` on `/run/gs-update.lock`: set `umask 077` before opening
    fd 9 AND run `chmod 0600 /run/gs-update.lock` immediately after opening fd 9 and before
    `flock -n 9` (hardening even a pre-existing `0644` lock; if locked, print `REFUSED_LOCKED` and
    exit `75` without touching `last-run.json`, `running`, `installing`, or `unreviewed`).
  - Immediately after acquiring the lock, remove any stale `/run/gs-update.running` left by a
    killed prior run (since the lock is held, no run is active). Next, check with `lstat` (`-e` or
    `-L`) whether `/var/lib/gs-update/unreviewed` OR `/var/lib/gs-update/installing` exists (before
    checking `egress-rules`). If either exists, leave `unreviewed`, `installing`, and
    `last-run.json` untouched (preserving any prior package list and letting Interface 3 warn on an
    interrupted install), log to the journal, print `REFUSED_UNREVIEWED`, and exit `76`.
  - Next, verify `egress-rules.service` is active (and `table inet egress` present); if not, record
    `refused_egress_inactive` in `last-run.json`, print `REFUSED_EGRESS_INACTIVE`, and exit `77`.
  - After startup checks pass, atomically write `/run/gs-update.running` (`root:root 0644`,
    `{"version":1,"run_id":"<UTC>","started_at":"<UTC>"}`) and register its removal in the `EXIT`
    trap (making an in-progress run visible in `status.json`).
  - **Download unit and SSH-drop detection (E8 rev 0.13):** `gs-update` MUST keep its
    `EXIT`/`INT`/`TERM`/`HUP` traps that kill `gs-update-dl.service` (`SIGKILL`).
    `gs-update-dl.service` runs with `RuntimeMaxSec=3000` (50 min), `StandardOutput=journal`, and
    `StandardError=journal` (NO `| logger` pipeline so `wait "$!"` returns `systemd-run`'s exact
    exit code directly). Because OpenSSH without a PTY delivers no `SIGHUP` on disconnect, while
    `gs-update-dl.service` runs in the background, `gs-update` MUST poll stdout (fd 1) every 5
    seconds for `POLLERR` or `POLLHUP` (and repeat once more immediately before starting the
    offline install). On `POLLERR` or `POLLHUP`, it MUST kill `gs-update-dl.service` (`SIGKILL`),
    wait for `update_cg` to empty, log to the journal, record `failed_download` in `last-run.json`,
    print `FAILED_DOWNLOAD`, and exit `78` without installing anything.
  - Immediately BEFORE `dnf upgrade -y --cacheonly`, `gs-update` MUST atomically write
    `/var/lib/gs-update/installing` (`root:root 0644`,
    `{"version":1,"run_id":"<UTC>","started_at":"<UTC>"}`) and snapshot installed RPMs
    (`rpm -qa --qf '%{NEVRA}\n' | LC_ALL=C sort`). *(E8 rev 0.14 relaxes bucket-U update drift for
    both `unreviewed` and `installing`.)*
  - Offline `dnf upgrade -y --cacheonly` output MUST be routed to the journal while capturing
    `dnf`'s own exit code (`install_rc`) independently of `logger` and without `set -e` aborting,
    followed immediately by the post-install RPM snapshot.
  - `packages_count` is the count of distinct `NAME.ARCH` packages added, upgraded, or removed:
    1. `packages_count == 0` and `install_rc == 0`: `ok_none` (`OK_NONE`, exit `0`); do NOT create
       `unreviewed`.
    2. `packages_count > 0` and `install_rc == 0`: atomically write `/var/lib/gs-update/unreviewed`
       (Contract §2.2 JSON schema, max `65536 B`, sorted NEVRAs capped at 500 entries) BEFORE
       `needs-restarting`; `ok_installed` (`OK_INSTALLED`, exit `0`).
    3. `install_rc != 0` (whether `packages_count > 0` or `0`, because RPM scriptlets may have run
       before failing): atomically write `/var/lib/gs-update/unreviewed` BEFORE `needs-restarting`;
       `failed_install` (`FAILED_INSTALL`, exit `80`).
  - `/var/lib/gs-update/installing` (created by this run) MUST be removed ONLY AFTER
    `/var/lib/gs-update/unreviewed` (if written) and `/var/lib/gs-update/last-run.json` are synced
    and renamed on disk, followed immediately by removing `/run/gs-update.running` so refreshed
    status does not report an active run.
  - **Post-install hash sync (Contract §2.2):** After removing `/run/gs-update.running` on
    `ok_installed` or `failed_install`, for each of `gsmon-hash.service` and `gsmon-status.service`
    **independently**, if the unit exists (`systemctl cat <unit> >/dev/null 2>&1`), run
    `timeout 120 systemctl restart <unit> >/dev/null 2>&1 || log "<unit> refresh failed"` (never
    chaining with `&&` or aborting under `set -e`, so a missing or failing `gsmon-hash` never
    skips `gsmon-status`, never hangs holding the lock, and never suppresses the final stdout
    status word).
  - On `failed_download` or `failed_cg_not_empty` (before offline install starts), nothing is
    installed and neither `installing` nor `unreviewed` is created.
- **ST-R10 (Numbers-only stdout, exit-code table, offline `needs-restarting` + stack check, and Interface 2):**
  - `gs-update`'s `log()` helper MUST write strictly to the journal (`logger -t gs-update -- "$*"`)
    with NO `echo` to stdout; stdout is reserved solely for a single uppercase status word
    (`<= 64 B`, Contract §2.5).
  - **Deterministic stdout word and exit-code table (`gs-update`):**

    | Stdout word | `last-run.json` `result` | Exit code | Writes `last-run.json` | Castle `unreviewed` | Aiserver `unreviewed` (ST-R12) |
    |---|---|---|---|---|---|
    | `OK_INSTALLED` | `ok_installed` | `0` | Yes | Yes | Yes |
    | `OK_NONE` | `ok_none` | `0` | Yes | No | No |
    | `DOWNLOAD_ONLY_OK` | — | `0` | No | No | Yes (unexpected for `gsstew`) |
    | `REFUSED_ARGS` | — | `64` | No | No | Yes (unexpected) |
    | `REFUSED_LOCKED` | — | `75` | No | No | No |
    | `REFUSED_UNREVIEWED` | — | `76` | No | Kept | Yes (sync) |
    | `REFUSED_EGRESS_INACTIVE` | `refused_egress_inactive` | `77` | Yes | No | No |
    | `FAILED_DOWNLOAD` | `failed_download` | `78` | Yes | No | No |
    | `FAILED_CG_NOT_EMPTY` | `failed_cg_not_empty` | `79` | Yes | No | No |
    | `FAILED_INSTALL` | `failed_install` | `80` | Yes | Yes | Yes |

  - **Post-install `needs_reboot`, `services_waiting_count`, and `reboot_or_restart_waiting`:**
    - Run strictly offline with `-C --repo=fedora --repo=updates` (zero network/DNS packets, no
      false `drop_other` trigger), guarding exit codes under `set -e` and logging raw `rc` to the
      journal:
      - `dnf -C --repo=fedora --repo=updates needs-restarting`: `rc == 0` → `needs_reboot=false`;
        non-zero → `needs_reboot=true`.
      - `dnf -C --repo=fedora --repo=updates needs-restarting -s` (RPM-owned system services): count
        non-empty output lines (and treat non-zero `rc` with empty output as `>= 1`).
    - Because `dnf5 needs-restarting -s` only checks services whose unit files belong to an RPM
      (missing hand-written units in `/etc/systemd/system/`), `gs-update` MUST ALSO scan the
      running processes in the cgroups of the active stack units (`stfront`, `sillytavern`,
      `spm-proxy`, `spm-engine`, the `llm-chat@*` instance in
      `{"active", "activating", "reloading", "deactivating"}` — ranking `active` first, then
      lexicographically — or else the single enabled `llm-chat@*` instance per Contract §1.3/§2.3,
      and `llm-embed`) via `/proc/<pid>/maps` for any `(deleted)` mapping under `/usr/`, adding the
      count of affected stack units to `services_waiting_count` (never emitting paths or process
      names). Scan limits (Contract §2.3, N3): take PIDs strictly from each unit's `cgroup.procs`
      (never process names), count only lines whose path starts with `/usr/` and ends with
      ` (deleted)`, and enforce per-file byte and total wall-clock time caps. Set
      `reboot_or_restart_waiting = needs_reboot || (services_waiting_count > 0)`.
  - While holding `/run/gs-update.lock`, `gs-update` MUST atomically write
    `/var/lib/gs-update/last-run.json` (`root:root 0644`, Contract §2.3 schema) for the table rows
    marked `Yes` above.
  - `gs-update` MUST NOT reboot AMDServer or restart services automatically (Decision 4, approved
    2026-12-30).

### D. Weekly update gating on aiserver (S3, S4)

- **ST-R11 (Independent weekly timer):** The weekly update MUST be triggered ONLY by `gs-steward`'s
  own systemd timer (`gs-steward-update.timer`), never by a word in the watcher's state file.
  Until S4 is deployed and armed, `gs-steward-update.timer` MUST remain disabled and stopped.
- **ST-R12 (Crash-safe `update-inflight`, dual `unreviewed` marks, and alerts-open gate):**
  - Before invoking `gs-update` over SSH, `gs-steward` MUST acquire `/var/lib/gs-steward/update.lock`.
  - If `/var/lib/gs-steward/update-inflight` exists (`-e` or `-L`, leftover from a crash, reboot,
    or timeout kill), `gs-steward` MUST immediately promote it to `/var/lib/gs-steward/unreviewed`
    (unless `unreviewed` already exists, in which case only remove `update-inflight`), remove
    `update-inflight`, log `promoted_inflight_to_unreviewed`, and exit without connecting.
  - `gs-steward` MUST then verify all of:
    1. Local unreviewed mark `/var/lib/gs-steward/unreviewed` does NOT exist (`-e` / `-L`).
    2. Watcher state file passes all ST-R13 checks (present, safe permissions, schema-valid, fresh).
    3. State file explicitly reports `update_gate == "clear"`, `unreviewed_on_castle == false`, and
       `front_door == "normal"`.
  - If any check fails, `gs-steward` MUST NOT connect to AMDServer and MUST log a fixed-word skip
    reason to its local log/journal.
  - Immediately BEFORE invoking `ssh`, `gs-steward` MUST atomically write
    `/var/lib/gs-steward/update-inflight` (`gs-steward:gs-steward 0600`).
  - After invoking `ssh` (with subprocess timeout `3900 s`, strictly below unit `TimeoutStartSec=4500`),
    `gs-steward` MUST read at most 256 bytes of stdout and verify BOTH the strict ST-R10 grammar AND
    that the exit code matches the ST-R10 table for the reported stdout word.
  - `gs-steward` MUST atomically write `/var/lib/gs-steward/unreviewed` per the ST-R10 table — AND
    on ANY exit-code/result mismatch, malformed/oversized stdout, timeout, or SSH disconnect
    (fail-closed). Only AFTER `unreviewed` is safely on disk (or a clean non-marking outcome from
    the table is verified) MAY `gs-steward` remove `/var/lib/gs-steward/update-inflight`.
  - `gs-steward`'s code MUST NOT include any path that removes `/var/lib/gs-steward/unreviewed`.
    Only the owner's baseline refresh (Interface 3) clears both marks.

### E. State file consumption, front door, and unit actions (S4)

- **ST-R13 (Fail-closed state file validation):** The watcher-to-steward state file MUST live in a
  dedicated neutral `setgid` directory outside `/var/lib/gs-watch/` (Contract §1.1):
  `/var/lib/gs-cells/watcher-state/state.json` (parent `/var/lib/gs-cells/` `root:root 0755`;
  `/var/lib/gs-cells/watcher-state/` `gs-watch:gs-steward 2750` so files created by `gs-watch`
  inherit group `gs-steward` without `CAP_CHOWN`; file `gs-watch:gs-steward 0640`). Whenever
  `gs-steward` reads it, it MUST:
  - open it with `O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC` (refusing symlinks and preventing
    a FIFO hang);
  - verify via `fstat(fd)` that it is a regular file (`S_ISREG`), `st_nlink == 1`, `uid == gs-watch`,
    `gid == gs-steward`, and `(st_mode & 0o7777) == 0o640` (exact Contract §1.1 / S6 predicate);
  - read at most `4097` bytes from `fd` and reject if `size == 0` or `size > 4096`;
  - parse strictly against the frozen JSON schema (rejecting unknown keys, wrong types,
    non-allowlisted words, paths, free text, and `"stfront": "stop"`);
  - verify freshness and cross-field invariants (Contract §1.3, N4): `generated_at` (and
    `source_status_at` when non-null) MUST match the exact zero-padded UTC regex
    `^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$` before parsing to integer UTC epoch
    seconds (rejecting unpadded values Python's `strptime` would otherwise accept). `generated_at`
    MUST be within `2400 s` (40 min) of current UTC time and not more than `60 s` in the future.
    Cross-field invariants on `source_status_at` (reject any violation):
    - `source_status_at` is non-null **iff** `boot_id` is non-null;
    - when non-null, `source_status_at <= generated_at + 60`;
    - when `null`, `update_gate == "blocked"`, `unreviewed_on_castle == true`, and `unit_actions`
      contains zero `"restart"` entries.
    All timestamp ordering comparisons MUST use parsed integer epoch seconds.
    *(Containment defense in depth, Contract §1.3 R3 Note 5: when `source_status_at` is non-null
    and all schema/cross-field checks pass, a file combining `front_door == "close"` with a
    `"restart"` entry in `unit_actions` is accepted for containment — `ST-R14`/`ST-R16` honour
    `front_door == "close"` and any `"stop"` entries while ignoring `"restart"` entries rather than
    dropping the close.)*
  - On ANY failure (missing, unreadable, bad owner/group/mode/nlink, oversized, malformed, schema
    or cross-field error, or stale): **fail closed** — perform NO update, NO front-door close, NO
    unit stop, and NO unit restart, and log a fixed-word refusal.
- **ST-R14 (Host-level trigger precedence and resilient front-door closure):**
  - If the validated state file has `front_door == "close"` (host-level trigger), `gs-steward` MUST
    immediately invoke `gs-stop-front` using `id_ed25519_stop-front`.
  - A closure is counted as confirmed ONLY when `gs-stop-front` returns exit `0` AND stdout matches
    `gs-stop-front state=<inactive|failed> mark=ok` (ST-R7 table). Any other exit code, `mark=failed`,
    active state, or grammar/exit-code mismatch is treated as unconfirmed and retried on the next
    5-minute tick.
  - While `front_door == "close"` is active, `gs-steward` MUST NOT restart `stfront.service`
    or any other unit, and MUST NOT run `gs-update` — **but MUST still execute any requested or
    at-limit unit `stop` actions** (ST-R16).
  - **Containment resilience:** Using `generated_at` as the pull identifier, `gs-steward` MUST
    invoke `gs-stop-front` once for every **different** `generated_at` (`!= last_closed_pull`)
    while `front_door == "close"` AND on every `"normal"` → `"close"` transition, retrying on
    5-minute ticks if unconfirmed. Corrupt or unreadable `acted.json` / `restarts.json` MUST NEVER
    block `gs-stop-front` or `gs-svc stop`.
- **ST-R15 (Per-unit stop, restart cooldown, budget refund on refusal, and stop-at-limit):**
  - For each unit slug with `unit_actions[slug] == "stop"`: invoke `stop-<slug>` once for every
    different `generated_at` (or on transition to `"stop"`), retrying on 5-minute ticks if
    unconfirmed (stdout/exit-code mismatch or `state` not `inactive`/`failed`). Corrupt local
    state NEVER blocks `stop`.
  - For each unit slug with `unit_actions[slug] == "restart"`:
    - If `acted.json` or `restarts.json` is unreadable or corrupt JSON: **block all restarts**
      (fail-closed) and log `local_state_corrupt`.
    - Require strictly newer `generated_at` (`generated_at > last_restarted_pull[unit]`) so
      5-minute fallback ticks never replay the same pull.
    - Check `gs-steward`'s own `/var/lib/gs-steward/restarts.json` (`gs-steward:gs-steward 0600`)
      and MUST NEVER trust any restart count from the watcher. Any stored restart timestamp in the
      future (`ts > now`) counts as inside the cooldown window. Entries older than the cooldown
      window (`86400 s`) are pruned on write.
    - **Limit:** at most **1 restart per unit per 24 hours** (`86400 s`, owner-approved Decision 2).
      Note: restarting `spm-engine` cascades a systemd restart of `spm-proxy`, which does NOT count
      against `spm-proxy`'s own budget.
    - **Dependency suppression (Contract §1.3, N-f/N5):** Because `spm-proxy.service` declares
      `Requires=spm-engine.service`, `gs-steward` MUST suppress (skip without invoking SSH and
      without consuming `spm-proxy`'s 24 h budget) any `spm-proxy` restart while
      `unit_actions["spm-engine"] == "stop"` OR while `spm-engine` is currently at its 24 h restart
      limit in `restarts.json`.
    - Record `generated_at` in `acted.json` FIRST, then record the restart timestamp in
      `restarts.json` atomically *before* invoking SSH (so a crash or timeout cannot bypass the
      limit or leave `restarts.json` updated without `acted.json`).
    - **Refusal budget refund:** If `gs-svc` returns a schema-valid refusal with its exact matching
      exit code (`77` `refused_heat_trip`, `78` `refused_front_closed`, or `79`
      `refused_dependency`), `gs-steward` MUST remove that unit's newly written timestamp from
      `restarts.json` (refunding the 24 h budget since no restart occurred) while keeping
      `generated_at` in `acted.json`. Timeouts, SSH disconnects, `83` (`result=failed`), and
      grammar/exit-code mismatches keep the budget consumed and are NEVER retried.
    - **At the limit (preventing endless crash loops without stopping a healthy restart):** If the
      unit is already at its limit within the cooldown window, `gs-steward` MUST NOT restart it.
      Before invoking `stop-<slug>` (except `stfront`, which uses `gs-stop-front` only on host
      triggers), `gs-steward` MUST verify BOTH `generated_at > last_restarted_pull[unit]` AND
      `source_status_at` is non-null and strictly more than `180 s` after the stored restart
      timestamp (`source_status_at > restarts[unit] + 180`, exceeding the `150 s` restart timeout so
      a slow-starting unit still `activating` is never stopped). Otherwise, `gs-steward` MUST take
      no action and log `awaiting_fresh_status` (preventing a 5-min fallback tick, a watcher
      rewrite without a new status pull, or a backward clock step from stopping a unit that was
      just restarted cleanly). Once both conditions hold, `gs-steward` MUST log
      `restart_limit_reached` and invoke `stop-<slug>` (once per **different** `generated_at`) so a
      broken unit with `Restart=on-failure` stays stopped until the owner intervenes (seed 2d).
      Because at-limit stops are stops, they STILL run during `close` and while `update.lock` is
      held.
- **ST-R16 (Serialization, action ordering, re-reads, and split locks):**
  - `gs-steward-act.service` MUST be triggered by `gs-steward-act.path` (`PathChanged=` on
    `/var/lib/gs-cells/watcher-state/state.json`) with a 5-minute fallback timer
    (`gs-steward-act.timer`).
  - `gs-steward` MUST use two separate lockfiles in `/var/lib/gs-steward/`: `act.lock` (serializes
    `gs-steward-act`) and `update.lock` (serializes `gs-steward-update`).
  - **Ordering and re-read:** Each `gs-steward-act` run executes in strict priority order:
    1. `gs-stop-front` if `front_door == "close"`;
    2. All requested **and at-limit** unit `stop` actions (run even when `close` is active, even if
       `gs-stop-front` failed, and even while `update.lock` is held);
    3. If `front_door == "normal"` and `update.lock` is not held: at most **one** eligible
       (under-limit) unit `restart` per run, evaluated in deterministic dependency order
       (`spm-engine` strictly before `spm-proxy`, then `sillytavern`, `stfront`, `llm-chat`,
       `llm-embed`).
    `gs-steward-act` MUST re-read and re-validate `/var/lib/gs-cells/watcher-state/state.json`
    before each action AND once more right before exiting, so a `close` written while a slow
    restart was in flight executes immediately rather than waiting for the 5-minute fallback timer.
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
    - `gs-steward-act.service`: `TimeoutStartSec=600`; per-SSH subprocess timeout `60 s` for
      `stop-front`/`stop`, `150 s` for `restart` (worst-case sum: 1 `stop-front` `60 s` + 5 unit
      stops `300 s` + 1 slow restart `150 s` + final re-read `close` `60 s` = `570 s` < `600 s`).
    - `gs-steward-update.service`: `TimeoutStartSec=4500`; per-SSH subprocess timeout `3900 s`
      (above `gs-update-dl.service`'s `RuntimeMaxSec=3000` + offline install + checks, and strictly
      below `4500 s` so `steward.py` can finalize `update-inflight` → `unreviewed` cleanly).
  - `gs-steward` MUST cap and schema-check all stdout from AMDServer (<= 256 bytes, fixed-word
    grammar + matching exit code from ST-R7/ST-R10) and discard stderr (counting bytes only), never
    logging raw text from AMDServer.
- **ST-R18 (systemd unit hardening on aiserver):** `gs-steward`'s systemd services MUST run with
  `User=gs-steward`, `Group=gs-steward`, `NoNewPrivileges=yes`, `PrivateTmp=yes`,
  `PrivateDevices=yes`, `ProtectSystem=strict`, `ProtectHome=yes`, `ProtectKernelTunables=yes`,
  `ProtectKernelModules=yes`, `ProtectControlGroups=yes`, `RestrictNamespaces=yes`,
  `RestrictSUIDSGID=yes`, `ReadWritePaths=/var/lib/gs-steward`, `CapabilityBoundingSet=`,
  `AmbientCapabilities=`, `LockPersonality=yes`, `MemoryDenyWriteExecute=yes`, `UMask=0077`,
  `RestrictAddressFamilies=AF_INET AF_UNIX`, and untracked drop-ins at both
  `/etc/systemd/system/gs-steward-update.service.d/10-addr.conf` and
  `/etc/systemd/system/gs-steward-act.service.d/10-addr.conf` setting `IPAddressDeny=any` and
  `IPAddressAllow=<AMDServer-IPv4>/32` (defense in depth before B1 step 2; no unprefixed
  `ReadOnlyPaths=`).

## 5. Checks

Every increment is verified against the checks below and recorded in an expression record
([`docs/specs/templates/expression_record.md`](../../docs/specs/templates/expression_record.md)).

| Check | Proves | What must be observed |
|---|---|---|
| ST-C1 | ST-R5, ST-R6 | `sshd -T -C user=gsstew,addr=<aiserver>` shows `authorizedkeysfile /etc/ssh/authorized_keys/%u`, `disableforwarding yes`, `allowtcpforwarding no`, `permitty no`, `permituserrc no`, `clientaliveinterval 30`, `clientalivecountmax 3`, and `persourcepenaltyexemptlist <aiserver>/32`. Connecting as `gsstew` from any other address is refused. Admin login from a new Titan session still succeeds (`AllowUsers` accumulation verified). `25-gsstew.conf` ends with `Match all`. |
| ST-C2 | ST-R5, ST-R6 | Using a `gsstew` key with extra SSH command arguments (`ssh ... 'id'`), a shell request (`-t`), agent forwarding (`-A`), or port forwarding (`-L`/`-R`) produces no shell, no forward, ignores `SSH_ORIGINAL_COMMAND`, and logs 0 SELinux AVCs. |
| ST-C3 | ST-R7 | `visudo -cf` passes on a temp copy before install; `sudo -l -U gsstew` lists ONLY the exact `(root) NOPASSWD: NOSETENV:` root-owned wrappers (`gs-update ""`, `gs-stop-front ""`, and exact `gs-svc <stop\|restart> <slug>` lines); no wildcards, no bare zero-arg entries, no `systemctl`, no shell. |
| ST-C4 | ST-R7 | Calling `/usr/local/sbin/gs-svc` directly (as root in a test) with `egress-rules`, `tailscaled`, `sshd`, `gpu-tune`, `gs-heat-guard`, `stop stfront`, or an unknown/traversal name exits `64` (`result=refused_unit`) without touching any unit. For `restart llm-chat`, when 0 or >1 `llm-chat@*.service` profiles are enabled, `gs-svc` refuses with exit `83` (`state=unknown`) without guessing `hauhau`. |
| ST-C5 | ST-R7 | With a test `/var/lib/gsmon/heat-trip` file present, `gs-svc restart llm-chat` exits `77` (`result=refused_heat_trip`) without invoking `systemctl`, leaving the unit stopped. |
| ST-C6 | ST-R8 | `nft list table inet egress` contains `gsstew` in rule 2 (drop; `drop_other` after W6). A test outbound/loopback connection as `gsstew` fails and increments the drop counter; normal `gsstew` wrapper runs increment 0 drops and 0 AVCs. |
| ST-C7 | ST-R9, ST-R10 | `gs-update`: (a) `/run/gs-update.lock` created `0600` and a pre-existing `0644` lock is tightened to `0600`, and any stale `/run/gs-update.running` is cleared after acquiring the lock; (b) with `unreviewed` or `installing` (file or symlink) exits `76` (`REFUSED_UNREVIEWED`) without touching `unreviewed`, `installing`, or `last-run.json`; (c) concurrent run exits `75` (`REFUSED_LOCKED`) without touching `last-run.json`; (d) `download` mode exits `0` (`DOWNLOAD_ONLY_OK`), leaves `last-run.json` untouched, creates no `unreviewed`; (e) `egress-rules` stopped exits `77` (`REFUSED_EGRESS_INACTIVE`); (f) SSH drop mid-download (both with a terminal `ssh -t` and without a terminal) kills `gs-update-dl.service` and installs nothing (exit `78`, `FAILED_DOWNLOAD`); (g) forced download failure exits `78` and installs nothing; (h) 0-package run exits `0` (`OK_NONE`, no `unreviewed`, `running` cleaned up); (i) package install writes `running` + `installing` → `unreviewed` + `last-run.json` → removes `installing` + `running` → independently runs `timeout 120 systemctl restart` on `gsmon-hash` and `gsmon-status` if present (tested with neither present, only `gsmon-status` present, and `gsmon-hash` failing), logs raw `dnf` to journal only, emits only single uppercase word (`<= 64 B`) on stdout, causes **0 `drop_other` drops** during offline `needs-restarting`, and a known-positive deleted-`/usr/` mapping increments `services_waiting_count` and sets `reboot_or_restart_waiting=true`. |
| ST-C8 | ST-R7, ST-R12 | No `gsstew` wrapper and no `gs-steward` code path can remove or overwrite an existing `/var/lib/gs-update/unreviewed`, pre-existing `/var/lib/gs-update/installing`, `/var/lib/gs-front/closed`, or `/var/lib/gs-steward/unreviewed`. |
| ST-C9 | ST-R1–R4 | On aiserver, `osmon` cannot list or read `/var/lib/gs-steward/`, its keys, or `/etc/gstories/steward.*`, and cannot write `/usr/local/lib/gs-steward/` or `/var/lib/gs-cells/watcher-state/`. `gs-steward` cannot read ntfy's config/tokens or `/var/lib/gs-watch/`. |
| ST-C10 | ST-R11–R13 | Missing, symlinked, FIFO, wrong-owner, wrong-group (`gid != gs-steward`), non-`0640` mode (`0660`, `0644`, `0600`), `st_nlink > 1`, oversized (`> 4096 B`), malformed, schema-invalid (`"stfront": "stop"`), N4 `source_status_at` cross-field violations (`source_status_at`/`boot_id` null mismatch, `source_status_at > generated_at + 60`, or `source_status_at == null` with `update_gate == "clear"` / `unreviewed_on_castle == false` / any `"restart"`), future (`> +60 s`), or stale (`> 2400 s`) state files block BOTH `gs-update` and all unit/front-door actions (verified against the frozen v1.0 golden `state.json` examples). `update_gate != "clear"`, `unreviewed_on_castle == true`, leftover `update-inflight`, or either `unreviewed` mark alone blocks `gs-update`. |
| ST-C11 | ST-R7, ST-R14, ST-R16 | `front_door == "close"` writes `/var/lib/gs-front/closed` (`mark=ok`, exit `0`), stops `stfront.service` (`inactive` or `failed` accepted), **still runs requested and at-limit unit `stop` actions**, skips restarts and updates, and survives **one real reboot** while closed (proven in a quiet window). A simulated failed mark write (`mark=failed`, exit `81`) STILL stops `stfront.service` and retries on the next tick. Direct `gs-svc restart stfront` exits `78` (`refused_front_closed`). A `close` arriving mid-restart is caught by the re-read before exit; corrupt `acted.json` never blocks `close`; a different `generated_at` still executes `close`. |
| ST-C12 | ST-R7, ST-R15, ST-R16 | Restart of a listed unit (`generated_at: T1`) runs once, records `acted.json` then `restarts.json`, and makes **0 stop calls** on 5-min ticks for `T1`, on a watcher rewrite with `source_status_at <= restarts[unit] + 180`, and on a backward clock step (`awaiting_fresh_status`). A second request (`generated_at: T2 > T1` AND `source_status_at > restarts[unit] + 180`) within 24 h logs `restart_limit_reached`, makes 0 restart calls, and invokes `stop-<slug>` so a looping unit stays stopped. With `spm-engine` stopped, `gs-svc restart spm-proxy` exits `79` (`refused_dependency`), leaves `spm-engine` stopped, and refunds `spm-proxy`'s 24 h budget; when `unit_actions["spm-engine"] == "stop"` or `spm-engine` is at its 24 h restart limit, `gs-steward` proactively suppresses `spm-proxy` restarts with 0 SSH calls and budget untouched; when both `spm-engine` and `spm-proxy` request restart, `spm-engine` restarts first. Corrupt `restarts.json` or future timestamp blocks restarts. |
| ST-C13 | ST-R12, ST-R17 | Oversized (`> 256 B`) or non-schema SSH reply is rejected with 0 raw bytes logged; exit-code/result mismatch, SSH timeout (`3900 s`), or disconnect during `gs-update` promotes `update-inflight` to `/var/lib/gs-steward/unreviewed`. Wrapper exit-code/stdout mismatch on `gs-stop-front`/`gs-svc` is treated as unconfirmed (retries stops; never retries restarts). |
| ST-C14 | ST-R18 | `systemctl show` on `gs-steward-update.service` and `gs-steward-act.service` confirms `NoNewPrivileges=yes`, `ProtectSystem=strict`, `PrivateDevices=yes`, `MemoryDenyWriteExecute=yes`, `UMask=0077`, `IPAddressDeny=any`, and `IPAddressAllow=<AMDServer>/32`. |
| ST-C15 | ST-R15, ST-R16 | Holding `/var/lib/gs-steward/update.lock` while a state file requests a `restart` for an **under-limit** unit makes 0 SSH calls and leaves `restarts.json` and `acted.json` unchanged; releasing `update.lock` allows the restart on the next tick. Holding `update.lock` (or having `front_door == "close"` active) while `close`, a requested unit `stop`, or an **at-limit** unit stop (meeting `ST-R15`'s fresh-status guard) is needed STILL executes those stops immediately. |

## 6. Interfaces

1. **Watcher -> Steward state file (Interface 1):** Defined in `nobility/CONTRACT_state_file.md`
   (Contract v0.9 confirmed `FITS` by Steward 2026-12-30; frozen by the owner as v1.0 before S1).
   Fixed words only; located at
   `/var/lib/gs-cells/watcher-state/state.json` (`gs-watch:gs-steward 0640`, explicitly `chmod 0640`
   after atomic write inside `2750` `setgid` dir). Required fields: `version` (`1`), `generated_at`
   (exact zero-padded UTC ISO-8601 `YYYY-MM-DDThh:mm:ssZ`, max age `2400 s`, max future skew `60 s`,
   also used as pull ID), `source_status_at`, `boot_id`, `update_gate` (`"clear"` | `"blocked"`),
   `unreviewed_on_castle` (`bool`), `front_door` (`"normal"` | `"close"`), `front_door_reason`, and
   `unit_actions` mapping approved `[a-z0-9-]` slugs (`stfront`, `sillytavern`, `spm-proxy`,
   `spm-engine`, `llm-chat`, `llm-embed`) to `"stop"` | `"restart"` — with `"spm-postgres"` removed
   and `"stfront": "stop"` excluded.
2. **`gs-update` / `gs-stop-front` -> Watcher status writer (Interface 2):** Defined in
   `nobility/CONTRACT_state_file.md` (section 2). Read by Watcher's root status writer (W1/W4):
   - `/run/gs-update.running` (`root:root 0644`): ephemeral active-run marker (`version`, `run_id`,
     `started_at`), removed in `EXIT` trap.
   - `/var/lib/gs-update/installing` (`root:root 0644`): present while offline install is running
     (and left on disk on crash for Interface 3); H2 treats it like `unreviewed` for bucket-U
     update drift (E8 rev 0.14, done).
   - `/var/lib/gs-update/unreviewed` (`root:root 0644`, max `65536 B`): JSON (`version`, `run_id`,
     `installed_at`, `packages_count`, `packages_truncated`, sorted `packages` NEVRAs up to 500).
   - `/var/lib/gs-update/last-run.json` (`root:root 0644`, max `4096 B`): fixed-word JSON
     (`version`, `run_id`, `finished_at`, `installed_at`, `result`, `packages_count`,
     `reboot_or_restart_waiting`, `needs_reboot`, `services_waiting_count`).
   - `/var/lib/gs-front/closed` (`root:root 0644`): presence reported as `front_closed` (`bool`)
     in `status.json` so Watcher distinguishes deliberate closure from a failed `stfront`.
3. **Owner baseline refresh (Interface 3):** Defined in `nobility/CONTRACT_state_file.md`
   (section 3). Owner-only (root route until `gs-run`). Opens `/run/gs-update.lock` **in place**
   (never replacing the file), tightens it to `0600`, and acquires `flock -n` (refusing if an
   update is running). Once locked, clears any stale `/run/gs-update.running`. Refreshes H2's
   baselines first, then idempotently (`rm -f`) clears `/var/lib/gs-update/unreviewed`,
   `/var/lib/gs-update/installing`, `/var/lib/gsmon/detail/update_packages.txt`, and
   `/var/lib/gs-steward/unreviewed` on aiserver. Clearing `/var/lib/gs-front/closed` is a separate
   explicit owner step after investigating a front-door closure (alongside unlatching `fd:*` via
   Interface 4).

## 7. Proposed build increments

Detailed build, verification, and rollback procedures live in [`nobility/steward/PLAN.md`](PLAN.md)
(v0.9). Each increment is reviewed under `AGENTS.md` ("Build-chat flow", applying
`docs/reviewers/security-architect.md`) and requires the owner's go before building. All root-route
scripts on aiserver follow the `apply` / `check` / `rollback` pattern
(`aiserver/hardening/gs_interim_harden.sh`).

| # | Increment | Where | Deployed by | Dependencies | Rollback |
|---|---|---|---|---|---|
| S1 | `gs-update`: `0600` lock, `running` + `installing` + JSON `unreviewed` marks, stdout `POLLERR`/`POLLHUP` SSH-drop polling, uppercase stdout + exit-code table, offline `dnf5 needs-restarting` + deleted-`/usr/` stack check (active/enabled `llm-chat@*`, N3 caps), `last-run.json`, independent bounded `gsmon` refresh, journal-only `log()` and `dnf` output | AMDServer (`amdserver/e8/h1/gs-update`) | Royal chat, in a Titan window | Contract frozen as v1.0; E8 rev 0.14 (done); Decision 4 (approved) | Refuse if `sudoers.d/gsstew` exists; preserve real `unreviewed` & `installing`; restore pre-S1 `gs-update` |
| S2 | `gsstew`: account (`--home-dir /`), root-owned `authorized_keys`, `25-gsstew.conf` (`PerSourcePenaltyExemptList`, `ClientAlive*`, `Match all`), `stfront` `AssertPathExists=!` drop-in, `gsstew-dispatch`, `gs-stop-front` (always stops even if mark fails), `gs-svc` (all-loaded `stop llm-chat`, single-enabled `restart llm-chat`, `refused_front_closed` + `refused_dependency` + exit-code table), `/etc/sudoers.d/gsstew` (`visudo -cf` pre-install), `egress.nft` rule 2 (5-min dead-man's switch) | AMDServer | Royal chat, in a quiet Titan window | Decision 1 + Owner N1 (approved) | Preserve drop-in & keep `stfront` stopped if real `closed` exists; refuse `egress.nft` restore if live hash != S2; remove `gsstew` rule before `userdel` |
| S3 | `gs-steward` account, 13 per-job keys generated inside it (only `update.pub` installed on AMDServer at S3), interim root-owned code dir, untracked `steward.{local.conf,known_hosts}` + `10-addr.conf`, `gs-steward-update.timer` (installed **disabled**), `update-inflight` + `unreviewed`, offline `run-update` unit tests | aiserver (+ `update.pub` to AMDServer) | Owner (root route) + Royal chat (`update.pub`) | S1, S2; Decisions 3, 4, 5 (approved) | Stop/disable timer, remove units & dirs, reset `watcher-state` group or remove if empty, `userdel gs-steward` |
| S4 | Install remaining 12 action pubkeys on AMDServer; state-file reader (S6 exact predicate, N4 cross-field checks, `PathChanged=` + 5-min timer, `TimeoutStartSec=600`, re-reads, `acted.json`, split locks, refusal refund, N-f/N5 `spm-proxy` suppression, fresh-status-guarded stop-at-limit), alerts-open gate wired into `gs-steward-update`, timer armed, set `steward_armed_at` in `/etc/gs-watch/config.json` (N6) | aiserver (+ action pubkeys to AMDServer) | Owner (root route) + Royal chat (pubkeys) | Frozen `CONTRACT_state_file.md` v1.0, E8 rev 0.14 (done), watcher W1–W4, W6 (idle week), W7; Decision 2 (approved) | `disarm` (disable path/timers, reset `steward_armed_at` to `null`) or `rollback` (revert to S3 + reset `steward_armed_at` + reinstall S3 `update`-only pubkeys on AMDServer) |

## 8. Owner decisions (all five approved 2026-12-30, [`ANSWERS.md`](ANSWERS.md))

1. **Unit allowlists for `gs-stop` and `gs-restart` (Settle #1) — DECIDED (owner, 2026-12-30):**
   Approved list (`egress-rules`, `tailscaled`, `sshd`, `gs-heat-guard`, and `gpu-tune` permanently
   excluded; **`spm-postgres` omitted from steward automation** and handled by hand):

   | Unit | Slug | `gs-stop` | `gs-restart` | Notes |
   |---|---|---|---|---|
   | `stfront.service` | `stfront` | Dedicated `gs-stop-front` (writes `/var/lib/gs-front/closed`) | Yes (refused if `/var/lib/gs-front/closed` exists) | Front door |
   | `sillytavern.service` | `sillytavern` | Yes | Yes | Chat frontend |
   | `spm-proxy.service` | `spm-proxy` | Yes | Yes (refused unless `spm-engine` is active) | SPM proxy |
   | `spm-engine.service` | `spm-engine` | Yes | Yes | SPM engine |
   | `llm-chat@*.service` | `llm-chat` | Yes (all loaded) | Yes (single enabled profile only; refused if `heat-trip` exists or != 1 enabled; Owner N1, 2026-12-30) | Chat model |
   | `llm-embed.service` | `llm-embed` | Yes | Yes | CPU embeddings |

2. **Restart cooldown window (Settle #2) — DECIDED (owner, 2026-12-30):**
   **1 restart per unit per 24 hours** (counted solely by `gs-steward`; schema-valid refusals
   `77`/`78`/`79` refund the 24 h budget, timeouts/failures consume it; at the limit the steward
   stops the unit).
3. **Weekly update schedule (Settle #3) — DECIDED (owner, 2026-12-30):**
   **Sunday 04:00 local time**, `RandomizedDelaySec=1800` (30 min), `Persistent=false`.
4. **Post-install restarts/reboots (Settle #4) — DECIDED (owner, 2026-12-30):**
   The steward **never reboots** AMDServer and **never restarts services** for updates; it records
   `needs_reboot`, `services_waiting_count`, and `reboot_or_restart_waiting`, and the owner decides.
5. **How the update's package list reaches the owner (Settle #5) — DECIDED (owner, 2026-12-30):**
   **Option A:** `status.json` and ntfy carry counts and fixed words only; the owner reads the
   package list through the owner-only `detail update_packages` pull or at the baseline refresh.

## 9. Found on the live box (DNA log)

*None yet — steward not deployed. Record here as S1–S4 run on today's AMDServer:*
- Actual `gs-update` runtime (download + offline install), empirical `dnf5 -C --repo=fedora --repo=updates needs-restarting` (and `-s`) exit codes/output, stdout `POLLERR`/`POLLHUP` SSH-drop behavior through `sudo`, and verification of the deleted-`/usr/` stack scan on AMDServer.
- Behavior of each listed unit on `stop` and `restart` (including `spm-proxy` startup duration, `PerSourcePenalties` / `PerSourcePenaltyExemptList` output from `sshd -T`, and 0 `egress` drops / 0 SELinux AVCs).
- Any discrepancies with `amdserver/AGENT.md` or E8 H1/H2.

## 10. Changelog

- **0.10 (2026-12-30):** Folded in all four Contract v0.9 alignment items (per `ANSWERS.md`, 2026-12-30): (1) Owner N1 `llm-chat@*` resolution in ST-R6/ST-R7/ST-R10/ST-C4/§8 (stop all loaded, restart single enabled only, §1.3 active/enabled `(deleted)` scan with N3 caps); (2) exact S6 read predicate (`gid == gs-steward`, `(st_mode & 0o7777) == 0o640`), N4 `source_status_at` cross-field checks, and R3 Note 5 containment semantics in ST-R13/ST-C10; (3) proactive `spm-proxy` restart suppression when `spm-engine` is latched `"stop"` or at its 24 h limit (N-f/N5) in ST-R15/ST-C12; (4) `steward_armed_at` management in S4 (§7, `PLAN.md`, N6). Recorded E8 rev 0.14 closed and updated reviewer brief path to `docs/reviewers/security-architect.md`.

- **0.9 (2026-12-30):** Applied Claude Opus D6 recheck minor notes (`steward_spec_0.8_review_claude.md`, verdict `LGTM with minor notes`): added M8 to `contract_state_file_0.7_review_steward.md` (independent bounded `gsmon` restarts after `running` removal, Interface 3 stale `running` cleanup, `source_status_at` pull-time semantics); raised fresh-status guard in ST-R15/ST-C12 from `60 s` to `180 s` (> `150 s` restart timeout); marked E8 H2 `installing` drift edit as pending and an S4 prerequisite; tightened PLAN S1/S2 wording and updated `HANDOFF.md`.
- **0.8 (2026-12-30):** Applied Claude Opus D6 review of v0.7 (`steward_spec_0.7_review_claude.md`: B1–B2, S1–S4, N1–N5): scrubbed all leftover stale names (`steward_state.json`, `pull_id`, `front_door_action`, `last-result.json`, `rpm-before.txt`, "Open Decision"); added fresh-status guard (`generated_at > last_restarted_pull[unit]` AND `source_status_at > restarts[unit] + 60`) and `acted.json`-before-`restarts.json` write order to prevent stopping a healthy restarted unit (S1); cleared stale `/run/gs-update.running` under lock, removed `running` before independent bounded `timeout 120 systemctl restart` of `gsmon-hash`/`gsmon-status` (S2); restricted `gs-update` to removing only its own run's `installing` mark and proposed adding `installing` to E8 H2 (S3); required exact zero-padded UTC regex + integer epoch comparisons (N1); consolidated on `docs/audits/contract_state_file_0.7_review_steward.md` as the single authoritative contract review (N3).
- **0.7 (2026-12-30):** Recorded owner approval of all 5 decisions and royal sign-off on E8 rev 0.13 (`ANSWERS.md`); aligned Interface 1 & 2 names/paths/formats with Watcher's `CONTRACT_state_file.md` v0.7 (`/var/lib/gs-cells/watcher-state/state.json`, `2400 s` / ISO-8601 `generated_at`, `update_gate`, `front_door`, `unit_actions`, model-agnostic `llm-chat` slug, `/run/gs-update.running`, `/var/lib/gs-update/last-run.json`, JSON `unreviewed` schema, post-install `gsmon-hash`/`gsmon-status` restart, uppercase single-word `gs-update` stdout paired with unique exit codes `0`/`64`/`75`–`80`).
- **0.6 (2026-12-29):** Applied Claude Opus D6 Round 4 review (`steward_spec_0.5_review_claude.md`: R4-1–R4-3 + 2 small notes): Interface 3 & interim clear open `/run/gs-update.lock` in place with `flock -n` (never replacing inode, refusing if update is running) (R4-1); S4 explicitly replaces S3's `skip_state_missing` stub and verifies live `run-update` + ST-C10 on both entrypoints (R4-2); aligned ST-R16 step 2 and ST-C15 to run at-limit stops during `close` and held `update.lock` (R4-3); `s2_build.sh apply` creates `/var/lib/gs-front` (`0755`) and S1 lists E8 H1 edit acceptance as prerequisite.
- **0.5 (2026-12-29):** Applied Claude Opus D6 Round 3 review (`steward_spec_0.4_review_claude.md`, verdict `LGTM with minor notes`: R3-1–R3-4 + 3 small notes): reordered S2 failed-mark test before closure/reboot (R3-1); deferred ST-R13 state-file reader and ST-C10 cleanly to S4 after frozen contract (R3-2); explicitly preserved `EXIT`/`INT`/`TERM`/`HUP` traps, added E8 H1 edit proposal for polling + `3000 s` limit, and required both TTY and non-TTY SSH-drop checks (R3-3); added `chmod 0600 /run/gs-update.lock` before `flock` and in Interface 3 / interim clear (R3-4); defined `gs-svc` `result=ok` states, `gs-stop-front` `mark=ok` when `closed` already exists, and at-limit stops running during `close` / `update.lock`.
- **0.4 (2026-12-29):** Applied Claude Opus D6 Round 2 review (`steward_spec_0.3_review_claude.md`: R2-B1, R2-B2, R2-F1–R2-F6, Notes 1–10): failed `closed` mark write never blocks stopping `stfront`, returns `mark=<ok|failed>` (R2-B1); unit stops still run while `close` is active even if `gs-stop-front` failed (R2-B2); `installing` lifecycle (save `rpm-before.txt`, never overwrite existing `unreviewed`, Interface 3 clears `installing` under lock, preserve original `closed` timestamp) (R2-F1); stdout `POLLERR`/`POLLHUP` polling during download + `ClientAlive*` in `25-gsstew.conf` (R2-F2); refund 24 h budget on schema-valid refusals `77`/`78`/`79` + deterministic `spm-engine`-before-`spm-proxy` restart order (R2-F3); `TimeoutStartSec=600` for `gs-steward-act` (R2-F4); S2 check 6 cleanup and rollback preserving real `closed` (R2-F5); complete exit-code table for `gs-stop-front` and `gs-svc` with mismatch checking (R2-F6); Notes 1–10 (`pull_id = max(prev+1, epoch)`, S4 rollback restores S3 pubkeys, explicit drop-in paths, non-empty `needs-restarting -s` output check, `stfront` stop excluded in Interface 1, `front_closed` + `installing_age_sec` in Interface 2, real reboot in `ST-C11`, S2 `ST-C2` synthetic `unreviewed`, `run-update` unit tests moved to S3, `0600` `/run/gs-update.lock`).
- **0.3 (2026-12-29):** Applied Claude Opus D6 Round 1 review (`steward_spec_0.2_review_claude.md`) and Hermes review (`steward_spec_0.2_review_hermes.md`).
- **0.2 (2026-12-29):** Applied Carbon internal pre-review findings F1–F9 and added companion `cells/steward/PLAN.md`.
- **0.1 (2026-12-29):** Initial draft from `cells/README.md`, `cells/steward/HANDOFF.md`, Plan E rev 0.5, E8 rev 0.12, and Seed 0.8.
