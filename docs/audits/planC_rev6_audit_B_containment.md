# Plan C rev 6, audit B: containment and lateral movement

Date: 2026-12-02. Auditor: `security-architect` agent, independent of the other auditors; did not
read earlier audit records. Audited commit `05b019c`. Brief read: the repository copy of
`.claude/agents/security-architect.md`, sha256 `ee67a0ce…28f67428d009b`. Condensed record written
by the coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL.** Two blocking findings, both text-level.

## Blocking findings

**B1. Group removals do not reach running processes; the sprint 1 and 2 verification can pass while
the control is not in effect.**

- 4.7 and sprint 2 remove uid 1000 from `input` and `wheel` and verify with `id` from the dev
  session. Supplementary groups are fixed at process start. Verified now: the user manager and the
  editor and agent processes all carry the `wheel` and `input` groups; lingering is on, so the
  manager and everything it spawns keep them until it is restarted (log out with lingering off, or
  reboot). Sprint 1's "first action removes uid 1000 from `input`" is typed by a shell that already
  holds the group, as does every uid 1000 process alive.
- Attack path: an injected agent, or Antigravity as a service under the user manager, stays alive
  across sprints 1 and 2 and keeps the input group; the owner creates `admin` and types its
  password and the root password at the text console in sprint 2; the process reads the input
  devices and captures both. `id` in a fresh terminal shows no `input`; the test passes.
- Control: before sprint 1 root work, lingering off, then terminate the user session and manager so
  no uid 1000 process exists while a password is typed; reboot after the group changes and before
  any admin password is typed; verification reads the groups from `/proc/<pid>/status` of the user
  manager and of each agent process, not `id` in a new shell. Add "reboot" to the sprint 1 and 2
  rows.
- Cost: one reboot per sprint, one different check command.

**B2. Loopback has one layer, the nftables table, and the stack starts without it.**

- 4.3 names `IPAddressDeny=any` with `IPAddressAllow=localhost` as the second layer, but that allows
  every loopback destination, which is exactly where the household SPM admin routes, ComfyUI,
  Lemonade's second port and the editor and agent listeners sit. Units are ordered after nftables
  only; `After=` does not stop them starting when nftables fails. The watcher asserts firewalld's
  table, not ours.
- Attack path: a typo in the ruleset after an edit, or a package update, makes `nftables.service`
  fail at boot; the tester target starts anyway; a request from the tester's key crashes into
  `llama-server` or SPM and the process connects to the household instance's admin routes (no admin
  password there) or to Lemonade's plain-key API; nothing notices until the daily snapshot shows
  missing counters.
- Control: `Requires=nftables.service` as well as `After=` on the `spm`, `llm-t` and `gst-fd` units
  so they fail closed; the few-minute watcher asserts our table as well as firewalld's. Preferred
  real second layer, boring and documented: `PrivateNetwork=yes` on the two `llm-t` units and
  `JoinsNamespaceOf=` on the tester SPM unit, so SPM and its model servers share a private loopback
  that holds nothing else; the Unix sockets are unaffected by a network namespace. nftables then
  becomes the second layer.
- Cost: three unit lines; one more watcher check.

## Non-blocking findings and build requirements

1. **Postgres socket group.** A group-owned socket via `unix_socket_group` is a change of group by
   the postmaster, which an unprivileged `pg-t` can do only if it is a member of group `spm`. Write
   that membership down, or drop the setting and rely on the `0750 pg-t:spm` directory. Fedora's
   PostgreSQL units run as `postgres`, so `pg-t` means a hand-written unit and `initdb` as `pg-t`.
   `pgvector` 0.8.0 requires `postgresql18-server`; `postgresql-server` 18.6 is in the repositories.
   Buildable.
2. **Subuid sentence overstated.** "No subuid range, so no service account can build a container" is
   false: unprivileged user namespaces are on and a single-uid map suffices for a container. The
   real control is `RestrictNamespaces=yes` on every unit; say so.
3. **`polkit-1` PAM.** The vendor file under `/usr/lib/pam.d` is what runs today; the created file in
   `/etc/pam.d` must carry its `system-auth` lines plus `pam_u2f`. A misnamed file falls to `other`,
   which denies, so it fails closed.
4. **Pre-snapshot read list is short.** Add `/etc/systemd/user`, `/etc/tmpfiles.d`, `/etc/cron.d` and
   the periodic directories, `/etc/profile.d`, `/etc/bashrc`, root's dotfiles, `/etc/polkit-1/rules.d`,
   `/etc/udev/rules.d`, `/etc/modules-load.d`, `/etc/sysctl.d`, system generators, `/usr/local/bin`,
   and a setuid and file-capability listing. Same for the daily snapshot.
5. **`spm` persistence through state.** The checkout and `.env` are read-only, but the local
   configuration file lives in the writable state directory and is read at start. Make it root-owned
   or name it as accepted.
6. **Lemonade's "own backend ports".** Lemonade spawns `llama-server` children on ports it chooses;
   the egress rule needs fixed numbers. Verify the configuration supports pinning before sprint 3.
7. **Sudoers.** Write the absolute path of `systemctl`.
8. **SELinux build details.** The front-door port needs a port label; the credentials directory
   label is the other question; both in the same module as the socket.
9. **GPU residual is symmetric.** A compromised `llm-t` shares the GPU with the owner's Lemonade; C2
   names only the dev-to-tester direction.
10. **Container stack (C20).** Sound and buildable as written: the Quadlet keys for uid map, gid
    map, network and secrets are present in podman 5.8.9's manual; pick the mapped range above both
    current subuid ranges. Recording it now adds no risk beyond the plan text itself.

## Already good enough

Sockets-not-ports and the privileged-port argument; `PrivateDevices` on `spm`, `gst-fd` and
Postgres; the udev rule; own-table flush with reload and stop overrides (unit verified: both flush
the whole ruleset); idempotent file; sshd `DenyUsers`; `ProtectProc`; the stop-only `NOPASSWD` rule
and its reasoning; the admin seat and text-console argument; `pam_wheel` on `su`; the Hermes
turndown list matches the leftovers found; LAN zone; the `ssh` rule naming the owner's login; the
safe-to-prepare list.

## Verified versus judgement

Verified: `id`; `/proc/<pid>/status` of the user manager and three editor processes (groups 10, 104,
1000); lingering on; `ip_unprivileged_port_start=1024`; `ptrace_scope=0`; SELinux enforcing;
`unshare -Ur` succeeds as uid 1000; `/etc/subuid` ranges; `render` membership; device node modes and
the udev default rules; the `nftables` unit (reload and stop both flush); nftables inactive, firewalld
active, zones as stated; the `lemond` unit; PAM files and the vendor `polkit-1`; `pam_u2f` not
installed; listeners including Lemonade's UDP socket; the Tailscale socket mode; ABRT active; journal
ACL; Flatpak Chrome and no policy directory; repository versions of pgvector, PostgreSQL and nginx;
the Quadlet manual; SPM `proxy/main.py` 139-143, the compose and Containerfile; PostgreSQL
connection-settings documentation.

Judgement: that a private network namespace is the right loopback partition; that a restarted user
manager is the only reliable way to drop groups from agent processes; that Lemonade's backend ports
are dynamic unless configured.
