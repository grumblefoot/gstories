# Plan C rev 1, audit B: containment and lateral movement

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `38dc806`. Condensed record written by the
coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL.** Three blocking findings, all fixable in the text; none needs a new machine or
a new product.

## Blocking findings

**B1. uid 1000 can read tester content over loopback; the plan only closes the file path.**

- The tester's SPM instance keeps 39 unauthenticated admin routes on its `/v1` port (`/chats`,
  `/logs`, `/sessions/{id}/trace`, shadow export, `POST /config`, `/shutdown`, `/factory_reset`;
  verified in `proxy/api/admin_routes.py`). Plan C 4.3 restricts egress for `gst-fd` and `spm` but
  leaves uid 1000 "as today". The diagram also puts the tester instance on 5050, 4005 and 5432,
  the ports the household instance already uses as uid 1000.
- Attack path: a prompt-injected agent calls the chats route on loopback and reads every chat; or
  posts a config change pointing the backend URL at its own port and receives the Lemonade key and
  every prompt (settings hot-reload, verified `proxy/backend_client/auth.py`). Sprint 4's file-only
  marker check would pass.
- Control: distinct ports now; nftables output rules in both directions: only `gst-fd` to the tester
  SPM port, only `spm` to the engine and Postgres ports, uid 1000 explicitly dropped and logged.
  Simpler for the SPM port: uvicorn on a Unix socket in a `spm:gst-fd` 0750 directory, nginx
  `proxy_pass unix:`. Sprint 4 verification: as uid 1000 the admin routes and ports are refused;
  the marker appears in no file and no loopback API uid 1000 can reach.
- Cost: a few nftables lines, one SPM startup flag; no usability change.

**B2. The agents' account is also the admin account, so a key touch authorises the agent's
command.**

- uid 1000 is in `wheel` (verified), which is both the sudoers group and polkit's admin identity.
  `PATH` begins with `~/.local/bin` and linuxbrew directories owned by uid 1000. `pam-u2f` on
  `/etc/pam.d/sudo` does not cover `pkexec` or GUI password dialogs.
- Attack path: the agent writes a `sudo` wrapper in `~/.local/bin` that swaps the command; the owner
  types the password, touches the key, and the agent's command runs as root. Or the agent triggers
  a polkit dialog on the desktop and the owner, used to them, types the password. C9 and the
  file-ownership control in 4.5 both collapse.
- Control: a separate admin account (member of `wheel`; uid 1000 removed from `wheel`), used only at
  the console (TTY or a second desktop session); `pam-u2f` on that account's sudo with a root-owned
  central authfile (`/etc/u2f_mappings`), `auth required pam_u2f.so authfile=... cue` before the
  `system-auth` include, no `nouserok`, both keys enrolled, root console open during setup. uid
  1000 ends with no `sudo` and no polkit admin rights. The `konsole --noclose` script habit
  continues, in the admin session; agent-written scripts are read there before running.
- Cost: switching sessions for root work. One afternoon.

**B3. The Lemonade key SPM must hold is code execution as uid 1000.**

- `lemond` runs as uid 1000 (a user service; verified) although the RPM ships a system unit with
  `User=lemonade`, already in `render`. With the API key, the load route accepts extra
  `llama-server` arguments, the pull route downloads and registers arbitrary checkpoints, and the
  internal set route rewrites `config.json` unless a separate `LEMONADE_ADMIN_API_KEY` is set
  (Lemonade docs; `lemonade_playbook.md` §3).
- Attack path: RCE as `spm` (untrusted code, D34), then a load with file-writing or file-reading
  `llama-server` flags, or a pull of a hostile checkpoint, executed by uid 1000: the agent account,
  the plaintext git credential store (verified), the Claude credentials, kwallet, SillyTavern.
- Control: run Lemonade as the packaged system unit under `lemonade` (env overrides in a drop-in;
  model files chowned); set `LEMONADE_ADMIN_API_KEY`, held only by the admin account; `spm` holds
  the plain key. Alternative: the tester instance gets its own `llama-server` unit under `spm` and
  no Lemonade key at all.
- Cost: half a day of service migration and playbook update.

## Non-blocking findings and build requirements

