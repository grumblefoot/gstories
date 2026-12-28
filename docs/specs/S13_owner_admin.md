# S13: Owner admin

Version 0.2 (draft), 2026-12-27. Status: scoping; background in
`findings/F1_architecture_patterns.md` (admin practices).

## 1. Purpose and boundary

The owner runs the service through a small set of fixed admin actions on a surface separate from
the users' one: manage the allowlist, revoke a key for abuse, delete an instance, wipe all, place
and release legal holds, and see service health. Every action is recorded off the host.

Host administration (shell, updates, rebuilds) is S6 and S8, not this spec.

## 2. Inherits

`00_context.md`; S9 (allowlist and keys); S10 (instance actions); S11 (holds, no content); S5
(alerts); S7 (edge access policies).

## 3. Assets and attackers

Protects: control of the whole service (an attacker with admin actions can lock out users or wipe
data), and users' privacy (admin must not become a way to read content).
Attackers: A10 (anyone trying the admin surface), A9 (a stolen session), A6 (a tricked agent).

## 4. Requirements

The admin surface
- **S13-R1** Admin actions MUST be on a surface separate from users' (its own hostname or route
  and its own access policy), reachable only by the owner's identity with a hardware key. Admin
  runs under its own deploy identity, storage and credentials; the portal (S9) can't read or call
  any of them.
- **S13-R2** Admin sessions MUST be short. The admin surface MUST reject any edge sign-in token that
  doesn't show a hardware-key sign-in made within the last few minutes (N set in the environment)
  for every destructive or sensitive action (block, lift a block, approve a user's proof
  key, delete, wipe all, allowlist change, legal
  hold). The owner enrols two hardware keys, so losing one doesn't lock them out.
- **S13-R3** Admin MUST offer only these fixed actions: add or remove an allowlisted user; block
  a user for abuse (revokes the key and stops new ones, S10-R7) or lift the block; approve
  a user's new or changed proof key (S10-R4); delete an instance; wipe all; place or release a legal hold; view health,
  usage counters, flags and the audit log. No shell, no database view, no content view, no
  free-form commands.
- **S13-R4** Wipe all MUST need an explicit typed confirmation as well as the fresh sign-in.
- **S13-R10** Admin commands to the host (block for abuse, lift a block, approve a proof key, delete, wipe all, place or release a
  hold) MUST be signed with a key only the admin surface holds, travel by the S7-R12 channel, and
  be refused by the host without a valid signature (S10-R1). The portal's credential can't issue
  them.

Records and alerts
- **S13-R5** Every admin action MUST be written to an audit log kept off the host (at the edge or
  another store the host can't change), with who, what, which id, when and outcome; no content.
- **S13-R6** Each sensitive action MUST alert the owner through the alert channel, so an action
  the owner didn't take is noticed.
- **S13-R7** The alert channel MUST be a single, fixed destination; the host's alert sender has
  its own identity, which may reach only that destination (S5-R4).
- **S13-R8** The "daily report missing" check MUST run off the host, so a failed host still
  raises the alert.

Agents
- **S13-R9** No agent holds admin credentials or acts on the admin surface.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S13-C1 | R1 | The admin surface refuses users, unauthenticated requests and the owner without the hardware key. |
| S13-C2 | R2, R4 | Each sensitive action asks for a fresh hardware-key sign-in; wipe all also needs the typed confirmation. |
| S13-C3 | R3 | Only the listed actions exist; no route returns content or runs arbitrary commands. |
| S13-C4 | R5, R6 | Each action appears in the off-host audit log and raises an alert; the host can't edit the log. |
| S13-C5 | R7 | The alert sender's identity can reach only the alert destination. |
| S13-C6 | R8 | With the host off, the missing-report alert arrives. |
| S13-C7 | R1, R10 | Using the portal's credentials, wipe all, block, lift a block, proof key approval, delete and hold release are refused by the host; with the admin signature they work. The portal's identity can't read admin storage. |

## 6. Interfaces

- **Uses S9:** allowlist and key records. **Uses S10:** delete and wipe. **Uses S11:** holds.
- **Offers to S5:** the alert destination.

## 7. Open decisions

- Where admin runs (most likely at the edge, beside the portal, under its own access policy).
- The alert channel (for example email or a push service) and the off-host store for the audit log.
- Whether destructive actions get a short undo window.

## 8. Changelog

- 0.2 (2026-12-27): block and lift-block replace "revoke" (R3, R10), because revoking a key alone no
  longer keeps a user out (S10 0.2).
- 0.1 (2026-12-18): first draft, from the D6 review of the spec set (must-fix 5) and common admin
  practice (F1).
