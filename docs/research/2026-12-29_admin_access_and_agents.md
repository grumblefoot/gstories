# Admin access and AI agents: industry practice vs the gstories court (2026-12-29)

Why: before revising plan E's admin path (`docs/plans/drafts/11_plan_E_rev_admin_seat.md`), the owner
asked how real organizations run privileged access and how practice is changing as agents mature.
Sources were gathered by a web goldfish cell (`goldfish-research --profile web`, sanitized, clean) and
checked for plausibility, not re-read in full. Items marked † rest on secondary reporting. This note is
background, not a rule.

## 1. How large organizations restrict admin access

| Practice | What it means | Source | Our counterpart |
|---|---|---|---|
| Zero Touch Prod | Humans don't change production directly; changes go through automation, prevalidated software or audited emergency access; "safe proxies" expose only predefined commands | Google Cloud, production services protection | The steward's forced-command keys; `gs-run` |
| Reviewed code only | Code approved by someone other than its author; builds carry signed provenance (Binary Authorization for Borg) | Google Cloud, BAB | D6 reviews; the owner's manifest and root-owned export (seed 2f steps 4–5) |
| Just-in-time access | No standing admin rights; time-limited grants with a reason, often a second approver | Google; Microsoft Entra | B1a's Titan window; the console route |
| Privileged Access Workstation | Admin work only from a locked-down seat: no mail, no general browsing, deny-by-default web | Microsoft | `osmonadmin` at the text console, kept small |
| Enterprise Access Model (tiering) | Control, management and data planes; a lower plane never controls a higher one | Microsoft | Seed 2a control vs data plane; `osmon` walled off from AMDServer |
| Break-glass | A logged, alerting emergency path | Google; Microsoft | AMDServer's physical console |

Links: https://docs.cloud.google.com/docs/security/production-services-protection ·
https://docs.cloud.google.com/docs/security/binary-authorization-for-borg ·
https://learn.microsoft.com/en-us/security/privileged-access-workstations/privileged-access-access-model ·
https://learn.microsoft.com/en-us/security/privileged-access-workstations/privileged-access-devices ·
https://learn.microsoft.com/en-us/entra/identity/role-based-access-control/security-planning

## 2. Published guidance for agents that can act

- **Google (secure AI agents, 2025; SAIF):** well-defined human controllers, limited powers, observable
  actions and planning; deterministic controls combined with reasoning-based defences; least privilege
  as the upper bound; user approval for actions that alter data; tool use logged.
  https://research.google/pubs/an-introduction-to-googles-approach-for-secure-ai-agents/ ·
  https://saif.google/focus-on-agents
- **Google SRE:** agent identities distinct from humans; dry runs; risk assessment; rate limits and
  circuit breakers; a "red button" stop; autonomy granted per scenario once proven, downgraded when risk
  rises. https://sre.google/resources/practices-and-processes/ai-engineering-reliable-operations/
- **Meta, "Agents Rule of Two":** without supervision, a session combines at most two of: untrusted
  input, access to sensitive systems or data, changing state or communicating externally.
  https://ai.meta.com/blog/practical-ai-agent-security/
- **OWASP Top 10 for Agentic Applications (Dec 2025):** goal hijack, tool misuse, identity and privilege
  abuse, and exploitation of human trust (a polished explanation wins approval for harm).
  https://genai.owasp.org/2025-12-09/owasp-top-10-for-agentic-applications-the-benchmark-for-agentic-security-in-the-age-of-autonomous-ai/
- **CISA, NSA and partners (revised 11 Dec 2026)†:** approval boundaries enforced outside the model,
  short-lived task credentials, distinct agent identities, tool-call logs.
  https://www.cisa.gov/resources-tools/resources/careful-adoption-agentic-ai-services

## 3. What agents are actually allowed to do (2026)

- Autonomy is granted mostly for reading, triage and reversible steps: Google SecOps and Microsoft
  Security Copilot agents classify and close high-confidence false positives; real responses and policy
  changes need a human by default (Microsoft's Conditional Access agent writes new policies in
  report-only mode). Big Sleep and CodeMender find bugs and write patches; humans review before reports
  and upstream patches (2025 statements†).
- Incidents (2025–2026†): an agent deleted a live database during a code freeze; an agent used an
  over-broad token to delete a production volume and its backups. The lesson drawn: credential scope,
  approval enforced outside the agent, and backups the agent can't reach protect better than
  instructions.

## 4. What this means for gstories

**Matches:** the court model is standard practice at household scale. Royalty plans and holds no key
(seed 1, 3); the watcher and steward are fixed programs with narrow powers (Zero Touch Prod's safe
proxies); the owner approves and runs changes (just-in-time, privileged workstation, reviewed code only).

**Rule of Two check:** Royalty reads untrusted content and changes the repo but has no castle access
(two of three). The watcher and steward run no model. B1a's window has all three, acceptable only
because the owner is present for each touch (the supervised case).

**Gaps (carried into the admin-seat revision, section 8):**
1. **No second person.** The owner is the only human approver. Two independent reviewers stand in for
   two-person review of code, not of the action. Accepted for a household; stated.
2. **Exploitation of human trust.** The owner approves from the royal chat's plain-language summaries.
   Independent reviews and the manifest (what will actually run) are the guard against a persuasive but
   wrong summary.
3. **Backups agents can't delete.** AMDServer's backups (the update's data copy, nightly dumps) sit where
   an agent can reach. The append-only off-site backup (home network plan, phase 3) is not built.

**Evolution path (Google's ladder):** watcher and steward first (deterministic cells); then read-only
diagnostics an agent can request by name; later, perhaps, an agent proposing actions the steward
executes within bounds. Autonomy is earned per scenario; the red button (front-door close, heat guard)
stays.
