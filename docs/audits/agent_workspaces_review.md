# Agent workspaces draft 1: single security-architect review

Date: 2026-12-05. Reviewer: one `security-architect` run (part 1 addition; not the part 2 gate).
Reviewed: draft page "Agent workspaces and isolation" (scratchpad, uid 1000-writable) and the
proposed `managed-settings.json` (W1 to W3 only). Brief and steering were read from uid
1000-writable copies (sprint 1 not landed).

## Verdict: FAIL (4 blocking)

1. **Blocking.** Plan 4.7 sets `allowManagedPermissionRulesOnly`, which makes the research
   workspace deny list and the build repos' ask rule inert; the proposed managed file also omits
   the 4.7 keys. Fix: one merged managed file (4.7 keys + W1 to W3 + `ask: ["WebFetch"]`); start
   research with `claude --tools "WebFetch,WebSearch"` and test it under managed-only rules.
2. **Blocking.** Cross-session messaging (on by default) lets a research session message a build or
   audit session directly. Fix: managed deny `SendMessage`, `ListAgents`; `crossSessionInbound:
   "refuse"`; `disableRemoteControl: true`.
3. **Blocking.** The Bash sandbox leaves Unix sockets open without the optional seccomp filter
   (`@anthropic-ai/sandbox-runtime`): session D-Bus (`systemd-run --user`), podman, ssh-agent,
   VS Code IPC. Fix: install the filter, `failIfUnavailable: true`, deny reads of `/run/user/1000`;
   first trial test: `socat` to the session bus fails inside the sandbox.
4. **Blocking.** Sandbox reads the whole filesystem by default. Fix: `denyRead: ["~/"]` with
   `allowRead` for the repo, plus managed `Read` denies naming `~/.git-credentials`,
   `~/.claude/.credentials.json`, `~/.claude.json`, the Chrome profile, `~/.gemini`,
   `~/.antigravity*`, keyrings.
5. Research deny list misses `Monitor`, `Workflow`, `LSP`, `SendMessage`, `ListAgents`,
   `EnterWorktree`, `CronCreate`, `mcp__*`; the `--tools` allow-list fixes the class. Start
   research with `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` so memory cannot leak via fetch URLs.
6. A domain allow-list does not stop exfiltration (GitHub, PyPI, Anthropic API accept attacker
   credentials); the sandbox's job is keeping secrets unreadable. Say so (C2 residual).
7. The Claude Code extension binaries are uid 1000-writable. Set `allowUnsandboxedCommands: false`
   from day one; add the extension binaries to the snapshot hashes.
8. Antigravity is uncovered until dev containers; until then review-only, terminal auto-execution
   and browser agent off (setting names unverified); add its settings to the snapshot.
9. GitHub: fine-grained HTTPS tokens (contents and pull requests only, <=90 days), not deploy keys;
   revoke the existing `~/.git-credentials` token first; branch protection on private repos needs
   GitHub Pro or higher.
10. Managed file: use `Skill(skill:schedule)`; a bare `WebFetch` ask does not cover Artifact reads.

Section 9 answers in brief: research needs the tool allow-list, messaging denies and memory off;
the build ask rule is only a tripwire until it lives in the managed file and the shell is
sandboxed; no host Unix sockets for SPM tests (use a test-owned Postgres socket dir); a dev
container needs its own revocable `claude setup-token` token, and GitHub stays unconnected to
claude.ai; GGUF intake must first load new models under the sandboxed `lemonade` account (Jinja
chat templates, CVE-2024-34359), pin revisions, no agent reads model cards; the owner restates
W1 to W6 in the plan, installs the managed file from a reviewed copy with its hash recorded, and
the brief moves to a managed agent in the same sprint.

# Round 2: draft 2 (2026-12-06), same reviewer

Owner decisions before draft 2: research fetches always prompt; Antigravity moves to its own
section; GitHub stays free (agents hold no write credential, owner pushes from the admin account);
`@anthropic-ai/sandbox-runtime` approved.

## Verdict: FAIL (4 blocking, all mechanical)

Round 1 findings 1 and 2 closed; 3 closes once the filter is installed root-owned and the socket
test passes; 4 closes with the fixes below.

1. **Blocking.** Managed `Read(/home/...)` paths match nothing: a single leading `/` is relative to
   the settings source. Fix: `//` or `~/` paths, plus `blockReadsOutsideWorkingDirectories`.
2. **Blocking.** The combined file dropped plan 4.6's deny paths (household SPM logs and digests,
   SillyTavern data). Fix: carry them over with SPM `.env`, as `//` paths.
3. **Blocking.** Sandbox block lacks its locks (`allowManagedReadPathsOnly`,
   `allowAllUnixSockets: false`, `allowManagedDomainsOnly`); allowRead must be absolute and name
   the SPM folder, not the SillyTavern parent, with denyRead on SPM `logs/` and `.env`.
4. **Blocking.** `excludedCommands` in dev-writable user settings takes commands out of the sandbox
   and no managed lock covers it. Fix: managed `Edit` denies on the user settings files,
   `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`, and a third failure test. Cost: the owner's `!` commands
   run sandboxed.
5. Pin `bwrapPath` and `socatPath`; install the filter as root.
6. Admin push flow cannot read the 0700 dev home; use a `git bundle` handoff, verify, review the
   diff through the stripping viewer, push `FETCH_HEAD` without checkout.
7. Check every GitHub credential from the phone (keyring sign-ins, OAuth apps, SSH keys, tokens).
8. `strictKnownMarketplaces` empty; list installed plugins.
9. `WebSearch` into `ask`; trial checks the docs-list fetch still prompts.

Verified: `--tools` survives `allowManagedPermissionRulesOnly` and `disableSideloadFlags`; the
memory-off variable outranks `autoMemoryEnabled` (so only the directory pin matters).

Draft 3 applies all nine.