- **Egress rule mechanics.** firewalld keeps to its own table; a custom `inet` table with an
  `output` chain and `meta skuid` works, but `nftables.service` is inactive (verified) and needs
  enabling with a persisted ruleset. Rules must default-drop per user for all destinations, not
  loopback only: pasta reaches host services bound on 0.0.0.0 via `169.254.1.2` and
  `host.containers.internal`; add that address and the host's LAN and Tailscale addresses to the
  in-container check in 4.3. pasta's `--no-map-gw` default already blocks the gateway path. The
  Postgres container and SPM share one uid and are one trust domain; say so. Drop the "git remote"
  exception for `spm`: it is an exfiltration and tooling channel; the admin account pulls updates.
  Second layer: `IPAddressDeny=any` / `IPAddressAllow=127.0.0.1`, `ProtectHome`, `NoNewPrivileges`
  on the `spm` and `gst-fd` units.
- **Tailnet.** aiserver's only outbound grant is to the AMD box's model port; shared nodes are
  quarantined one way; `autogroup:member` excludes shared users, so the SSH rule cannot reach the
  tester. Policy `tests` do not accept autogroups as `src`, so the shared grant cannot be checked on
  save; sprint 5's live test is the only check. The rich-rule pair must include the tester's IPv6
  Tailscale address. The `tailnet` zone still accepts 22 and 8000 from any tailnet address: mirror
  the ACL with rich rules (22 from the laptop, 8000 from the owner devices). Write "never set
  `tailscale set --operator=<user>`" into the plan; none is set today (verified), which is what
  stops a uid 1000 agent from running `serve` or `funnel`.
- **GPU.** `/dev/kfd` and `/dev/dri/renderD128` are 0666 (verified): any uid can use the GPU.
  Udev rule to 0660 `root:render`; only `lemonade` in `render`.
- **Secrets.** The git credential store is a plaintext token (sprint 3); scope its replacement to
  the SPM repo. Nothing "moved out of uid 1000" may land in kwallet, which any uid 1000 process reads
  while unlocked. 4.6's "Lemonade key moves into `spm`'s `.env`" is misleading: uid 1000 keeps a
  copy for Hermes; the protection comes from B3.
- **SELinux.** SPM and Lemonade run unconfined; SELinux is not a boundary between the three users.
  Fedora nginx is `httpd_t`: use `httpd_can_network_relay` and `semanage port` for the SPM port.
- **LAN.** Lemonade's UDP broadcast socket (verified) is correctly scheduled for sprint 2; avahi
  also listens on 0.0.0.0 (dropped by the zone, but disable it).
- **Ordering.** Safe before part 1 is verified: SPM log split, `max_tokens` clamp, nginx config
  draft, creating the two users, writing the nftables table. Part 2 silently relies on part 1
  items that are missing: B2, B3, nftables persistence, the port plan, the Lemonade admin key, GPU
  permissions. Add them to sprints 2 and 3.
- **Noticing.** Count and log nftables drops per uid; an audit rule on `execve` by `spm` or
  `gst-fd` outside their binaries.

## Already good enough

Node sharing semantics and the shared grant; nginx bound to the Tailscale address; LAN zone
(41641/udp only, verified); password SSH off; no serve, funnel or operator; SillyTavern never
shared (D2); file ownership for the content log; the pasta default; the tester notice and the C2
residual; sprint 5 live verification from the tester's device.

## Verified versus judgement

Verified by command: listeners, processes, `id` and `wheel` membership, SELinux state, the
`tailnet` zone, Tailscale prefs and serve status, podman info and inspect, the `lemond` user unit
and the packaged system unit, `/etc/pam.d/sudo`, polkit default rules, device node permissions,
`PATH`, the git credential helper. Files: `proxy/api/admin_routes.py`, `proxy/backend_client/auth.py`,
`.env.example`, `spm/run.py`, `lemonade_playbook.md` §3, the hardening plan appendix. Web: Tailscale
KB 1084, 1193, 1337; Lemonade API docs; podman run docs; firewalld nftables-backend post; Yubico
pam-u2f docs.

Judgement: that `llama-server` flags yield file read or write as uid 1000 (from its flag set, not
tested); GPU memory leakage class; SELinux domains for a future `spm` unit; the sudo-wrapper and
polkit-dialog paths (standard, not demonstrated here).
