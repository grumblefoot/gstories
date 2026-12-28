# S11: Data and privacy

Version 0.3 (draft), 2026-12-27. Applies to every piece.

## 1. Purpose and boundary

gstories collects only the data needed to run the service. It never views users' content unless
the user asks, keeps nothing longer than it must, and deletes data as soon as it is safe and lawful
to do so. The service is designed so that the operator has no routine access to users' content:
what gstories doesn't collect or can't see, it can't lose, misuse or be made to hand over.

**Setting (owner, 2026-12-18):** a privately owned server, shared unpaid with friends and family;
not a business; in Washington state, USA; abuse means immediate revocation. gstories keeps only
the legal minimum of data and deletes it as soon as the law allows.

This spec states the engineering requirements. It is not legal advice; the legal points it
depends on are listed under open decisions for review by someone qualified.

## 2. Inherits

`00_context.md`, and every other spec (each piece's data must meet this one).

## 3. Data the service holds

Anything not in this table MUST NOT be collected.

| Data | Why | Where | Kept until |
|---|---|---|---|
| Allowlisted email address, and the identity provider's account id once signed in | sign-in | edge (S9) | the owner removes the user |
| Invite record (email, date) | who was invited | edge (S9) | the owner removes the user |
| Which user owns which instance | access (S10-R4) | edge and host | the instance is deleted, or the owner removes the user |
| What a user's proof is checked against (for example a passkey public key) | key and delete commands (S10-R4) | host | the owner removes the user |
| Key hash, expiry, revoked state | access (S3, S10-R13) | edge and host | the key is replaced, revoked or expired, plus default 30 days |
| Devices a person's sessions and key were used from (network address) | spotting a stolen session or key (Gatehouse R24, R25) | host | the session ends; for a key, with the key record |
| Usage counters per key | fair sharing and safety limits (S3) | host, shown on dashboard | end of the period plus a short margin (default 7 days) |
| Concurrent-use flags | misuse review (S3-R7) | host | default 30 days |
| Security logs (sign-ins, refusals, lifecycle and admin events, firewall drops, admin logins): enumerated ids, times, outcomes, no content | defence and incident response | edge and host | default 30 days |
| Instance data: chats, memories, world, cards the user sent | the roleplay (S1) | that instance only | the user deletes it, the owner removes the user or wipes, or the retention period ends (R15). Replacing, revoking or expiry of a key doesn't delete it |
| Bug report the user chooses to email | fixing the bug | the owner's email, read by hand | the bug is closed plus default 30 days |
| SPM event log (typed, no prose) | debugging without content | inside the instance's encrypted volume | with the instance |
| Token counters per key | fair sharing, ceilings (S12) | host | end of period plus 7 days |
| Daily reports and alerts | health | owner's alert destination | default 30 days |
| Off-host admin audit log | accountability (S13) | off-host store | default 1 year |
| Legal hold and exception records | legal duty | off-host store | hold released plus the legally required time |
| Edge provider's own logs | provider-side security | edge provider | the shortest retention the provider allows |

Third parties that see data, and must be named in the privacy notice: the edge provider
(Cloudflare: it terminates the encrypted connection, so traffic, including chat text, passes
through it in readable form), and the identity provider (for example Google: sign-in).

## 4. Requirements

Collect less
- **S11-R1** Pieces MUST collect only the data in section 3. No analytics, tracking, fingerprinting,
  advertising, or third-party scripts on the portal beyond sign-in.
- **S11-R2** Logs and counters MUST NOT hold content (chat text, cards, memories), keys, tokens, or
  full IP addresses beyond what the edge's own security needs and S11-R8 allows. Identifiers in
  logs are key ids or hashes, not emails, where the purpose allows.
- **S11-R3** Users' data MUST NOT be used for anything but serving that user: no training, no
  analysis, no sharing, no sale.
- **S11-R4** The downloadable SPM release MUST NOT report anything back to gstories (no telemetry,
  no update checks to gstories without the user's choice).

Don't look
- **S11-R5** No one, operator included, views a user's content as routine. The only exceptions:
  (a) content the user chooses to send in a bug report, limited to what they send; (b) a
  documented legal obligation, recorded with date and reason. Each exception is logged.
- **S11-R6** The host MUST NOT offer the operator a tool or route that shows instance content
  (no admin dashboard over users' data, no content search). Instance data is reachable only by
  that instance.

Delete for real
- **S11-R7** Deleted instance data MUST be unrecoverable, including from the disk. Every file an
  instance makes (database, write-ahead logs, temporary files, state, event log) MUST live inside
  that instance's own encrypted volume; swap MUST be off or encrypted; deleting the instance
  destroys its volume key, so the volume can't be opened again.
- **S11-R8** Every row in section 3 MUST be deleted automatically when its "kept until" passes.
  A regular job checks and reports anything overdue.
- **S11-R9** There MUST be no backups of instance data. Configuration backups hold no user data.
- **S11-R10** When the owner removes a user, all their data (email, invite, key, instance, usage,
  flags) MUST be deleted within the S10 delete bound, except security logs, which age out.
- **S11-R11** A full wipe of the service (the owner's right at any time) MUST leave no user data on
  the host or the edge, except instances under a legal hold, which it reports.

Tell users
- **S11-R12** The portal MUST show a privacy notice before the first key: what is collected (section
  3), why, how long, who else sees it (the edge and identity providers), that content passes
  through the edge provider, that content isn't viewed unless the user sends a bug report, that
  there is no export, and how to ask for deletion.
- **S11-R13** Users MUST be able to delete their own data at any time (S9 delete), and ask the
  owner to remove them entirely.

Retention and legal holds
- **S11-R15** Instance data MUST have a retention period, set by the owner and shown to users, after
  which it is deleted automatically. It MUST be set before anyone outside the internal test gets
  access (section 7). Until then data is kept until the user deletes it or the owner removes or
  wipes it. Legal retention is met only by a legal hold (R16), not by this period.
- **S11-R16** There MUST be a way to place a legal hold (S13-R10): when the law requires specific
  data to be preserved (for example a valid preservation request), the instance is frozen: stopped,
  its key refused for serving, no writes, and deletion by expiry, the user, the owner or a wipe
  all blocked for that instance only (a wipe all skips it and reports it). No one reads it except
  to hand it over as the law requires. Each hold is recorded (what, why, until when). On release
  the instance returns to its normal lifecycle: it is deleted if a deletion was asked for or fell due
  during the hold, otherwise it resumes. Nothing else is kept "just in case".

Bug reports
- **S11-R14** There is no bug-report feature inside the service. Users email what they choose to
  the owner; the owner reads reports by hand, never through an agent with tools (context, section
  5), scrubs any keys, and deletes the report on schedule.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S11-C1 | R1 | An inventory of every store on the edge and host matches section 3, with nothing extra. The portal loads no third-party resources beyond sign-in. |
| S11-C2 | R2 | Canary chat text, a canary key and a test email are absent from all logs and counters (checked by count). |
| S11-C3 | R4 | The downloadable release, run with network monitoring, makes no connection to gstories. |
| S11-C4 | R5, R6 | No route, tool or account on the host shows instance content to the operator; the exception log exists. |
| S11-C5 | R7 | An inventory shows no instance-derived file outside its volume; swap is off or encrypted. After delete, the volume key is gone and the volume can't be opened; a canary is absent from a raw read of freed storage. |
| S11-C6 | R8 | With a shortened clock, every data type is deleted on schedule; a planted overdue item is reported. |
| S11-C7 | R9 | No backup or snapshot contains instance data. |
| S11-C8 | R10, R11 | After removing a test user, nothing of theirs remains but aged-out security logs; after a full wipe, no user data remains. |
| S11-C10 | R15 | A retention period is configured and shown to users, and the S10 clock test uses it. |
| S11-C11 | R16 | A held instance is stopped and refuses its key; expiry, user delete and wipe all skip it (wipe all reports it); no read of its content happens; on release it is deleted if a deletion was asked for or fell due during the hold, otherwise it resumes. |
| S11-C9 | R12, R14 | The notice is shown before the first key and covers each listed point; the service has no bug-report feature, and the notice says to email the owner. |

## 6. Interfaces

Every spec's stores and logs are listed in section 3; a new store needs a change to this spec
first.

## 7. Open decisions

- **Legal review** by someone qualified, before go-live, for a private, unpaid, friends-and-family
  server in Washington state: which laws apply (federal, Washington; GDPR or similar if any user
  lives where it applies); whether any law requires routine retention of user content or logs
  (if so, it is met by holds, R16, not by the retention period); whether the retention defaults are
  lawful, what the operator must do on a lawful request or on learning of illegal content, and the
  wording of the terms and privacy notice. "Reasonable deniability" here means the design keeps
  the operator from holding or seeing content; it doesn't remove legal duties.
- Minimum age (for example 18+) and a content policy for the hosted model, stated in the terms.
- Retention defaults (7 and 30 days above).
- **The retention period for instance data (R15)**, and whether it counts from last use or from
  creation. The owner plans two tiers later: about 30 days for free users, longer for premium users
  (2026-12-27). Out of scope for now.
- Where bug reports are kept and how the owner reads them safely (context, section 5).

## 8. Changelog

- 0.3 (2026-12-27): adds the devices sessions and keys were used from.
- 0.2 (2026-12-27): instance data follows the user, not the key (owner; S10 0.2). R15's grace period
  after key expiry becomes a retention period, whose length is open.
- 0.1 (2026-12-18): first draft from the owner's privacy policy (collect only what's needed, never
  view without a request, delete as soon as safe and lawful, no export).
