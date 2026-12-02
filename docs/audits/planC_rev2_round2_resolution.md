# Plan C rev 2, round 2 resolution

Date: 2026-12-01. Audits A, B and C of commit `6fa75cf` (records `planC_rev2_audit_*.md`), six
blocking findings, all text-level. Owner decisions recorded here; fixes are in plan C rev 3.

## Owner decisions taken during the round

- **No device pin for the tester (C16).** The owner rejected pinning the front-door rule to the
  tester's device addresses: people change devices. Instead: one active access at a time, as a
  hosted service would enforce (a connection limit per key), a push within minutes when a second
  address appears for a key, key handover by voice, 2-step verification requested on the tester's
  Tailscale identity, and the residual accepted in writing. How the tester will use the service is
  discussed on the sprint 5 call.
- **Antigravity stays (C17).** The owner keeps it as a backup agentic tool for auditing Claude; out
  of scope for the plan. Recorded as a second agent harness under the dev account, covered by the
  same account-based controls; the plan asks only that it not sign in with the Google account that
  controls Tailscale.

## Blocking findings and their resolution

| Audit | Finding | Resolution in rev 3 |
|---|---|---|
| A | A-1: the SSH section's reasoning was wrong; `autogroup:member` covers shared-in users | 4.1: the `ssh` rule's source is the owner's login; destination stays `autogroup:self`; the monthly check and trusted-core review forbid autogroups in the `ssh` section; sprint 5 makes a real Tailscale SSH attempt from the tester's device |
| A | A-2: a second device on the tester's account does not fail closed | C16 and 4.2, 4.7: connection limit per key, `limit_req` on the client address, new-address push within minutes from the access log, voice handover, 2-step verification requested; residual accepted in writing; the "fails closed" claim corrected |
| B | B-1: uid 1000 in `input`; a cross-session keylogger defeats the admin seat | C15 and 4.7: uid 1000 leaves `input` and every device group; `pam_wheel` on `su`; break-glass is a root login at a text console; groups of uid 1000 in the daily snapshot; sprint 2 verifies an input device cannot be read from the dev session |
| B | B-2: loopback ports can be squatted after a stop or crash | C6, C13, 4.3: Unix sockets required for the tester SPM, engine and Postgres in a `0750` directory; Lemonade on a port below 1024 with `CAP_NET_BIND_SERVICE`; the start timer refuses a foreign listener; nftables noted as blind to Unix sockets |
| B | B-3: the Lemonade admin key is born in the dev session | Sprints 2 and 3 swapped: the admin seat, `pam_u2f` and the watchers come first; keys are minted at the admin seat |
| C | C-1: the event log trusts its writer, which is untrusted SPM code | 4.6: a root-owned validating digest reader with a strict schema and a hostile-line test; the event log in a root-owned append-only directory, readable by the owner at the admin seat only; agents read the digest and the access log |

## Non-blocking findings

All folded into rev 3: `limit_req` keyed on the client address, `tests` with a shared-in email
marked unverified and the `sshTests` claim removed, model coercion after validation and the
mandatory fixed `/v1/models`, nginx build notes (no hand-set `Content-Length`, HTTP 1.1, buffering
off, `error_page`, hex key, `log_format` at `http` level, fixed `map` default), IPv6 for owner
devices and the IPv4 address for the tester, the zone's drop target, the SELinux module for the
socket, sharing details for the notice (4.1, 4.2, 4.9); the stop-only rule as full argument lists
against a `gst-tester.target`, the plain key's remaining powers and their closures
(`InaccessiblePaths=/dev/shm`, `NoNewPrivileges`, egress for pull, read-only files), the GPU nodes
and the dev account in `render`, `DevicePolicy=closed`, unit details (`/srv` home, `localhost`,
`execve` allow-list, uvicorn directly, podman user manager), the Hermes leftovers listed, root
scripts referencing no dev-home path, the Wi-Fi module blacklist, `.env` 0600 (4.3, 4.4, 4.7); the
household digest and proxy log fixed in part 1, Claude Code and Antigravity configuration named as a
persistence surface and hashed, C11 wording fixed and transcripts kept by owner choice, recovery
codes made consistent with the hardening plan, fixed-string pushes with counts and a same-day diff
push, persistence points in the snapshot, SSH push fatigue rule, marker test re-run and widened,
Postgres logging pinned, nginx log details, PAM script reviewed by a fresh run, egress residual in
C2, event log retention in the notice (4.6, 4.7, 4.9, section 1).
