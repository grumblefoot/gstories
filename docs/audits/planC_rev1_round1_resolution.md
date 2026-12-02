# Plan C rev 1, round 1 resolution

Date: 2026-12-01. Audits A, B and C of commit `38dc806` (records `planC_rev1_audit_*.md`), seven
blocking findings in total, all text-level. Owner decisions recorded here; fixes are in plan C
rev 2.

## Owner decisions taken during the round

- **Pivot (C12 to C14).** Hermes and Gufo retired from aiserver; development through Claude Code
  only. Lemonade moves into its own account with SPM-first scheduling. Three access tiers: dev
  (full model server), household testers (owner's SillyTavern from owner devices), external tester
  (SPM chat route, text only). Reason: a second agent harness with a shell doubled every control,
  and Gufo's need for the whole machine forced service hours and a sudo rule onto the dev account.
- **Admin seat (C15).** Accepted, with the mechanics in plan C 4.7: a separate login session for
  root work, dev account out of `wheel`, one stop-only sudoers rule for freeing the GPU.
- **Owner experiments** keep their capability; scheduling and ownership change (4.8).

## Blocking findings and their resolution

| Audit | Finding | Resolution in rev 2 |
|---|---|---|
| A | B1: the firewall "second layer" drops one tester address while the zone stays open to every tailnet source | 4.1: the `tailnet` zone becomes an allow-list (22 from the laptop, 8000 from owner devices, front-door port from any tailnet address, IPv4 and IPv6); Tailscale SSH stated as governed by the policy's `ssh` section with an `sshTests` entry; address-collision check before any rule |
| B | B1: uid 1000 can read tester content over loopback through SPM's admin routes | 4.3: distinct ports or a Unix socket for the tester instance; nftables egress rules in both directions with uid 1000 dropped and logged toward the tester instance; sprint 4 verification tries the loopback APIs as uid 1000 |
| B | B2: the agents' account is the admin account, so a key touch authorises the agent's command | C15 and 4.7: `admin` account in its own login session, uid 1000 out of `wheel` (and so out of polkit admin), `pam_u2f` on the admin account with a root-owned mapping file, scripts copied to a root-owned folder before reading and running |
| B | B3: the Lemonade key SPM must hold is code execution as uid 1000 | C13 and 4.4: Lemonade as the packaged system unit under `lemonade`, read-only root-owned model files, separate admin key at the admin seat, unit sandboxing; GPU device nodes restricted to `render` |
| C | B1: the system journal bypasses the file-ownership control | 4.6: unit `StandardOutput`/`StandardError` to null or a service-owned file, SPM console handler removed, Postgres file log driver and `log_min_error_statement=PANIC`, `Authorization` emptied at nginx, journal ACL drop-in, coredump off, marker test extended to the journal, core dumps and a forced error |
| C | B2: the noticing layer runs inside the attacker's position | 4.7: root-owned timers and scripts for the snapshot, SSH push and a daily alive push, credential in `/etc` 0600, `OnFailure=` push; digest gains out-of-window requests, rejections and bytes per key |
| C | B3: C10 exempts changes the hardening plan says need review | C10 narrowed to hardening-plan phases 0 to 2 and the appendix policy; written `pam_u2f` requirements in 4.7 (root-owned mapping under `/etc`, no `nouserok`, `sudo` only, root password on paper, `su -` break-glass, root console open during setup) |

## Non-blocking findings

All folded into rev 2: nginx header mechanics and the dropped constant-time claim, the key file
permissions, single-use share invite and a grant naming the tester's login, the model pin and
`max_tokens` clamp inside SPM, the bulk-import trigger cap, SELinux port labelling and the
`tailscaled` ordering, never tagging aiserver and never setting an operator, access-log route code
and client address, extra pass-through tests, tester-notice additions (4.2, 4.9); event schema
requirements, nginx log hygiene, core dumps, the `spm report` rule, tester messages as content, the
household digest (4.6); C11 handling with the credentials file excluded from the copy and the
session revoked, managed settings, the lockout page and Zosazin's printed sheet, data lifecycle
(4.7, 4.9); egress mechanics with pasta addresses, no git exception for `spm`, unit sandboxing, the
IPv6 rule, GPU udev, git credential scope, no wallet, avahi, ordering of early-safe items, drop
counters and the `execve` audit rule (4.3, 4.7, section 5).

## Deferred, with the owner's knowledge

Tailnet Lock; a containerised model server (systemd sandboxing first); `ed25519-sk` SSH; voices or
images for the external tester; a containerised local agent.
