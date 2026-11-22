# Plan B rev 1, round 1: resolution

Date: 2026-11-22. Written by the coordinating session. Owner decisions were given on 2026-11-22.

Round result: audit A pass with changes; audits B and C fail with one blocking finding each.

## Blocking findings

| Finding | Owner decision | Where in rev 2 |
|---|---|---|
| Audit B, B-1: release steps run aiserver-written code on the testbox host and against the production VM before approval | Fix approved | 4.9: throwaway release VM with no network or tester data; approval covers artifact fingerprints; production VM gets only the fixed smoke test (decision B8) |
| Audit C, B-1: nothing binds what the engineer reviewed to what is installed | Fix approved | 4.9: engineer-supplied baseline on the testbox; after invites, unlisted trusted-core code, Worker script, settings and tests are refused; urgent flaw means pause (decision B9) |

## Other owner decisions

- B1 to B7 confirmed.
- The "model on aiserver" alternative is removed; the testbox needs its own 24 GB-class GPU (B2).
- The model file came from a public model host; the testbox fetches it there itself (4.9).
- Four hardware keys and a separate keyboard for the testbox (B10). The plan's split of the four
  keys is the coordinating session's reading and is to be confirmed with the owner.
- The home network is two ASUS AX5400-class routers in a mesh. A wired isolated segment is not
  assumed; a firewall device in front of the testbox is the baseline (B4).
- Links in replies are unclickable plain text during alpha (B11).
- The repository is committed (B12). First commit: `923160f`.

## Non-blocking findings

All were folded into rev 2 as plan text, build requirements or tests. The main ones: complete
flow table with time, name lookups, advisory and download flows; per-slot hash limits, sequence
number and short edge expiry; per-key byte budget at the edge; `gst-edge` byte comparison;
`sudo` and `libvirt` settings; no stock libvirt zone; expected-change declaration for the watch;
Access token validation; self-check failures that kill; rebuilt VM system disk; reply filter
tested in the real clients; tester-notice additions; host-compromise runbook; SPM prerequisite
additions (15, 16 and rewording of 1, 7, 12, 14); corrected SPM facts in section 3; plan 02
updated to rev 5 against plan B; red-team limit stated; audit-gate wording.

Not adopted as written: none. Left open as unknowns in section 7: hardware-key sign-in on the
Cloudflare plan, audit-log coverage, the mechanism of the per-key byte counter, whether the full
stack runs inside the release VM.
