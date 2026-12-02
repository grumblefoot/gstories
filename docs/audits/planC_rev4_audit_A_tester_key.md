# Plan C rev 4, audit A: attacker with the tester's device or key, a second device, the LAN or the internet

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `e102eda`. Condensed record written by the
coordinating session.

**Verdict: PASS WITH CHANGES. No blocking finding.** Nothing in rev 4 reopens the LAN or the
internet. Four text corrections and a handful of build requirements must land in rev 5 or the
sprint 4 and 5 build notes before part 2 is built; none changes the architecture.

## Non-blocking findings (text)

1. **C16 claims more than `limit_conn` can do.** `limit_conn` keyed on the key id caps simultaneous
   connections per key regardless of address; it does not bind a key to an address and does not
   stop a second device using the key whenever the first is idle. The residual sentence in C16 is
   accurate; the control sentence is not. Reword to "a cap on simultaneous connections per key; the
   address check is the only thing that notices a second device"; keep the notice wording.
2. **Outside the window the front door would not answer the generic text.** 4.2 maps 413, 429 and
   503 to the generic body; a stopped SPM socket yields 502 and timeouts 504, so nginx's default
   error page would be served. Add 400, 404, 405, 500, 502 and 504 to `error_page` and set
   `proxy_intercept_errors on`.
3. **Invite text is inverted.** Tailscale documents both email and copied links as single-use by
   default (a toggle allows reuse; unused links expire after 30 days) and says an email invite can
   be accepted from any Tailscale account. The identity binding is the grant naming the tester's
   login plus the console check of the sharee, which the plan already has; drop the "copied link is
   reusable" sentence and name one handover method in C5 and 4.1.
4. **Stale diagram.** 4.1 still shows the tester's SPM calling Lemonade on 13305 with the plain key
   and "unix socket or 127.0.0.1", contradicting C19 and 4.2. A builder reading the diagram would
   wire the forbidden path.

## Build requirements

- **`llama-server` key never on the command line.** The process command line is world-readable, so
  `--api-key <value>` would hand the key to the dev account and let an agent hit the slots route on
  loopback. Use `--api-key-file` from the credentials directory, plus `--no-slots`, `--no-webui`, no
  `--props`, `--metrics` or `--slot-save-path`, `--host 127.0.0.1` explicit. Sprint 4 check: the dev
  account cannot read the key from any `/proc` entry.
- **SPM must read the model-server key from the credentials directory.** `proxy/backend_client/auth.py`
  reads it from the settings manager (`.env`); the sprint 4 SPM change list lacks this item.
- **Key rotation and nginx.** `LoadCredential=` is read at unit start; reload keeps the old key.
  Monthly rotation is a restart, and the `map` include path is the literal credentials path in map
  syntax. Confirm `httpd_t` may read that path; a second SELinux question beside the socket.
- **Binding to Tailscale addresses at boot.** `After=tailscaled.service` does not mean the addresses
  exist. `Restart=on-failure`, `RestartSec=5`, `StartLimitIntervalSec=0`, and the reboot test. The
  alternative is binding all addresses and relying on the interface rule, the zone and
  `IPAddressAllow`, three layers already written.
- **Tailnet policy.** The appendix's `ssh` rule has `src: autogroup:member`; write "with the `ssh`
  source replaced by the owner's login" into the sprint 1 row and correct the appendix. Add a
  `tests` entry with the tester's email denying 22 and 8000 (try on save).
- **Addresses.** Tailscale re-numbers a shared node on the recipient side if its address collides
  there; tell the tester to use the address their own `tailscale status` shows. The watcher can also
  count sharee peers in `tailscale status --json`, which notices a second enrolled device before it
  sends a request.
- **Tester notice additions.** SillyTavern stores the key in plain text in its secrets file; ask the
  tester to keep SillyTavern bound to localhost or passworded, since anyone on their LAN who can
  drive it uses the key from the tester's own address and triggers no push. Ask that the key not go
  into synced backups.

## Already good enough

Route allow-list, per-header `proxy_set_header` with request headers off, `Authorization` emptied,
`X-SPM-User` from the key id, `X-SPM-Shadow` dropped, fixed `/v1/models`, `limit_req` on the client
address plus a per-key zone in one block, `map` with a literal default, hex key: all correct against
the code and the nginx documentation. Body-field bypass of the `max_tokens` clamp is not possible:
SPM's request model drops undeclared fields and builds the backend payload from named fields only.
Three independent layers between the tester position and 22 or 8000: grant, `ssh` rule, host
firewall. The interface-only input rule, `IPAddressDeny`/`Allow`, socket-only SPM, privileged ports
and the root timers with a foreign-listener check are sound second and third layers. Nothing
listens for the LAN or internet beyond Tailscale's UDP port.

## Verified versus judgement

Verified: plan, agent notes, README, playbook, hardening plan appendix (`ssh` source
`autogroup:member`); HEAD `e102eda`; SELinux enforcing; Tailscale 1.104.7; nginx not installed;
nftables inactive; `tailnet` zone as section 3 states; SPM `routes.py` 88-110, 112-126, 1735-1750,
1058-1075, 3710-3724, `proxy/core/shadow.py` 117-132, `proxy/backend_client/auth.py` 18-22,
`proxy/backend_client/lemonade_client.py` 282, 421-440, `st_extension/AGENTS.md`; Tailscale KB 1084,
1193, 1337; nginx map module docs; llama.cpp server README (`--api-key-file`, slots default on,
host default loopback).

Judgement: whether an SSH connection matching no `ssh` rule falls through to the host's sshd (moot
given the grant and firewall layers); address collision on the sharer's side; `httpd_t` access to
the credentials path expected to need the same local module as the socket.
