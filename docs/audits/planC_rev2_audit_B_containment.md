# Plan C rev 2, audit B: containment and lateral movement

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `6fa75cf`. Condensed record written by the
coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL.** Three blocking findings, all fixable in text.

## Blocking findings

**B-1. uid 1000 is in `input`: a cross-session keylogger defeats the admin seat.**

- C15 rests on "anything typed in the dev session can be captured, so root work happens in
  another session". But the input device nodes are `0660 root:input` with no seat ACL, and uid
  1000 is in `input` (verified; probably a Sunshine leftover). Raw keyboard events are global, not
  per session.
- Attack path: a prompt-injected agent opens the input devices and records scancodes while the
  owner types at the text console: the `admin` login password and, during break-glass, the root
  password. `/etc/pam.d/su` (verified) has neither `pam_wheel` nor `pam_u2f`, so `su -` from the
  dev session with the captured root password is root. The key touch on `sudo` is the one layer
  that holds; nothing stands behind it.
- Control (sprint 3): remove uid 1000 from `input` and from any other device group (audit `id`);
  verify reading an input device is refused from the dev session; add `pam_wheel.so use_uid` to
  `/etc/pam.d/su` so only `wheel` may attempt `su`; break-glass becomes root login on a text
  console, not `su` from a session. Add the groups of uid 1000 to the daily snapshot.
- Cost: minutes. A game controller mapping may need a per-device `uaccess` rule instead of the group.

**B-2. Loopback ports can be squatted by uid 1000 after a stop or crash.**

- 4.4 says the worst the stop-only rule allows is closing the window early. Ports above 1024 are
  unprivileged (verified), and the egress table matches the sender, not who listens.
- Attack path: the agent stops Lemonade (allowed), binds 13305 itself, and answers as the model
  server. At window start the root timer starts Lemonade, which fails to bind; the tester's SPM
  instance, whose egress to 13305 is allowed, sends every prompt to the agent. The same works for a
  loopback SPM port behind nginx and for the tester's Postgres port (credentials and content); it
  also works without the sudo rule on any crash, inside the restart delay.
- Control: Unix sockets are required, not preferred: the tester SPM and its Postgres in a
  `spm`-owned `0750` directory (`gst-fd` group for nginx; the directory mounted into the
  container). Lemonade on a port below 1024 with `AmbientCapabilities=CAP_NET_BIND_SERVICE` in its
  drop-in, which uid 1000 cannot bind. The root start timer checks for a foreign listener before
  starting and pushes on a mismatch. Note in 4.3 that nftables does not see Unix sockets; file
  modes are the control there.
- Cost: one port change in the owner's tools and `.env`; a mount for the Postgres container.

**B-3. The Lemonade admin key is born in the dev session.**

- C13 says the admin key is held only at the admin seat, but sprint 2 (Lemonade keys) precedes
  sprint 3 (admin account). Both keys are generated and typed through `sudo` in the dev session
  while agents run; the vendor's migration script is interactive.
- Attack path: the sprint 1 threat position (an agent in the dev session) reads the terminal,
  history or the heredoc that wrote the Lemonade environment file; the internal routes are then
  the attacker's for good.
