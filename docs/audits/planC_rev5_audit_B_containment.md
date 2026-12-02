# Plan C rev 5, audit B: containment and lateral movement

Date: 2026-12-02 (started 2026-12-01, interrupted by a usage limit, resumed). Auditor:
`security-architect` agent, independent of the other auditors; did not read earlier audit records.
Audited commit `a071251`. Brief read: the repository copy of `.claude/agents/security-architect.md`,
sha256 `ee67a0ce…28f67428d009b`. Condensed record written by the coordinating session. Owner
decisions on the blocking findings: pending.

**Verdict: FAIL.** Two blocking findings, both text-level and small. The account model, egress
table and admin seat are sound. Two controls in 4.3 cannot be built as written, and the likely
build-time shortcuts would weaken exactly the separation the plan relies on.

## Blocking findings

**B1. The Postgres socket layout and the Quadlet shape do not work as written.**

- 4.3 and the diagram put the Postgres socket in a 0700 `spm` directory. A Unix socket is created
  by the server; `pg-t`, or the container's postgres uid, cannot create a file in a directory it
  cannot enter. In the Quadlet shape with a pinned user namespace, `spm`'s host uid is unmapped
  inside the container, so peer authentication fails. Applying the 4.3 sandbox list to a root-run
  Quadlet unit stops podman from creating the container at all; the plan says this for the `spm`
  unit but still lists "the Postgres unit" among sandboxed units without exempting the Quadlet case.
  SPM today builds a TCP connection string with a password (`proxy/main.py:143`), and the sprint 4
  SPM change list lacks "Postgres over a Unix socket with peer authentication".
- Attack path: at sprint 4 the builder hits the permission error and fixes it with a world-writable
  directory, trust authentication or a password in `.env`; a compromised `gst-fd` or any future
  account then reaches the tester's database without `spm`. "Decided at sprint 4" means no auditor
  sees the fix.
- Control: native PostgreSQL under `pg-t` as the default shape; Postgres gets its own socket
  directory `0750 pg-t:spm` with the socket group `spm` and mode 0660, peer authentication with an
  identity map; only the engine socket stays in the 0700 `spm` directory; `RestrictAddressFamilies=AF_UNIX`
  on the Postgres unit. Quadlet becomes the later option under a delta audit, written with an
  explicit uid map for `spm`, a container passwd entry, shared-memory size, and container-level
  hardening (all capabilities dropped, read-only root, no network) instead of unit-level sandboxing.
  Add the socket connection string to the sprint 4 SPM changes.
- Cost: an hour of text; native Postgres is simpler to run than the container.

**B2. The nftables fix for round 4 is incomplete: `ExecStop` also flushes the whole ruleset.**

- Fedora's `nftables.service` (verified) flushes the ruleset on reload and on stop. 4.3 overrides
  only the reload command. `systemctl restart nftables`, which the plan's own sprint 4 test runs,
  executes the stop first and deletes firewalld's table.
- Attack path: after any restart or stop of nftables by the owner, SSH and SillyTavern are open to
  the LAN until firewalld reloads; the daily snapshot would notice up to a day later.
- Control: the drop-in empties `ExecStop` and sets it to delete only our table; the ruleset file is
  idempotent (add table, delete table, table body). Keep the restart test and add a plain stop and
  start test. Add "firewalld table present" to the watcher's few-minute loop, not only the daily
  snapshot.
- Cost: two lines.

## Non-blocking findings and build requirements

1. **Lemonade drop-in.** The packaged unit carries `CAP_SYS_RESOURCE`, `ProtectSystem=full`, no
   `NoNewPrivileges`, no `PrivateTmp`, `CacheDirectoryMode=0755`. systemd appends list settings, so
   the drop-in must clear `AmbientCapabilities=` before setting the bind capability; sprint 3 checks
   the effective values. The `lemonade` subuid range (verified) goes on the sprint 3 checklist.
   Root-owned read-only model files inside a `lemonade`-writable cache can still be unlinked and
   replaced; put models in a root-owned directory and point the models setting at it, or accept it.
2. **sshd second layer.** sshd listens on all addresses and loopback is not zoned, so SSH to the
   admin account from the dev session would work if a key ever landed in its `authorized_keys`. Add
   `DenyUsers admin root` or `AllowUsers osmon` to a drop-in.
3. **The privileged-port control depends on `ip_unprivileged_port_start=1024`** (verified). Assert
   it in the daily snapshot.
4. **Tailscale local API.** The daemon socket is 0666 and status and prefs are readable as uid 1000
   (verified). Mutations still need root or an operator, so the no-operator control holds, but an
   agent can read the sharee's login and hostnames itself. Name it in C2 and the tester notice.
5. **Stop-only sudoers rule and `pam_u2f`.** `NOPASSWD` skips PAM, so the key touch does not apply
   to the two stop commands. Intended; write it down so nobody "fixes" it.
6. **Sockets directory.** Use a tmpfiles line (`0750 spm gst-fd`) rather than `RuntimeDirectory=`,
   whose group is the unit's own. Non-root nginx needs its own pid, temp and log paths in
   `ReadWritePaths` and no `user` directive. `ProtectProc=invisible` on every service unit is a cheap
   extra layer.
7. **Chrome check.** "Flatpak absent" should also look at the user Flatpak installation, which needs
   no root.
8. **`/etc/pam.d/polkit-1` does not exist** (verified); PAM falls to `other`, which denies.
   Creating the file is correct; confirm `pkexec` in the dev session still fails afterwards.

## Already good enough

Account split, `meta skuid` egress table in its own table, interface-only input rule, `IPAddressDeny`
second layer, no operator and no tag. Admin seat: Fedora's polkit rules for firewalld, packaging,
NetworkManager and the admin identity all key on `wheel` (verified), so removing uid 1000 from
`wheel` closes them at once; the `pam_wheel` line is present and commented in `/etc/pam.d/su`; the
console devices are `root:tty` and uid 1000 is not in `tty`, so a text-console admin seat cannot be
read from the dev session once `input` is dropped. GPU rule as verified. Journal ACL fix is right.
Stop-only rule, Hermes turndown list, LAN zone, "safe to prepare early" list.

## Verified versus judgement

Verified: `id`, `getent` (`render` holds only `lemonade`; none of the planned accounts exist),
`/etc/subuid`, SELinux enforcing, `ptrace_scope=0`, listeners, device modes and ACLs, the `lemond`
and `nftables` units, `Linger=yes` for uid 1000, PAM files, polkit rules, the Tailscale socket mode
and read access as uid 1000, package versions (nftables, firewalld, systemd, podman with the Quadlet
generator; PostgreSQL server, `pam_u2f`, nginx and RPM Chrome not installed; Flatpak Chrome
installed), `ip_unprivileged_port_start`, SPM `proxy/main.py:143` and `.env.example`.

Judgement: Unix-socket creation semantics and the overflow uid in user namespaces; firewalld's
backend confining itself to its own table; `NOPASSWD` skipping PAM; systemd list-setting append
behaviour; Tailscale local API read access for non-operator users; `httpd_t` needing a local module.
