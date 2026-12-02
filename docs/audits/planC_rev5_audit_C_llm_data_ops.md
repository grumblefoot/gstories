# Plan C rev 5, audit C: LLM risk, agent-written code, data, single-owner operation

Date: 2026-12-02 (started 2026-12-01, interrupted by a usage limit, resumed). Auditor:
`security-architect` agent, independent of the other auditors; did not read earlier audit records.
Audited commit `a071251`. Brief read: the repository copy of `.claude/agents/security-architect.md`,
sha256 `ee67a0ce…28f67428d009b`. Condensed record written by the coordinating session. Owner
decisions on the blocking findings: pending.

**Verdict as given: PASS WITH CHANGES, with two blocking findings.** Under section 8 a round with a
blocking finding does not pass, so this counts as a fail. Both findings are text-level and cheap.
The log design in 4.6 is now sound; the remaining weaknesses are in owner-side sequencing and one
overstated control.

## Blocking findings

**C-1. Sprint 1 types a root password into the dev session while agents run.**

- 4.7 says sprint 1's root work (firewall allow-list, managed settings) uses a password that is
  retired when `admin` is created. Retiring the password does not retire what was done with it.
- Attack path: a prompt-injected Claude Code or Antigravity session (both run as uid 1000, which is
  still in `input` and `wheel`, verified) captures the password from the terminal prompt or the
  keyboard device, adds a root cron entry or a unit under `/etc/systemd/system`, and sprint 2's
  snapshot then baselines that as normal.
- Control: sprint 1's root work runs at a text console (VT switch) with no agent harness process
  alive, and its first action removes uid 1000 from `input`; before the sprint 2 snapshot is trusted
  as a baseline, root's crontab, `/etc/sudoers.d`, `/etc/pam.d`, `/etc/systemd/system`, every
  `authorized_keys`, `/etc/ld.so.preload` and `rpm -Va` are read once at that console.
- Cost: one evening's ordering and a sentence in 4.7 and sprint 1.

**C-2. The household-log deny rule is described as enforcement; it is a tripwire.**

- 4.6 says the `permissions.deny` read rule makes the harness refuse the read rather than relying on
  discipline. Verified against the Claude Code permissions documentation: `Read(path)` deny rules
  apply to the built-in file tools, best-effort to search tools, and in Bash only to redirections
  and recognised commands; the documentation says a Bash rule is not a security boundary around the
  program. Interpreters, other utilities, the compressed archives and Antigravity entirely are
  unaffected. The owner's C2 acceptance rests on this sentence.
- Control: reword to "refuses the usual tool forms; the file stays readable to any uid 1000 process
  and to Antigravity", and add the cheap real reduction: when the SPM log split lands (a prepare
  item, the same code the household runs), the household instance runs its content loggers (the
  four content markers, verified in `spm/redact.py` and `routes.py` 1735, 3009, 4226) at WARNING,
  and the existing digests, which quote claim, reason and warning text (verified in
  `spm/digest.py`), move under root with the archives.
- Cost: one SPM flag, one move.

## Non-blocking findings and build requirements

1. `tailscale status` is readable from the dev session without sudo (the daemon socket is 0666;
   run as uid 1000). After the share it shows the tester's chosen hostname and login to any agent.
   Hostnames are DNS labels, so the injection capacity is small but nonzero. Name it in C2 and in the
   tester notice; nothing cheap blocks it.
2. Auto memory is written by the agent without a permission prompt and gets only a weekly count.
   `autoMemoryEnabled: false` exists as a settings key (verified). Set it in managed settings, or
   accept it in writing as the one unmonitored same-day steering channel.
3. The managed settings keys all exist (verified). The file is `/etc/claude-code/managed-settings.json`
   (absent today); deny paths in it must be absolute or home-anchored, not the relative form
   AGENTS.md uses; add `syncClaudeAiSkills: false` and `syncClaudeAiPlugins: false`; verify with the
   status command and the doctor command.
4. `/etc/pam.d/polkit-1` does not exist on this Fedora; the packaged file is under `/usr/lib/pam.d`,
   and `pam_u2f` is not installed. A file in `/etc/pam.d/` overrides it, so the plan works, but the
   sprint 2 script creates the file rather than editing one, and the desktop polkit agent's handling
   of the touch prompt (it may show nothing and wait) is tested with the root console open.
5. The Tailscale client login need not happen on aiserver: the login URL can be opened on the
   phone, as the plan already does for Claude Code. That shrinks C18's "must be used on aiserver" to
   Antigravity and games. Add `RemoteDebuggingAllowed: false` to the Chrome policy (a DevTools driver
   cache exists on the box).
6. Digest cross-check: SPM can forge well-formed events. Have the reader print requests at the front
   door (access log) against turns in the event log per key, so a silent SPM shows as a mismatch.
   Run the C16 address check under the same unprivileged reader account as the digest.
7. Snapshot coverage: add `/etc/sudoers.d`, `/etc/pam.d`, `/etc/passwd` and `/etc/group`, root's
   crontab, all `authorized_keys`, the SELinux mode, the Chrome policy file and the udev rule. Marker
   test: add Antigravity's state directories and the Chrome Flatpak leftovers under `~/.var/app`.
8. 4.9: the wipe omits the root snapshot's retained tailnet device lists and Tailscale's own share
   and audit records (third party). State both in the notice as kept.
9. Household SillyTavern data under uid 1000 (cards and chats, including cards imported from the
   internet) is the same class of text as the household SPM log; add it to the AGENTS.md sentence
   and the deny rule.
10. Section 8 still points audits at the repo brief; 4.6 says the root-owned copy. Align, and have
    the owner keep the passing revision's commit hash off the machine, since `docs/audits/` and git
    history are uid 1000-writable.
11. The user journal remains readable by uid 1000. Correct for the tester stack (system units,
    output to null); note that the household Lemonade user unit's output is agent-readable until
    sprint 3.

## Already good enough

Root-created append-only event file; validating reader under its own account with `python3 -I`;
fixed-string-and-count rendering; hostile-line test with re-run rule; marker test set; console
handler removal (verified needed); Postgres logging pins; ABRT and coredump closure; journal ACL
drop-in; front-door access log of fixed codes only; `error_log` at `crit`; `spm report` named as
owner-rule-only (verified it reads log tails and sends to a model); C18's residual as now written,
honest, including Antigravity's session and Google monitoring at zero; key handling and recovery;
the lockout page; the dead-man alive check; split snapshot with baseline-accept; fatigue rule; C10
narrowing; the tester notice.

## Verified versus judgement

Verified: plan C rev 5, AGENTS.md, README.md, plan B 4.7, playbook and hardening plan; SPM
`spm/digest.py`, `spm/redact.py`, `spm/report.py`, `proxy/core/logger.py`, `proxy/main.py`,
`proxy/api/routes.py` logging calls; `id`; `getfacl /var/log/journal`; ABRT active; no
`/etc/claude-code`; Chrome Flatpak present and RPM absent; `tailscale status` as uid 1000 and the
daemon socket mode; PAM directories; `pam_u2f` not installed; owner crontab; the SPM `logs/`
directory (proxy log 0644, digests present); Claude Code settings, permissions and settings-reference
documentation. No log content, credentials or chat text printed.

Judgement: the severity of C-1, the covert-channel note in finding 6, the hostname injection
estimate, the polkit prompt behaviour; the Chrome `RemoteDebuggingAllowed` policy name from memory.
