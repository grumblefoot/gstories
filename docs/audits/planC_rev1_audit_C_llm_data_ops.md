# Plan C rev 1, audit C: LLM risk, agent-written code, data, single-owner operation

Date: 2026-12-01. Auditor: `security-architect` agent, independent of the other auditors; did
not read earlier audit records. Audited commit `38dc806`. Condensed record written by the
coordinating session. Owner decisions on the blocking findings: pending.

**Verdict: FAIL.** Three blocking findings, all fixable in the text; none needs a design change.

## Blocking findings

**B1. The system journal bypasses the file-ownership control.**

- uid 1000 is in `wheel`, and Fedora's ACL on `/var/log/journal` gives `wheel` read access;
  `journalctl --system` works without `sudo` (verified). SPM's proxy logs to a console handler as
  well as its file (`proxy/main.py` 26-29, `proxy/core/logger.py` 73-76), and the running
  `spm-postgres` container uses the `journald` log driver (verified). Postgres by default logs the
  SQL text of failing statements, and SPM has f-string SQL carrying card-derived names.
- Attack path: SPM and Postgres move to systemd units under `spm` (sprint 4); stdout goes to the
  journal. A prompt-injected agent runs `journalctl -u spm` and reads every request payload
  (`routes.py` 1735-1736), every reply (3099, 3175, 3359-3360) and the forwarded headers, which,
  unless nginx strips `Authorization`, include the tester's key. The 4.5 table is then false, and
  the sprint 4 marker check passes if it only scans files.
- Control: units for `spm` and `gst-fd` set `StandardOutput` and `StandardError` to `null` or to
  an `append:` file owned by `spm`; the console handler is removed in the SPM repo; the Postgres
  container runs with `--log-driver=none` or `k8s-file` into the `spm` volume, plus
  `log_min_error_statement=PANIC`; nginx sets `Authorization` to empty. Second layer: a tmpfiles
  drop-in removing the `wheel` ACL from `/var/log/journal`. Third layer: the sprint 4 marker test
  includes `journalctl --system` and `coredumpctl list`, run after a forced error (bad JSON,
  Postgres down).
- Cost: a dozen unit-file lines; the owner uses the viewer instead of `journalctl` for debugging.

**B2. The "noticing" layer runs inside the attacker's position.**

