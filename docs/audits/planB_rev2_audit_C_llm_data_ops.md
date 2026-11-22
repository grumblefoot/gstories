# Plan B rev 2, audit C: LLM risk, agent-written code, data, single-owner operation

Date: 2026-11-22. Auditor: `security-architect` agent (Sonnet), independent of the other auditors;
did not read plan A or earlier audit records. Audited commit `169b820`. Condensed record written
by the coordinating session. Owner decisions on the blocking findings: pending.

**Verdict as given: PASS WITH CHANGES, with 2 blocking findings.** Under the plan's own gate
(section 9) a round with a blocking finding does not pass, so this counts as a fail. The auditor
calls both findings cheap to fix in the text.

## Blocking findings

**B-1. Third-party components that see every tester's text sit outside the baseline.**

- The baseline fingerprints trusted-core source directories only. The `llama-server` recipe
  (upstream pin, patches, build flags, hardening script), the `cloudflared` pin, the embedding
  runtime and the podman pin are not listed, yet a release builds and installs them and the owner
  approves them from a summary.
- Attack path: a foothold on aiserver edits a patch or build flag in the next tag. The owner
  cannot judge the difference and approves. The altered `llama-server` sees every tester's
  prompts after invites; a magic string from a key holder makes it emit earlier prompts. The
  reply filter only neutralises markup.
- Contradicts section 8: "after invites only through code the engineer has fingerprinted".
- Control: put each pin (source hash, patch set, flags, build script) in the baseline, verify
  upstream hashes on the phone as for model files, add them to the engineer's review list.
- Cost: one entry each and a small review.

**B-2. The pre-invite period is never reset, and the baseline binds source trees, not what is
installed.**

- "What remains" in 4.9 says unreviewed code runs "inside the VMs". Wrong: phase 3 runs the
  model filter, `gst-link` and `gst-cloud` on the host and switches the tunnel on before the
  engineer's review. Cloudflare tokens, the tunnel credential and the TOTP-encryption key exist
  by then.
- Attack path: unreviewed code approved under a "not reviewed" label copies tokens or the tunnel
  credential out through allowed routes, or plants state on the data disk. Phase 6 installs
  reviewed code, but stolen secrets and planted state remain.
- Control: entry to phase 6 needs a clean slate: VM disks rebuilt from baseline-matched
  artifacts; tunnel credential, all tokens, the deploy key and the TOTP-encryption key reissued;
  Cloudflare files redeployed. The daily self-check compares installed artifact fingerprints with
  the baseline, not only the baseline file.
- Cost: about a day, once.

## Non-blocking findings and build requirements

1. "Typed fields" in the debug bundle, alerts and operational log must be closed enums or
   integers. A pattern-limited string can still carry an instruction. Error codes must not be
   free strings from SPM.
2. The content viewer strips control characters inside the VM, so VM root can bypass it. Strip
   on the host side; operator SSH as a forced-command viewer, not a shell; nothing displayed from
   the VM is typed at the host.
3. Debug-bundle stick: "never plugged back" conflicts with "new or wiped stick". Require a new
   stick each time, enforce with USBGuard default-deny, or retype the small bundle by hand.
4. The phone holds the Cloudflare and registrar sessions and receives alerts. Rule: no agentic
   assistant, mail summariser or connector on that profile or mailbox.
5. Corner-cuts caught: remote access added, baseline edits, skipped re-arm, unpatched components,
   `sudo` timeout. Not caught: key left plugged in, touching without reading, paraphrasing
   content to an agent, stick reuse, reflexive re-arms on false positives. Keep the soak
   mandatory; consider a 72-hour re-arm.
6. Typing about 20 hashes invites abbreviation. Use one root hash over a manifest, or an
   engineer-signed manifest. Prefer SHA-256 over SHA-1 tree hashes.
7. Plan 02 tag line: accept only at one fixed position and only once; strip but never parse
   look-alikes inside card text.
8. Reply-filter corpus: add bare `www.` autolinks, reference-style link definitions and entity
   forms.
9. SPM prerequisite gaps: exclude the `digest` command and its cron from the release; bind the
   world engine (21 unauthenticated routes) to loopback only; per-pod random database
   credentials, because the code falls back to defaults.
10. The engineer needs a total size budget and an agreed turnaround; the 7-day patch rule and
    "pause until reviewed" depend on it.
11. Data lifecycle: activation acknowledges a versioned tester notice; retention runs only while
    the VM is up, so a long pause overruns 30 days and the notice should say so; no plan for
    illegal content found in chats; a recovery runbook for losing both Cloudflare keys or the
    phone.
12. Plan 02 capture: `ptrace_scope` is 0 on aiserver, so a process under the daily uid can attach
    to the owner's shells. Read captures from a separate console login. Low harm.

## Contradictions and wrong statements

- 4.9 "inside the VMs" (see B-2).
- 4.5 classes the model-server log as content; the 4.7 table says "no prompt text" and the
  content list omits it.
- 4.7 "wiped stick" against "never plugged back".
- Plan 02 calls `X-SPM-Card` "card text or identity". In the source it is a hash of the speaking
  character's card fields, limited to a safe character set; without it card-change intake is
  off. Dropping it is a product decision.
- Section 3's "about 28 f-string SQL lines in 13 files" could not be reproduced (about 17 in 8
  by a different pattern). The prerequisite "list every site" is the right fix.

## Sound, do not rework

The no-agent testbox and console-only admin; separating content from typed fields; the key split
and zero-timeout `sudo`; the safe-failure defaults (48-hour re-arm, kill switch, edge key
expiry); the release VM with stream-only outputs; SPM as untrusted with traffic rebuilt both
ways; the residual statements and the tester notice; plan 02 section 7.

## Verified versus believed

Verified in the SPM source: 38 admin and 7 `/v1` routes; no Unix-socket code; identity body
fields; the bulk-import worker; subprocess use in three modules; a deterministic gate before the
world engine (supports prerequisite 9); the `ptrace_scope` value on aiserver. Believed: the
`llama-server` tamper path, autolink behaviour, the SHA-1 concern, operator fatigue. Not
verified: the sleep-cycle default, the logging-call count, client rendering. Cannot assess:
Cloudflare behaviour, the SELinux socket policy, GPU and driver behaviour, legal exposure.
