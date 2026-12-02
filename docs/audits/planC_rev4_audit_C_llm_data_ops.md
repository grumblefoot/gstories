# Plan C rev 4, audit C: LLM risk, agent-written code, data, single-owner operation

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `e102eda`. Condensed record written by the
coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL, on two blocking findings, both fixable in text plus small build items.**

## Blocking findings

**C-1. C18's stated residual is smaller than the real one.**

- Three omissions. (a) Antigravity is an Electron app with its own cookie jar and a stored account
  file in the dev home (verified by name); those are standing Google sessions no Chrome policy
  touches, and C17 says "C18 covers that" when it does not. (b) While the auth profile is open for a
  Tailscale console task, the prize is the console session, not the Google cookie. The watcher
  checks the policy hash and device list only; minting an API access key or auth key, adding a
  sharee or switching device approval off is not watched, and an API key is a credential of up to
  90 days usable from anywhere. (c) "Google monitors the account" is unverifiable by the owner and
  should be weighted at zero.
- Attack path: an injected agent in the dev session; the owner opens the console in the auth
  profile (allowed by "preferably" on the phone); the agent reads the cookie database, calls the
  admin API, creates an API key. Weeks later the policy is edited from outside; the hash watcher
  fires, but by then the attacker also holds the share list and auth keys.
- Control. Text: list (a) and (b) in the C18 residual; drop (c) as a layer. Build: the Tailscale
  client login URL and all console work happen on the phone, full stop (the login URL works from
  any device, as the plan already does for Claude Code); the root watcher polls the Tailscale
  configuration audit log every few minutes and pushes "N undeclared events of type X", replacing
  the hash-only check; Antigravity's Google scopes are checked on the account's third-party page
  from the phone and recorded in 4.7.
- Cost: one phone-only habit; one extra API scope on the existing read-only credential; half a
  page of text.

**C-2. "Household proxy log becomes 0600" is not agent containment.**

- 4.6 fixes the household SPM instance by making its proxy log 0600. It stays owned by uid 1000, so
  every agent reads it unchanged. That log holds full request and reply payloads, including card
  text downloaded from the internet and household chats: exactly the attacker-written text the plan
  says agents never read.
- Attack path: a card from a public card site carries an instruction block; a household chat puts
  it in the proxy log; an agent asked to look at why SPM was slow yesterday reads the log and
  follows it.
- Control: either move the household instance under `spm` with the same log split (more work,
  later), or state in C2 and AGENTS.md that the household log is agent-readable attacker text and
  that only the validating digest may be read, with the proxy log path added to the Claude Code
  `permissions.deny` read rules in the managed file (cheap, enforced by the harness, not
  discipline).
- Cost: one sentence plus one deny rule now; an account move later if wanted.

## Non-blocking findings and build requirements

1. **Flatpak Chrome does not read the host policy directory** (verified: inside the sandbox
   `/etc/opt` does not exist; the host's is at `/run/host/etc`). Replace the sprint 1 "check" with
   "install the RPM"; the Flatpak's own policy path is uid 1000-writable and is not a control.
2. **Set `disableClaudeAiConnectors: true` in the user settings today.** The connectors into
   Zosazin's Google account are still attached at HEAD. Zero cost, closes the gap before sprint 1.
3. **`llm-t` is missing from the `StandardOutput`/`StandardError` list in 4.6.** Add it; also
   `--no-slots`, no `--metrics`, and a build check that the only key-free routes are the health
   routes.
4. **The digest reader should not run as root.** It parses `spm`-written hostile bytes; a parser bug
   would be `spm` to root. Root-owned script, dedicated unprivileged account, group read on the two
   files, `python3 -I`.
5. **The brief's hash is not pinned anywhere** (the brief changed on 2026-12-01). A hash in a uid
   1000-writable plan is weak anyway: audits should read the root-owned copy, and each audit record
   should state the hash it read.
6. **Persistence list:** add `~/.gitconfig`, repository `.git/hooks` and `core.hooksPath`,
   `~/.config/environment.d`, hashes of `~/.local/bin` and `~/bin`. Move the user `CLAUDE.md` to the
   same-day list; keep auto-memory weekly.
7. **`tailscale status` on aiserver** shows peer hostnames and logins, tester-chosen under the
   fallback. Bounded (DNS label); do not pipe the output into an agent.
8. **Tester notice:** "the owner's household shares the model server" is outdated after C19 (the
   GPU is shared, the server is not); add that the access log keeps their Tailscale address 90 days.
9. **Wipe sequence:** name rotated and compressed archives of the content log and the access log;
   confirm the nightly configuration backup excludes the `/srv` tester tree in the restore test.
   Swap is zram only (verified), so no disk residue.
10. **Managed settings file:** the Linux path is `/etc/claude-code/managed-settings.json`; sprint 1
    verification should include the status command showing the managed source.

## Already good enough

The event log design (root-created, append-only attribute, root-rotated, raw file owner-only,
validating reader with fixed keys, enums, ranges, length cap, drop-and-count, hostile-line test on
the file, re-run on reader or schema change). Access log fields all fixed, numeric or an address.
Marker test coverage and re-run rule. Journal ACL, coredump, ABRT, Postgres logging. Snapshot
split, baseline-accept, dead-man alive, SSH fatigue rule, half-hour monthly upkeep. C11 order of
operations. The admin password rule and the polkit cancel rule. Section 8 and C10 as narrowed.

## Verified versus judgement

Verified: HEAD `e102eda`; uid 1000 in `wheel` and `input`; journal ACL; ABRT and coredump units
active; no `/etc/claude-code`, no coredump drop-in; Flatpak Chrome 157 with `filesystems=host-etc`,
`/etc/opt` absent inside the sandbox, host `/etc/opt/chrome` holds only native-messaging hosts;
Antigravity's cookie and account files exist (names only); swap is zram only; Wayland session;
SPM console handler (`proxy/core/logger.py` 72-76), `basicConfig` (`proxy/main.py` 26), 233 logging
calls in `routes.py` with raw headers and payload (1735-1736), backend messages (3009), reply text
(4226, 4251); `spm/digest.py` quoting (132, 142, 246) and database reads; `spm/report.py`; owner
crontab digest at 07:00; Claude Code settings reference and managed-settings docs; Tailscale
configuration audit log scope and API key lifetimes; Chrome managed policy directory.

Judgement: that an agent can use a Chrome cookie database while the keyring is unlocked; that
shared-in peers appear in `tailscale status`; that the slots route can expose prompt text; the
ease of harvesting a console session for API-key creation.