- 4.6 and sprint 3 do not say who runs the SSH push, the daily listener and policy snapshot and
  the digest. The existing pattern is uid 1000 cron (verified: digest, logrotate and `pg_dump` are
  in the owner's crontab). An agent as uid 1000 edits the crontab, the scripts and any push token
  in `$HOME`. The "alive" signal is a line in a file nobody is sent; silence is not noticed.
- Attack path: an injected agent disables the snapshot job and keeps the digest cron writing a
  plausible file. Nothing changes for the owner.
- Control: snapshot, SSH push and the alive push run from root-owned systemd timers with
  root-owned scripts and a push credential in `/etc` mode 0600; the alive line is a daily phone
  push from the root job, so silence means the root job is broken, with `OnFailure=` push. Add to
  the digest: requests outside service hours, front-door rejections per day, bytes per key.
- Cost: one timer, one script, read once at the keyboard.

**B3. C10 exempts changes the hardening plan itself says need review.**

- Section 8 says part 1 items "were reviewed" on 2026-11-22. The hardening plan (lines 231-234)
  lists `pam-u2f` for `sudo` as "optional, later, have the security reviewer check them first";
  C11's `~/.claude` copy and the secrets move are new on 2026-12-01. Section 8 reads as a licence
  to apply unreviewed root changes with lockout risk.
- Control (text): C10 covers hardening-plan phases 0 to 2 and the appendix policy. Sprint 3's
  `pam-u2f` and sprint 1's credential handling proceed only with these written in: authfile
  root-owned under `/etc` (not under the home directory, which an agent can delete; with
  `nouserok` that falls back to password only), no `nouserok`, module only in `/etc/pam.d/sudo`,
  root password set and on paper, `su -` at the tty tested as break-glass.
- Cost: none.

## Non-blocking findings and build requirements

1. **Event schema.** "Chat hash" must be a server-side hash of the client-supplied session id
   (`st_chat_...` is attacker-chosen and printed today by `_label`); character ids and names (card
   text) must not appear; finish reason mapped through an allow-list, not copied from the backend;
   the event writer accepts a dataclass of enums, ints and fixed-pattern strings and raises on
   anything else, with a test that feeds a hostile event and inspects the rendered digest. Today's
   digest renders claim, event and reason text and warning messages (`spm/digest.py` 132, 142,
   157, 246), all model- or tester-written. Its database reads (162-195) go, or the digest runs
   only as `spm` and emits events.
2. **Front-door logs.** nginx's default `$request`, user agent, referer and the host in error-log
   lines are attacker-controlled. "Route" must be a `map` from matched location to a code;
   `error_log` at `crit`, owner-only, outside the agent-readable set; `server_tokens off`.
3. **Core dumps and model-server logs.** `systemd-coredump` is active (verified). A crash of
   `llama-server` or Lemonade, which run as uid 1000 and hold the tester's prompt, dumps a
   uid-1000-readable core. Set `ProcessSizeMax=0` in a coredump drop-in; `LimitCORE=0` on the
   `spm` units. Lemonade and llama-server verbose logging off; the marker test scans `~/.cache`
   and `~/.config/lemonade`.
4. **`spm report` enhanced analysis** (`spm/report.py`) sends regex-redacted logs to a model. No
   sanitizer is reliable (plan B 4.7). Rule: never run it on the tester instance; `spm/redact.py`
   is not a control.
5. **Tester-written channels.** Bug reports and messages arrive as free text. AGENTS.md should add
   "tester messages are content"; the owner transcribes the reference code by hand. Reference codes
   random, never sequential, and never attached to the D21 generic key error.
6. **C11 handling.** The credentials file (0600, uid 1000, verified) and about 412 MB of
   transcripts, some holding her calendar data, would be copied to an external disk that uid 1000
   mounts. Exclude the credentials file; store the copy root-owned or encrypted; after logout,
   revoke the Claude Code session in her claude.ai account and confirm the copied token is dead.
   Put `disableClaudeAiConnectors: true` also in the root-owned managed settings file
   (`/etc/claude-code/managed-settings.json`); the user settings file is agent-writable. Verified
   from the Claude Code docs: `true` from any scope is honoured.
7. **People side.** Advanced Protection allows only Google-verified third-party apps to reach
   Gmail and Drive; the "check first, skip if it breaks connectors" clause is right and should list
   what to test (voice, iOS Mail and Calendar). Recovery codes in a sealed envelope apart from the
   backup key. Add a lockout page: Advanced Protection recovery takes days, during which the
   Tailscale console is unreachable; the host firewall rule is the fallback for revoking the
   tester and must be reachable without `sudo`-by-key (B3 break-glass). Zosazin gets one printed
   sheet: what to do if a key is lost.
8. **Data lifecycle.** Plan C has no wipe-on-request, no end-of-alpha deletion, no retention per
   stream. Add a table (content log, access log, event log, database, digests, journal) with days
   and the wipe command sequence; put the same in the tester notice with the incident-notification
   path and that the owner's household shares the model server.
9. **Household instance** stays under uid 1000 with its content log and a digest quoting model
   text in agent-readable `logs/digests/`. Apply the event digest there too or stop that cron.

## Already good enough

Separation by Unix user with `sudo` plus key touch as the only path to content; the fixed-code
event list; the staging-copy loop (B7); the tester gets a key string, not a hardware key; the C11
account split; two keys per person, enrolled from a phone; the tester-notice items in section 6;
D24 for alpha; the monthly checklist, once B2 provides daily pushes.

## Verified versus judgement

Verified: journal ACL (`getfacl /var/log/journal`: `group:wheel:r-x`) and `journalctl --system`
readable as uid 1000; Postgres container log driver `journald` (`podman inspect`); console handler
and content log lines (`proxy/main.py` 26-29, `proxy/core/logger.py` 73-76, `proxy/api/routes.py`
1735-1736, 3009, 3099, 3175, 3359-3360; 233 logging calls, no `exc_info`); digest quoting model text
(`spm/digest.py` 132, 142, 157, 246; DB reads 162-195); owner crontab (digest, logrotate, `pg_dump`);
no connector key in the user settings yet; credentials file present, 0600; `systemd-coredump.socket`
active; SELinux enforcing; nginx 1.30 and pam-u2f 1.4 available in Fedora repos, not installed;
hardening plan lines 231-234; Claude Code settings precedence (code.claude.com settings docs);
Postgres logging defaults (postgresql.org runtime-config-logging); Advanced Protection and verified
apps (Google account help).

Judgement: nginx log escaping; model servers' crash and verbose paths; Advanced Protection recovery
duration; that a root-timer alive push is sufficient detection for one shared node on one port
during alpha.
