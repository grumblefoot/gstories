# Plan C rev 4, audit B: containment and lateral movement

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `e102eda`. Condensed record written by the
coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL.** Four blocking findings, all fixable in the text; none changes the architecture.

## Blocking findings

**B1. `llm-t` and `lemonade` egress "loopback only" reaches every unauthenticated uid 1000
service.**

- Loopback is shared by all accounts. The household SPM proxy mounts its admin router at the root
  with no prefix, no auth and no disable flag (`proxy/main.py:72`; `proxy/api/admin_routes.py`:
  config write, logs read, factory reset, shutdown). ComfyUI, Lemonade's second port and the editor
  and agent listeners sit there too.
- Attack path: tester prompt, SPM, a `llama-server` request-handling bug (the hardening plan itself
  notes 2026 RCEs in llama.cpp), code as `llm-t`, a config write to the household SPM on 5050
  setting the backend URL to an attacker host; uid 1000's SPM, which has no egress control, ships
  every household chat off-box; or the logs route reads them. This crosses the line "tester
  compromise must not reach the owner's account".
- Control: `llm-t` drops all new connections (the 4.3 table already says it only answers);
  `lemonade` new connections only to its own backend ports; sprint 4 test: from `llm-t`, a connect
  to 5050 fails. Cost: nil.

**B2. The `spm` unit cannot run the Postgres container as written.**

- `RestrictNamespaces=yes`, `NoNewPrivileges=yes` and a capability bounding set of
  `CAP_NET_BIND_SERVICE` on the unit that spawns podman is impossible: rootless podman needs user,
  mount, pid and net namespaces plus the setuid uid-mapping helpers (the packaged Lemonade unit
  says so in its own comments). The builder drops those directives on day one, giving a compromised
  `spm` unprivileged user namespaces (verified enabled), the kernel's largest local-escalation
  surface, plus containers under subuids that `meta skuid spm` does not match.
- Control, pick one in the text: (a) native PostgreSQL from Fedora (`postgresql-server` 18 and
  `pgvector` 0.8, both in the repository) as its own sandboxed system unit under a `pg-t` account on
  a Unix socket, no podman at all; or (b) a root-run Quadlet system unit with no network, a pinned
  user namespace and the socket directory as a volume, separate from the spm unit, with no subuid
  lines for `spm`. In either case replace `InaccessiblePaths=/dev/shm` with `PrivateDevices=yes`
  (Postgres needs POSIX shared memory; `PrivateDevices` gives each unit its own `/dev/shm` and hides
  the GPU nodes). Cost: half a day of build.

**B3. The root-owned Chrome policy reaches Flatpak Chrome only through a uid 1000-controlled
mapping.**

- Verified: the Flatpak's wrapper symlinks the host policy directory, which exists only because of
  the `host-etc` filesystem permission. A per-user Flatpak override (the overrides directory is
  present and writable today) or a run flag removes the policy silently. Sprint 1's check passes;
  the next day the control is gone.
- Attack path: an injected agent writes the override; the owner's next Tailscale sign-in leaves
  persistent cookies in the Flatpak data directory; the agent reads the cookie database (key in the
  wallet, readable while unlocked); admin console: share aiserver to a foreign tailnet or edit the
  policy. Only the tailnet watcher remains.
- Control: make the RPM build the default (it reads the system policy directory directly), not the
  fallback; if Flatpak stays, snapshot the overrides directory daily and write the sprint 1 check as
  "the override does not defeat the policy". Clear-on-exit does not run on a kill or crash. Cost: one
  RPM.

**B4. `nftables.service` can wipe firewalld.**

- Verified: Fedora's unit reloads with a flush of the whole ruleset, and stock ruleset files start
  with `flush ruleset`. One reload of nftables deletes firewalld's table; SillyTavern (all addresses,
  uid 1000) and sshd become LAN-reachable from the end-of-line routers and guest devices until
  firewalld is reloaded, and nothing self-heals. "firewalld keeps to its own table" is true only in
  the other direction.
