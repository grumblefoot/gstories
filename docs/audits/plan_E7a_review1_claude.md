# Plan E step 7a, rev 3: D6 review 1 (Claude, security-architect brief, 2026-12-19)

**Reviewer:** Claude subagent, brief in `.claude/agents/security-architect.md`.
**Reviewed:** rev 3 of `docs/plans/07_plan_E7a_stack_v0.1.md`, which was then a scratchpad draft.
**Verdict:** passes with changes. One blocking finding.
**Outcome:** the owner approved all nine findings. They are folded into rev 4; the plan's section
"Review of rev 3" shows where each one went.

## Findings (summary of the reviewer's report)

1. **BLOCKING. Under E-D4, the reader of attacker-written text is an agent on aiserver.** Cards
   that users bring in, many from the internet, would be read by an agent that has a shell on
   aiserver and passwordless sudo on AMDServer. Injected text could act on aiserver and the
   owner's accounts. The only second layer is the managed-settings deny rule, a tripwire.
   - Fix: read only in sessions without tools, or through SPM's digest, and quarantine any copies
     on aiserver.
2. **SHOULD-FIX. "Loopback only" for `st` reaches SPM's engine, which has no authentication.**
   Verified in SPM: `evennia_world/app.py` has admin routes (shutdown, rewind, snapshots), and
   `proxy/api/origin_guard.py:138-148` lets through requests that carry no Origin header and name
   a loopback Host.
   - Fix: allow named ports per account, not all of loopback.
3. **SHOULD-FIX. nftables mechanics.** Verified on Fedora 44: `nftables.service` runs
   `flush ruleset` on reload and stop.
   - Fix:
     - load the rules as their own table from their own unit, with no full flush;
     - accept established traffic first;
     - make the services fail closed without the rules;
     - check that the rules survive a reboot, a firewalld reload and a tailscaled restart, and
       test from inside the rootless container.
4. **SHOULD-FIX. `requirements.lock` is built for `python:3.13-slim`**, while the README installs
   the unpinned `requirements.txt`. Fix: build a hashed lock for the named interpreter (3.14).
5. **SHOULD-FIX. Postgres under rootless podman.** The issues:
   - `podman save` drops the registry digest;
   - the account needs subuid and subgid ranges, plus lingering;
   - a user unit can't be ordered with `After=` against system units.
6. **SHOULD-FIX. SillyTavern mechanics.** The issues:
   - `start.sh` runs `npm install` on every start;
   - the in-app extension installer runs `git clone`;
   - `enableForwardedWhitelist` lets an `X-Forwarded-For` header get round the whitelist;
   - runtime downloads should be recorded as install gaps.
7. **SHOULD-FIX. Full context must be set at every layer:**
   - in llama-server, `--parallel 1` and q8_0 KV;
   - SPM's context override (SPM defaults to 32,768);
   - each SillyTavern account's context;
   - and E5 did not measure HauhauCS Q4_K_M at 262k.
8. **SHOULD-FIX. The Tailscale checks could pass falsely:**
   - browsers block port 22 without trying;
   - an unassigned `tailscale0` falls into the default zone;
   - `tailscale ping` ignores the policy;
   - the policy source must name devices, not the user;
   - the RPM's source was inconsistent between P0 and P5.
9. **WORDING.** SSH forwards should go one way only (`-L`, `ForwardAgent no`). The `llm` account's
   egress check should include the LAN and the tailnet.

**Verified versus belief:** findings 2, 3 (the unit), 4 and 7 (the 32k default and the E5 table)
were verified from files and commands. The reviewer did not inspect AMDServer itself.
