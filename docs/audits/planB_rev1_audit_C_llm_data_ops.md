# Plan B rev 1, audit C: LLM risk, agent-written code, data, single-owner operation

Date: 2026-11-21. Auditor: `security-architect` agent (Fable), independent of the other auditors;
did not read plan A or earlier audit records. Condensed record written by the coordinating session.
Owner decision on the blocking finding: pending.

**Verdict: FAIL.** One blocking finding. The rest is build requirements and wording. The
tester-side containment design is sound.

## Blocking finding

**B-1. Nothing binds "what the engineer reviewed" to "what gets installed", so approval at the
console proves presence, not review.**

- The tag is signed on aiserver (no signing is configured there today). The owner approves a
  printed difference he cannot evaluate. The "tag the engineer last reviewed" has no stated home;
  if it comes from the repo, an agent can move it and the difference shrinks. "Security fixes
  only, capped in size" is a label the agent applies itself. `gst-cloud`, which enforces the
  key-hash cap and sends the alerts, is itself in the release. The Worker is not in the release
  list and its deployment route is unstated; the watch compares its hash to a stored value, not a
  reviewed one.
- Attack path: an injected agent on aiserver commits a small "fix" touching the front door and
  `gst-cloud`. The tag is signed, tests pass, the owner touches the key. The front door then
  accepts an extra key and `gst-cloud` publishes it without alerting. All testers' chats leave
  through the tunnel under the byte threshold.
- The stated residual ("an agent could plant a flaw before the engineer sees it") is not
  reasonable to accept after invites, because the fix is cheap.
- Control: a root-owned baseline file on the testbox, in the host-root core, holding the
  engineer-named tree hash for each trusted-core component and for the Worker script. The hashes
  reach the owner on paper or by phone, never through aiserver. After invites the launcher
  refuses any trusted-core component whose hash is not in the baseline; the SPM image stays free
  to change. An urgent flaw is answered by pausing the service, not by an unreviewed fix. The
  watch compares the Worker hash to the baseline. The plan states how the Worker, WAF and Access
  settings are deployed, and from which device.
- Cost: an engineer turnaround for every trusted-core change after invites, downtime while
  waiting, and a hash comparison at the console.

## Non-blocking findings and build requirements

- **Flow table incomplete.** Model weights (about 20 GB), the embedding model, container base
  images and build toolchains have no listed source. The likely corner-cut is a USB stick from
  aiserver. Add the flows, or a hash-checked carry procedure with hashes taken from upstream.
- **USB and hand-carry** have no stated medium, direction or procedure. Define one: a dedicated
  stick, the bundle written only by a launcher. No check catches a tired owner copying a content
  log; say so.
- **`gst-fetch`.** A lock file is agent-controlled and fetching source packages can run code.
  Wheels or vendored sources only, a read-only deploy key for one repository, no code execution
  at fetch.
- **Persistent VM root.** If the attacker entered with a tester's key, that hash is already seen
  and within the cap; only the byte counter remains, and it will not catch text. Add: the VM
  system disk is read-only or rebuilt from the release disk at every re-arm.
- **Links in replies.** A third-party card can make the model emit a link carrying memory in its
  address. Neutralise URL schemes during alpha; test auto-linking and link previews in the real
  clients.
- **A failed daily self-check is only a push alert.** A tampered host-root file or an SSH server
  appearing should be a kill.
- **Tester notice gaps:** exposure to an outside attacker, not only tester to tester; the
  software is written by AI agents and only partly human-reviewed; the owner can cancel a wipe;
  the notification service as a third party; clicking a link in a reply can send chat content to
  a card's author.
- **Incident runbook** covers rebuilding the VM only. Add the host-compromise case (reinstall the
  testbox) and when testers are told.
- **Operating burden:** three to four console visits a week. Failures fail closed. Likely
  corner-cuts: leaving the hardware key plugged in and touching without reading (not caught);
  enabling SSH (caught daily); debugging a testbox-only fault without an agent, which is the real
  pressure point. Plan for "stay off and call the engineer".
- **The trusted core is about 20 agent-written components.** Keep the line budgets; add
  `gst-cloud` and the front door to the engineer's priorities.
- **Tests travel in the same tag as the code.** Add the test tree's hash to the baseline.
- Phase 3 switches the tunnel on before the phase 5 engineer review: acceptable with fake testers
  only; state it. Phase 6 should require the engineer's written sign-off.
- **Audit gate.** Repeating rounds until agents pass tunes the plan to the auditors; the human
  review is the real gate. Accepted blocking risks should be countersigned by the engineer. The
  gstories repo has no commits and no remote, so the plans, the reviewer brief and the audit
  records have no integrity history and are writable by the audited agents. Commit them and give
  the engineer the hashes.
- **SPM prerequisites:** the list holds, with additions. No Unix-socket support exists yet. The
  image entrypoint uses `sh -c` and a launcher that spawns subprocesses, so a new entrypoint is
  needed. No data-marking exists in the prompt or card code. There is no stop-time consolidation
  hook. An empty embedding URL falls back to the model backend URL; pin it. Add: settings writes
  on a read-only root filesystem, and migrations at each boot.

## Contradictions and wording

- A malformed tag line gets "a separate fixed error" in plan B 4.2, placed under the Worker, but
  "the generic failure" in plan 02, with the front door parsing. The Worker should not parse bodies.
- Plan 02 keeps captures out of the owner's reach without sudo and replays out of agents' reach;
  plan B's staging copy on aiserver is where agents help. State which user runs staging and that
  capture replays stay outside agent reach.
- Plan 02 cites items plan B lacks: D26, a "country alert", plan 01 section numbers. Its header
  table omits `X-SPM-Card`, which SPM reads.
- 4.1 says "no development tools" on the testbox; 4.9 builds there.
- B1 says no agent ever runs on the testbox; the red team has an agent start from VM root.
- Section 3: the sleep cycle is disabled by default in the current source; the export route's
  "client-supplied path" could not be confirmed (the path was seen returned in a response header).
- "A mailbox no agent has a connector to" should also say it is never opened on aiserver.

## Sound, do not rework

The dedicated machine, console-only admin, no tailnet; rejecting the GPU alternative; one
network-less pod per tester with traffic rebuilt both ways and schemas by name; separation
instead of sanitising; the fail-closed edge, the 48-hour re-arm, the kill switch outside the VM,
the soak; keys, TOTP and windows, the delayed wipe, no backups; the model restart between testers.

## Verified versus believed

Verified in the SPM source: 38 admin routes, always included; the seven `/v1` routes; identity
from body fields; `X-SPM-Card`; the bulk-import threshold; the Containerfile (no non-root user,
`curl`, `sh -c` entrypoint); unpinned requirements; subprocess use outside `proxy/` only; no
Unix-socket code; the embedding URL fallback; the sleep cycle off by default; table names reduced
to a safe character set; the provider file is git-ignored, so a tag build excludes it; 463
logging or print calls; no tag signing configured; the SPM remote is a hosted git service. The
gstories repo has no commits and no remote. Believed: package fetching can execute code;
model-file parsing as attack surface; client link rendering; a byte threshold will not catch
text; the habituation risks. Cannot assess: prerequisite 9 end to end; router segmentation; the
Cloudflare unknowns; testbox hardware.
