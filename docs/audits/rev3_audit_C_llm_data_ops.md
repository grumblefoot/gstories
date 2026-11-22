# Round 2, audit C of plan 01 rev 3: LLM risk, data handling, single-owner operation

Date: 2026-11-21. Auditor: `security-architect` agent (Fable), independent of the other auditors
and of round 1. Condensed record written by the coordinating session.

**Verdict: PASS WITH CHANGES. No blocking finding.** The containment design bounds what injected
text can do. Six plan edits should be made before the human review.

## Non-blocking findings and build requirements

**N1. Four places where attacker text reaches the host outside the 4.7 agent rule.**

- The `gst-model` log: on the host's unencrypted disk, outside both validators, absent from 4.12,
  never wiped.
- The VM serial console: the playbook's root pattern (agent writes a script, owner runs it, agent
  reads the log) would carry a compromised VM's console output to an agent.
- Cloudflare watch raw data: API responses carry free strings, including connector metadata
  chosen by whoever runs a rogue connector, and tester emails.
- Plan 02 steps 5 and 6: section 7 constrains the capture but not the replay; dev SPM logs
  payloads into the dev tree, where a coding agent can read them.
- Control: class all four as content. Model-server verbosity set so no prompt text is logged, and
  the marker test searches that log too. The console never goes through the script-and-log
  pattern. The watch stores hashes and emits enums. Capture and replay use only cards the owner
  wrote.

**N2. No sanctioned way to debug the VM without agents.** A non-engineer will bring an agent into
the VM, or paste journal text, the first time SELinux or podman fails. Control: a staging VM from
the same release disk, with no tunnel and synthetic data only, where agents may work; the
production VM is rebuilt before any third-party text enters it; a code-built typed debug bundle;
incident evidence is never given to an agent. Cost: memory and a second passphrase.

**N3. Alert noise and attacker-driven wear.** Alert 4 fires on benign client behaviour, and a key
thief can page the owner nightly. Alert 3 locks down on "any change", including connector
reconnects and the owner's own edits. A canary key obtainable without VM compromise is a remote
kill switch. About 1.2 requests per second exhausts the free Worker quota daily. Control: push
alert 4 only for a new country combined with out-of-window use, the rest to the digest; lock down
on alert 3 only for Worker hash, route, Access policy or identity provider, or an extra
connector; canaries only where reading them implies VM compromise; the paid Workers plan; the
48-hour re-arm prints the digest so it is a review.

**N4. Wipe and lifecycle claims overstate.** The front door's content log cannot live in the
per-stack volume and its wipe is a plain delete. The key store is unspecified; a key file leaves
the same residue as the data. Plan 02's message hashes are content-derived and in no table.
Retention timers do not run while the VM is off. Lockdown's "kept as evidence" conflicts with
D7's immediate wipe. The runbook does not say that old volumes are not re-attached to a rebuilt
VM. Control: erase a LUKS keyslot rather than delete a file; tell testers "unreachable at once;
residue protected by disk encryption"; add the missing rows.

**N5. The release path proves presence, not review.** Agents wrote the code being signed. Host
components (model-server build, the watch, the host validator, the release script) are outside
4.11. Building from a clean clone is load-bearing: the image's ignore file allow-lists `config/`,
and an untracked provider file there holds private-range URLs and two non-empty key fields, which
a working-tree build would ship. Control: build from a fresh clone, print the commit list and
diffstat, fail on files not in the tag, put host components on the same path, make it one command.

**N6. Audit gate.** Design made after the gate (prototype results, plan 02's tag parser and
history matcher) is not re-audited. D28 lets a non-engineer accept a blocking risk. Control: a
delta audit for design changes; the human engineer sees accepted risks and the build-requirement
register, and looks again before phase 6.

**SPM prerequisites: right but not sufficient.** Add:

- Prerequisite 4 names the routes: `/v1/memories/archive`, `/reconstitute`, `/stats`,
  `/v1/imports*`, `/`, `/health`, the `/admin` page and the `/proxy/ui` mount.
- Bulk import is triggered by any first request on a new session with more than 10 messages
  (`proxy/api/routes.py:1104`); under history matching each mismatch re-embeds the history. Cap it.
- The in-VM embedding service is shared across testers and absent from 4.3 and the budgets.
- The sleep cycle runs in-proxy at 04:00 by default; under D20 stopped stacks never consolidate.
- Character names from prompt text create tables at runtime
  (`proxy/core/sensory_filter.py:43`). Cap characters per stack; the role needs DDL, not superuser.
- Prerequisite 7: SPM must ignore `X-Session-ID`, `X-Chat-ID` and body fields, which are used raw
  today, including in an archive file name.
- Prerequisite 3 cannot be a switch: about 420 logger calls, several with content, plus SPM's own
  rotating log file, which must live in the stack volume.
- Model output can carry a markdown image URL that leaks chat text when the client renders it.
  Tester notice; consider stripping image links.

**Tests to add:** fuzz the host validator; repeat the log-leak test through the real edge; test
retention with a faked clock; drill a TOTP reset; extend the wipe test to the front-door and
access logs.

## Contradictions and wording

- Plan 02 carries a chat ID in the tag line; section 7 says tag values are never identifiers.
  Say: HMAC with a per-stack secret, then use as the session key.
- Plan 02 puts translation in the gateway, but the front door has no per-tester storage. Matching
  state must live in the stack.
- 4.8 locks down on alert 3; D22 does not. (D29 was recorded while this audit was running.)
- The 4.7 table omits the `gst-model` log.
- Section 3 says `tier_manager.py:83` is unsanitised; in the current source the function calls
  the sanitiser at its top.
- "Five kinds" of alert hides about nine conditions.
- Phase 0 revises the plan on a prototype result but does not re-audit it.

## Sound, do not rework

Separation instead of sanitising, with the twice-validated typed log; network-less pods, a Unix
user per tester, random stack IDs; request rebuilding at the front door and scheduler; fail-closed
edge, generic failure text, offline provisioning; in-person TOTP, hardware-key SSH, no internet
admin interface; no backups; the capture conditions. Injection inside SPM is contained: every
state table is keyed by session, so a poisoned card stays in its own chat.

## Verified versus believed

Verified in the SPM source: identity precedence; the route list and bulk-import trigger; the
f-string SQL sites outside the admin routes (every identifier traced goes through the sanitiser
or `%I` quoting); the in-proxy sleep cycle; the Containerfile (root, unpinned pip, curl); the
ignore-file allow-list; no subprocess, eval or pickle in `proxy/`. Verified locally: SELinux
enforcing, the sysctl values, the listeners, zram-only swap. Not settled by documentation:
whether llama-server logs prompt text by default; whether WAF custom rules run before Workers;
whether a Worker route has a fail-closed setting (this auditor found it documented only for Pages
Functions; audit A of the same round reports it verified for Worker routes). Believed: alert-noise
rates; storage residue; that the owner will bring agents into the VM; that the paid Workers plan
removes the daily cap.