- Control: reorder. Create `admin`, drop uid 1000 from `wheel` and set up `pam_u2f` before any
  secret is minted (sprint 3's first items move ahead of sprint 2), or state that sprint 2 uses
  temporary keys rotated at the admin seat in sprint 3.
- Cost: text only.

## Non-blocking findings and build requirements

1. **Stop-only sudoers rule.** Each command as a full argument list, no wildcards: sudo wildcards
   match spaces, so a globbed unit name also accepts extra unit names. Prefer one
   `gst-tester.target` to stop. State that stopping `nftables`, `firewalld`, `auditd`, `tailscaled`
   or the watcher timers is never allowed.
2. **Lemonade with the plain key.** The admin key gates the internal routes only (verified in the
   packaged docs). Load with `llama-server` arguments, pull, delete, register from a local path,
   the MCP route and the container recipe (runs an OCI image with podman; `lemonade` has a subuid
   range) all take the plain key, which `spm` holds. Read-only model files stop delete and in-place
   swaps; a pull writes to the writable cache and is stopped by the egress rule, not by file modes;
   fix the sprint 2 check accordingly. Register-from-path plus `/dev/shm` (world-writable, outside
   `PrivateTmp`) lets `spm` feed a crafted model file to llama.cpp as `lemonade`: add
   `InaccessiblePaths=/dev/shm` to the `spm` and `gst-fd` units. Keep `NoNewPrivileges=yes` on
   `lemonade` even though the vendor unit leaves it off for podman: it closes the container recipe.
   Test that a plain-key load cannot evict a pinned model. Admin pulls need a documented egress
   exception.
3. **GPU.** Only the `card*` nodes carry `uaccess` (verified); render, kfd and accel nodes rely on
   0666. With `0660 root:render` the dev account loses ROCm and Vulkan unless added to `render`. Add
   it, include `/dev/accel/accel0`, and use `DevicePolicy=closed` on `spm` and `gst-fd`.
4. **Units.** `ProtectHome=yes` hides `/home/spm` from `spm`: put its home under `/srv` or
   `/var/lib`. Rootless podman under a system unit needs linger and a user manager; name the
   mechanism. `IPAddressAllow=localhost`, not `127.0.0.1`. The `execve` audit rule needs an
   allow-list: `spm/run.py` spawns podman and Python modules, `spm/diagnostics.py` runs system
   commands (verified). Run uvicorn directly.
5. **Hermes turndown, verified leftovers.** `~/.hermes` (auth and config), a Hermes backup
   directory in the home, `~/.local/bin/hermes*`, `gufo-flash-serve*`, the `gufo-flash` user unit,
   `sunshine.service` plus its wants link, `spm-sleep-cycle.*`, the `memlock` drop-in for user
   services, the podman image. Same class, not listed: `~/.cua-driver` and `antigravity` in
   `~/.local/bin` (a Google-signed-in IDE, contrary to C11). List them.
6. **Admin scripts.** Root scripts reference no path under the dev home and fetch nothing; the
   vendor migration script re-owns everything to `lemonade`, so a root re-own step follows it; a
   read-only model cache may break loading (lock files), test before relying on it.
7. **Wi-Fi.** An active local user can re-enable the radio through NetworkManager without root;
   blacklist the module in `/etc/modprobe.d` instead of trusting "interface down".
8. **SPM `.env` is 0644** today; the tester copy must be 0600. The agent-readable event log is
   written by agent-written code; the nginx access log is the trustworthy agent-facing stream until
   the schema test runs at deploy.

## Already good enough

Pasta runs with gateway mapping off and the guest address mapped (verified), as the plan assumes.
aiserver untagged, no operator, firewall zones as section 3 states (verified). Account-based egress
with `meta skuid` plus `IPAddressDeny` is the right boring pair; `IPAddressDeny` also contains a
`llama-server` bound on all addresses. Tailscale SSH restricted to the dev user keeps `admin`
unreachable over the network; keep that. The "safe to prepare early" list exposes nothing. Node
sharing and the per-address allow-list are sound from the containment side.

## Verified versus judgement

Verified: `id`, `getent group`, device node modes and ACLs, udev default and uaccess rules,
`/etc/pam.d/su` and `sudo`, `sysctl`, pasta's process arguments, Tailscale prefs, firewall zones,
the `lemond` unit, `/etc/subuid`, the packaged Lemonade API docs and migration script, polkit rules,
user systemd units, `~/.local/bin`, SPM `spm/run.py`, `spm/diagnostics.py`, `.env` mode.

Judgement: sudo wildcard behaviour and the default secure path (sudoers unreadable); NetworkManager
polkit defaults; model cache lock-file behaviour; llama.cpp parser risk.
