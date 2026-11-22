# Round 4, audit C of plan 01 rev 5: LLM risk, agent-written code, data, single-owner operation

Date: 2026-11-21. Auditor: `security-architect` agent (Sonnet), independent of the other auditors
and of earlier rounds. Condensed record written by the coordinating session.

**Verdict: PASS WITH CHANGES. No blocking finding.** Findings 1 and 2 are the closest; each is a
short addition that should be in the plan text before the engineer sees it.

## Non-blocking findings and build requirements

1. **Cross-tester exposure through our own shared parts is not stated.** The front door,
   scheduler, exporter, viewer and stack helper each touch every tester's plaintext. A parser or
   logic bug in the front door, which holds the sockets to every stack and sets identity itself,
   could return another tester's data. A memory-safe language is named for the model filter and
   `gst-link`, not for the front door, scheduler or portal. Control: a memory-safe language for
   every hostile-input parser; bind each connection to one stack before parsing the body; a
   tenancy test that tries to confuse key and stack under concurrency; state the residual in 4.2
   and the tester notice.
2. **Supply chain through the dev VM, with an approval the owner cannot meaningfully give.** An
   injected agent could commit a subtle backdoor to the trusted core; the touch approves a
   summary the owner cannot judge; tests written from the plan will not catch a backdoor; the
   reviewer is another agent. After invites, changes ship on agent review alone until the next
   batch reaches the engineer. Where the signed tag is made is unstated. Control: the tag is made
   only on the admin account from an admin-owned clone; the release command prints the full
   trusted-core diff since the last engineer-reviewed tag, labelled "no human review"; after
   invites, trusted-core changes are security fixes only, with a line cap per release; the
   agent-review-only window is written into 4.11 as an accepted residual.
3. **The wipe guard has no alert.** Wipes appear only in the daily digest, so the one-hour cancel
   window cannot work. Every wipe request should push at once; more than one in an hour should
   trigger lockdown.
4. **Failures of the daily check have no signal**, and the 4.9 items are checked once. The most
   likely corner cut is re-adding `sudo` to the daily account. Re-run the 4.9 and host-separation
   checks daily; a failure or a missed check is an alert; add the missed check to the timers in
   signal 5; put the signal-to-kill-switch mapping in the fingerprinted core.
5. **The 48-hour re-arm can be scripted.** Require a hardware-key touch for it.
6. **The daily release-disk refresh is an unlisted host-root action** with no stated signer. Put
   it in the host-root core or make it manual.
7. **Rate rejects at the model filter could trip the kill switch.** Set the filter's rate caps
   above the scheduler's total budgets, or exclude rate rejects from signal 4.
8. **Resource and timing channels.** Charge the model restart to the tester who caused it;
   hard-cap the VM's memory and CPU from libvirt; state scheduler latency as an accepted timing
   channel; disable swap, hibernation and kdump inside the VM.
9. **Operator-side injection routes not named.** Tester reports and Cloudflare emails land in a
   mailbox; use a separate mailbox with no agent connector. 4.7 says agents read the operational
   log but no flow carries it to the dev VM: choose a manual copy or none. Chub's own injected
   prompt text makes capture contents content regardless of the card. "Tester material never
   enters staging" has no technical check.
10. **No test for prompt-injection containment.** With owner-written poisoned cards, show that
    poisoned memory stays in its stack, check the card-name-to-table-name route, and confirm the
    reply filter holds when the model emits exfiltration forms.
11. **The trusted core is too large for one reviewer as listed** (about 20 components). Set
    numeric line budgets and name the five that get the engineer's time: stack helper, model
    filter, `gst-link` validator, Worker, kill switch. Add to the core: the staging signing key,
    the key-hash publishing path, the build environment.
12. **Incident response relies on one person.** Name the engineer as the contact in advance,
    state the default "when in doubt, stay off", and test the phone alert path in phase 0.
13. **Operating burden.** Some patch deadlines mean a paused service while the owner is away;
    say so in the published service hours. Write down expected weekly minutes and check them.
14. **Audit gate.** Create the build-requirements list as a file, each item mapped to its phase,
    before the engineer sees the plan. Let auditors say "cannot assess".

## Contradictions and wording

- 4.7 says agents read the operational log; no flow supports it.
- "A request the scheduler passes is never rejected by the filter" is false for rate caps.
- 4.11 step 8 is a host timer that touches the VM, outside the host-root core.
- Daily checks include fingerprints, but no signal uses the result.
- The per-stack key and old header blocks can persist on copy-on-write storage: describe wipe as
  protected by the VM's disk passphrase, not as erased.
- "Memory-safe language" is stated for some parsers only.
- The signed-tag location is unstated.

## Sound, do not rework

Same bytes for every key failure and inactive keys rejected at the edge; the typed, twice-checked
log; no internet path for the VM with host-side drop counting; a kill switch independent of the
VM; network-less per-tester pods and per-tester encrypted volumes; request and reply rebuilding
including the cross-chunk filter; the model filter; the fail-closed timers; the staged rollout,
the soak and the weakened-build test; owner-written cards only.

## Verified versus believed

Verified: the plan text and its contradictions; the playbook's network section matches the plan.
In the SPM source, lightly: embeddings are fetched from a server over HTTP, so the per-pod
embedder is a separate process needing a socket transport; `subprocess` or `os.system` appears in
`spm/run.py` and `spm/diagnostics.py`, which prerequisite 8 must cover. Not verified: the other
prerequisites, the output gate, the stop-time consolidation. No local host checks and no web
research were done. Believed: a restart clearing GPU state; the front-door compromise path; the
rubber-stamp dynamic; the corner-cut predictions; shared blind spots among same-family auditors.