- Control: the ruleset file flushes only its own table; a drop-in overrides `ExecReload`; service
  units ordered after both nftables and firewalld; the snapshot asserts firewalld's table exists;
  sprint 4 test: restart nftables, then check firewalld's state and the table list. Cost: nil.

## Non-blocking findings and build requirements

- **Admin routes as a second layer behind nginx.** A `gst-fd` compromise gets the whole SPM admin
  API over the socket (the logs route is full chat text). One flag in `proxy/main.py:72` to skip the
  admin router in the tester instance; staging keeps it.
- **Socket directories.** Engine and Postgres sockets must not share the `gst-fd`-group directory;
  internal sockets in a 0700 `spm` directory; Postgres peer authentication to `spm` only.
- **Target stop.** Stopping the target stops members only if they carry `PartOf=`; write and test
  it. The stop rule is an agent denial-of-service button; say so in C2 and count stops in the digest.
- **Polkit.** With uid 1000 out of `wheel`, dialogs offer `admin`; "always cancel" is the only
  control. Add `pam_u2f` to a new `/etc/pam.d/polkit-1` (none exists today) or a rule returning
  root only. Prefer "text console only" for the admin seat; a VT switch is a kernel-handled secure
  attention key a fake dialog cannot imitate.
- **Local backup disk.** udisks2 mount and modify actions are allowed to the active session
  (verified): the dev session can mount or reformat the external disk without a password. "Backups
  the agent cannot delete" holds only for the off-site append-only copy; say so and run the restore
  test there, or add a polkit rule denying udisks2 to uid 1000.
- **llama-server.** The health routes, the root and the embedded UI assets are public regardless of
  the API key (source verified); start with `--no-webui`.
- **Lemonade unit.** The packaged unit has `ProtectSystem=full`, `CacheDirectoryMode=0755`,
  `CAP_SYS_RESOURCE`, no `NoNewPrivileges`, and `lemonade` has subuid ranges for container backends.
  The plan's sandboxing breaks any containerised backend; state that none is used and remove the
  subuid lines, or accept namespaces for `lemonade`.
- **Lemonade on the tester path.** SPM defaults point at Lemonade's port and the config route can
  repoint it. The `spm` egress rule is the real control; the sprint 4 check includes a config-write
  attempt toward the Lemonade port.
- **Hermes turndown.** Leftovers verified present as listed, except `cua-driver`, which is absent.
  Add the KDE Connect autostart entry and `Linger=yes` for uid 1000 (user units run at boot without
  a login, a persistence surface).
- Journal ACL also grants `adm` (verified); write the check as "no group of uid 1000".
  `ptrace_scope=0`; set 1 as hygiene.

## Already good enough

Xwayland runs with an auth file under the owner's 0700 runtime directory: service accounts cannot
reach the owner's display. `HOME_MODE 0700`. `su-l` and `sudo-i` include `su` and `sudo`, so
`pam_wheel` and `pam_u2f` cover them. Credentials directories are root 0500 with an ACL for the
service user. The front-door interface rule, sockets over ports, privileged ports, the grant plus
firewall pair for the tailnet, and the GPU udev rule need no more work. Unprivileged ports start at
1024.

## Verified versus judgement

Verified: `id`, `getent group`, device nodes and ACLs, `ss`, unit files, the packaged `lemond.service`,
`/etc/subuid`, PAM files, the udisks2 policy, Flatpak permissions, wrapper and overrides directory,
Xwayland arguments, the nftables unit, `loginctl`, `dnf` info for Postgres and pgvector, `sysctl`,
SPM `proxy/main.py`, `proxy/api/admin_routes.py`, `spm/diagnostics.py`, `.env.example`, llama.cpp
server source (generic fetch). Not readable without root: `/etc/sudoers.d`, `/etc/audit`, the
nftables and firewalld configuration files.

Judgement: the llama-server-to-household path in B1 and the cookie path in B3 are from experience of
these components; the weight of user namespaces as an escalation surface in B2 is consensus, not a
measured probability here.
