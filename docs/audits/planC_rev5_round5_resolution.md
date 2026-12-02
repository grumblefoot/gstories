# Plan C rev 5, round 5 resolution

Date: 2026-12-02. Audits A, B and C of commit `a071251` (records `planC_rev5_audit_*.md`; B and C
were interrupted by a usage limit and resumed). Five blocking findings, all text-level. Owner
decisions recorded here; fixes are in plan C rev 6.

## Owner decisions taken during the round

- **Auto memory stays on (C21).** The owner accepts it in writing as an unmonitored same-day
  steering channel: an agent that cannot keep decisions, specifications and patterns as artifacts
  loses one of the main advantages of agentic development. Hooks, MCP servers and skills stay
  prevented by the managed settings.
- **The container stack (C20).** On 2026-12-02 the owner containerised and hardened SPM (report in
  the SPM repository, `docs/plans/container_security_2026-12-02.md`). A design consultation the
  same day compared running the tester instance as that stack against the native shape and found
  the compose as shipped unbuildable here (bridge network cannot reach a loopback model server;
  podman's internal network does not keep the host out; a published loopback port hands the API to
  the dev account) and the one buildable container shape more work than the native one for a first
  tester. Resolution: native PostgreSQL under `pg-t` plus SPM bare under `spm` for the first tester;
  the container stack is the release form for other machines and comes to aiserver later under a
  delta audit, in the shape 4.3 records. The admin password the stack introduced is set in the
  tester instance as a free second layer; the admin router is still not mounted.
- **Tailscale client login from the phone** is written as proposed in C18; the owner may keep it
  on aiserver.

## Blocking findings and their resolution

| Audit | Finding | Resolution in rev 6 |
|---|---|---|
| A | A-1: the new-address push compared addresses within the same day, so a patient key holder is never noticed | C16, 4.1, 4.6: an accepted-address set per key, baselined on the sprint 5 call and extended only at the admin seat; any address outside it pushes within minutes; sharee peers against an accepted set, not a count; digest reports new addresses per key |
| B | B1: the Postgres socket layout and the Quadlet shape were unbuildable (server cannot create its socket in a directory it cannot enter; peer authentication fails across a user namespace; unit sandboxing stops podman) | 4.3, C20: native PostgreSQL under `pg-t` with its own `0750 pg-t:spm` socket directory, group-owned socket, peer with an identity map, `AF_UNIX` only; SPM socket connection string on the sprint 4 change list; the Quadlet shape rewritten for later with host network, pinned uid map, password over the socket and container-level hardening |
| B | B2: `ExecStop` of `nftables.service` also flushes the whole ruleset | 4.3: stop command overridden as well, idempotent ruleset file, firewalld's table checked every few minutes, stop and start added to the sprint 4 test |
| C | C-1: sprint 1 types a root password into the dev session while agents run | 4.7, sprints 1 and 2: root work at a text console with no agent alive, `input` removed first, root's persistence points read once before the first snapshot is trusted |
| C | C-2: the household-log deny rule was described as enforcement | 4.6, C2: described as a tripwire; the household instance's content loggers run at warning level, its digests move under root, household SillyTavern data added to the named content |

## Non-blocking findings

All folded into rev 6: `llama-server` public routes recorded rather than assumed, a server-side
prediction cap and no router mode; nginx body buffer or private temp path, in the marker test and
wipe list; the extra `error_page` codes; SPM checkout read-only to `spm`; the notice line on every
device in the tester's tailnet reaching the port (audit A); the Lemonade drop-in clearing ambient
capabilities and models in a root-owned directory; sshd `DenyUsers`; `ip_unprivileged_port_start`
asserted; the Tailscale daemon socket readable by uid 1000 named in C2 and the notice; `NOPASSWD`
skipping PAM written down; tmpfiles socket directories, nginx paths, `ProtectProc`; the Flatpak user
installation check; `polkit-1` created rather than edited (audit B); managed settings with absolute
deny paths and the sync keys off; `pam_u2f` on `polkit-1` tested with the root console open;
Tailscale client login from the phone; `RemoteDebuggingAllowed` off; the digest cross-check of
front-door requests against event turns and the address check under the reader account; snapshot
coverage widened; Antigravity state and Flatpak leftovers in the marker test; the wipe notice on
retained snapshot lists and Tailscale records; household SillyTavern data in AGENTS.md; audits read
the root-owned brief and the owner keeps the passing hash off the machine; the user journal noted
(audit C).

## Still open after this round

Setting `disableClaudeAiConnectors: true` in the user settings today awaits the owner's word.
