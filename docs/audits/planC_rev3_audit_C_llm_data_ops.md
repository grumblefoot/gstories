# Plan C rev 3, audit C: LLM risk, agent-written code, data, single-owner operation

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `bfb2d21`. Condensed record written by the
coordinating session. Owner decision on the blocking finding: pending.

**Verdict: FAIL, on one blocking finding, text-level.** Everything else is non-blocking or a
build requirement.

## Blocking finding

**C-1. The owner's browser on aiserver is an authenticated path to the Google accounts and the
Tailscale console, and the plan never mentions browsers.**

- Verified: the Chrome profile on this machine has three signed-in Google accounts with sync on;
  its cookie store is mode 0600 owned by uid 1000, readable by every agent process; the desktop
  wallet that holds Chrome's cookie-encryption key runs unlocked in the dev session; Antigravity's
  configuration directories exist and it ships a browser-driving subsystem. Section 1 names the two
  Google accounts as the exposed surface and relies on hardware keys; keys gate fresh sign-ins
  only, not an existing session.
- Attack path: a prompt-injected Claude Code or Antigravity session copies the Chrome profile or
  launches Chrome with it and a debugging port, opens the Tailscale admin console, signs in with
  Google from the live session with no key touch, then adds an SSH rule, approves a device or
  disables device approval; or reads mail and drive for any digital copy of recovery codes. This
  defeats C4, the tailnet policy and the goal in section 1 that agents must not take over the
  owner's accounts.
- Control: add to 4.7 and C11: no browser profile on aiserver is signed into either Google account,
  GitHub or the Tailscale console; console and account work happens on the phone or laptop;
  aiserver's Chrome gets a fresh profile with sync off, and Antigravity's browser agent uses that
  profile; the monthly check and the daily snapshot count signed-in browser accounts (a count, not
  names). Sprint 1 verification: Chrome's account list on aiserver is empty.
- Cost: no browser sync and no Google-signed-in browsing on the dev box; the admin console from
  the phone. About an hour once.

## Non-blocking findings

- **C-2. Persistence surface: detection by hash is the only layer; prevention is cheap.** Verified
  from the Claude Code settings reference: the managed settings file supports
  `allowManagedHooksOnly`, `allowManagedMcpServersOnly`, `strictPluginOnlyCustomization`,
  `disableSideloadFlags`, `disableSkillShellExecution`, `allowManagedPermissionRulesOnly` and
  `disableClaudeAiConnectors`. Put these in the root-owned managed file so an injected session
  cannot plant a hook or MCP server at all; `CLAUDE.md` and memory remain text-only steering. The
  plan's list omits `~/.claude.json` (MCP definitions and trust decisions, 0600 uid 1000),
  `.claude/settings.local.json`, `.mcp.json`, `.claude/agents/*.md` and editor task files. Who
  reviews diffs: today the owner, inside the dev session, with a `PATH` that begins with uid
  1000-owned directories, so `git diff` itself can be shimmed. Review instruction-file diffs at the
  admin seat or against the snapshot hashes.
- **C-3. The audit gate is inside the attacker's reach.** The security-architect brief is uid
  1000-writable, and a "fresh run" reads the same `CLAUDE.md` and memory an injected session may
  have edited. Keep a root-owned copy of the brief, pin its hash in the plan, and have the owner read
  the PAM script line by line at the admin seat; the agent review is a third layer, not the control.
- **C-4. ABRT is an open crash side channel.** Verified: the ABRT packages are installed and its
  daemons active, with a spool directory. 4.6 closes systemd-coredump and the journal but not ABRT,
  which captures crash environments and Python tracebacks and may upload reports off-box. Mask the
  units or remove the package; add the spool to the marker test.
- **C-5. Fatigue and silence.** Memory files and local settings change most days, so a daily "N
  lines changed" push will be ignored. Split the snapshot: hooks, settings, the managed file,
  agents, plugins, skills, units and groups alert; memory and `CLAUDE.md` get a weekly count; add a
  baseline-accept step at the admin seat. The alive push relies on one owner noticing absence; use a
  dead-man service that alerts on silence. The C16 check treats a node's IPv4 and IPv6 as one.
- **C-6. Sprint ordering versus "admin seat before any secret".** Sprint 1 still does root work
  from the dev session (firewall allow-list, managed settings), so the typed sudo password is
  capturable. Acceptable only if the `admin` account's password is never typed in the dev session;
  write that down. "Each person is the other's Apple recovery contact" presumes Rowan has an Apple
  account; section 1 lists none.

## Build requirements

- Event log: root creates the file with the append-only attribute on the file itself (an
  append-only directory does not stop the owner truncating its own file); rotation by the root
  job; size cap; the reader bounds line length before parsing and drops on any exception, counting
  drops; the hostile-line test re-runs on any reader or schema change.
- nginx: the key-id `map` default is a fixed literal, never the raw header.
- Postgres: add `log_error_verbosity=terse`, since detail lines echo row values even with
  statements off.
- Snapshot free text (tailnet hostnames) rendered through the control-character-stripping viewer.
- Wipe sequence: add the instance's `storage/` tree (a cold-archive directory exists in the dev
  checkout) and the nginx error log. The world engine uses the same database (verified), so the
  drop covers it.
- `pamu2fcfg` runs on aiserver with the keys plugged in; say so, since C4 reads "never from
  aiserver".

## Already good enough

Typed event log with a root-owned validating reader and the raw file owner-only; access log of
server-derived fields only; D21 generic errors and random reference codes; stock nginx on a Unix
socket; stdout and stderr to null so unit status shows fixed text; journal ACL and coredump
closure; the C11 order of operations with a fresh-session check; the written `pam_u2f`
requirements; break-glass at a text console; the C16 push from the nginx-written log, not SPM's;
the tester notice; the session hash is of a UUID minted by the extension (verified), so no card
name leaks; the household digest and world-readable proxy log named and scheduled.

## Verified versus judgement

Verified: plan rev 3; plan B 4.7; playbook and hardening plan; `spm/digest.py`,
`proxy/core/logger.py`, `proxy/main.py`, `routes.py` logging lines; `id`; `ss`;
`getfacl /var/log/journal`; ABRT packages and units; Chrome preferences account count and cookie
store mode; `~/.claude.json` mode; `st_extension/SPM-Chat-ID/index.js`; `evennia_world/app.py`;
Claude Code settings documentation.

Judgement: feasibility of session reuse without a key touch; daily snapshot noise; ABRT upload
behaviour on this install (not inspected).
