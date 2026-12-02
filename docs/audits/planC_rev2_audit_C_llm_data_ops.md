# Plan C rev 2, audit C: LLM risk, agent-written code, data, single-owner operation

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `6fa75cf`. Condensed record written by the
coordinating session. Owner decision on the blocking finding: pending.

**Verdict: FAIL, on one blocking finding, text-level.** Everything else is pass-with-changes
quality: the log split is the right design and the people side is well thought through.

## Blocking finding

**C-1. The event log's integrity rests on its writer, which runs in the untrusted domain.**

- 4.6 says `events.jsonl` holds no attacker-written string because the writer raises on anything
  else. The writer is agent-written SPM code running as `spm`, and the plan calls SPM untrusted
  (D34). The only consumers, the digest and any agent, trust the file.
- Attack path: a tester or key holder abuses an SPM bug to run code as `spm`, or trips a
  non-validated path, and appends a line of their own to the event log; the digest under uid 1000
  renders it; the owner's next Claude Code session reads the digest or the file. C8 is defeated in
  one hop with no second layer, and nothing notices.
- Control, all text-level: (a) validation on the reading side: the digest and any uid 1000 reader
  parse the event log with a strict schema (fixed key set, enum allow-lists, integer ranges,
  fixed-pattern strings, line-length cap) and drop and count anything else; the hostile-event test
  feeds a hand-written hostile line into the file, not only into the writer; (b) the file lives in
  a root-owned directory with the append-only attribute so `spm` cannot rewrite history; (c)
  cheapest: ask whether agents need the live event log at all. B7 puts agent debugging on staging
  with made-up data. Default the event log and digest to owner-only, read at the admin seat, and
  grant agent access only when a concrete need appears.
- Cost: one parsing function and one test; with (c), nothing.

## Non-blocking findings and build requirements

- **C-2. The household digest is an injection path today**, scheduled for part 2. Verified: the
  digest quotes claim text, self-update text, stance reasons from the database, warning text and
  character names; the crontab runs it daily into `logs/digests/`, which agents read, and the
  household proxy log (world-readable, 10 MB x 6) holds full request and reply payloads. Move "the
  household digest to the event digest or its cron stops" into sprint 2 or 3; it is agent
  containment, not tester work.
- **C-3. Claude Code's own configuration is an unnamed persistence surface (C12).** Retiring Hermes
  removes risk; it does not move it. All writable by uid 1000 and read on every session: the user
  settings (hooks run shell on tool calls), the user `CLAUDE.md`, the memory directories, plugins,
  skills, and about 30 `CLAUDE.md` and `AGENTS.md` files across the SPM repo and this repo's
  `.claude/agents/`. An injected session writes a hook or a memory line and steers every later
  session. Name it in section 1; add these paths' hashes to the root snapshot; review
  instruction-file diffs before every commit; keep the managed settings file root-owned.
- **C-4. C11 order of operations, small fixes.** "Confirm the copied token is dead" contradicts
  "excluding the credentials file"; say instead: confirm no session remains in her account's
  device list and that the credentials file is gone from `~/.claude` and `~/.claude/backups/`.
  Past transcripts may hold her mail and calendar content from connector use; say whether they are
  deleted from uid 1000 after the copy. Recovery codes: plan C says "apart from the backup key",
  the hardening plan says "with"; make them agree. Verified from this session's own tool list:
  connectors are still attached to agent sessions on this machine, so the "no untrusted text until
  the switch" rule is live and load-bearing.
- **C-5. Snapshot and push texts.** The tailnet device list carries attacker-chosen strings (the
  tester's device hostname). State that pushes and snapshot diffs are fixed strings plus counts,
  that the snapshot is root-only and read at the admin seat, never pasted into an agent, and that
  the tailnet read uses a read-only API credential. Push "N lines changed in <section>" daily when
  the diff is non-empty instead of waiting for the monthly read; include the `execve` audit hit
  count. Add uid 1000 persistence points to the snapshot: crontab, user systemd units (verified:
  several exist), autostart, shell rc, the C-3 paths. If SSH-session pushes exceed a handful a day,
  switch to new-source-only to avoid fatigue.
- **C-6. The marker test is point-in-time.** Re-run after every SPM update to the tester instance
  and after any nginx or unit change. Also search the digest output and the Claude transcripts.
- **C-7. Postgres logging.** Also pin `log_statement=none` and `log_min_duration_statement=-1`.
- **C-8. nginx access log.** The route-code `map` has a fixed `default`; `log_format` set at
  `http` level so malformed request lines use it too. Bind and config failures go to the journal,
  which uid 1000 leaves.
- **C-9. C10 and the PAM script.** The owner cannot judge a `pam_u2f` stack. Add "reviewed by a
  fresh security-architect run, not its author" to 4.7's `sudo` requirements. With that, the
  narrowed gate is sound.
- **C-10. Residual to write down.** uid 1000 has no egress control, so exfiltration by a
  prompt-injected agent cannot be noticed; this belongs in C2's accepted residual. Tell the tester
  that the event log (key id, session hash, counts) is kept after a wipe.

## Already good enough

The stream table in 4.6 and the closure list (unit stdout and stderr, journal ACL, coredump off,
console handler removed, forced-error marker test); `X-SPM-User` set by the front door and
`Authorization` blanked; the admin seat and the no-`su`-from-dev-session rule; the lockout page,
Apple recovery contacts and Zosazin's printed sheet; the wipe sequence (verified: the world engine
uses the same Postgres, `evennia_world/app.py` 222-231, so dropping the database and volume covers
it); the tester notice; the alive push from the root job.

## Verified versus judgement

Verified: `proxy/core/logger.py` console handler (72-76) and uvicorn tracebacks into the file
(104-111); `proxy/main.py` 26 `basicConfig` to stderr; `routes.py` 236 logging calls, headers and
payload (1735-1736), backend messages (3009), replies (4226, 4251), memory-check claims (5391),
player name (6379), `X-SPM-User` read at 3714; `spm/digest.py` quoting at 132, 142, 157, 230, 246;
`spm/report.py` sends redacted logs to a model (11, 224-352); uid 1000 in `wheel`; journal ACL;
`systemd-coredump.socket` active; Postgres log driver `journald`; nginx and pam-u2f not installed;
auditd active; Tailscale self untagged, `RunSSH` true; no hooks in the user settings today; no
managed settings file; credentials file 0600 under uid 1000.

Judgement: reader-side validation at a trust boundary is standard practice; notification fatigue is
the most common way a single-owner alert design fails; the connectors item in C-4 is the
highest-value item in part 1.
