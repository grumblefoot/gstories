# S10: Instance lifecycle

Version 0.2 (draft), 2026-12-27.

## 1. Purpose and boundary

S10 creates, stops and deletes the per-user SPM instances (S1) and their data, and records which
key reaches which instance, on fixed commands from the portal (S9) and on its own schedule. It also wipes everything when the
owner asks.

**Not its job:** deciding who may have a key (S9), checking keys on requests (S3).

## 2. Inherits

`00_context.md`; S1 (what an instance is); S9 (commands); S3 (routing records); S5 (host).

## 3. Assets and attackers

Protects: users' data (kept while active, gone when it should be), the host, capacity.
Attackers: A9 or a taken-over portal sending commands (S9-R11), A8 (a user trying to reach or keep
another instance), A1 at volume (creating instances to exhaust the host).

## 4. Requirements

Commands
- **S10-R1** MUST accept only fixed commands with well-formed ids, by the S7-R12 channel:
  - from the portal: create (instance and first key), issue (a key for an instance without a valid
    one), renew, replace, revoke, delete (the user's own), status;
  - admin commands, only with a valid admin signature (S13-R10): block a user for abuse, lift a block,
    approve a user's proof key, delete any, wipe all, place hold, release hold.
  Anything else, or an admin command without the signature, is refused and logged.
- **S10-R2** Commands MUST be idempotent and MUST NOT let the caller choose images, settings,
  paths, resources or any instance parameter.
- **S10-R3** MUST cap the number of instances (total and per user: one) and the rate of creates
  and of deletes, so a flood of commands can't exhaust the host or wipe many users at once; a
  burst of deletes alerts the owner.

Lifecycle
- **S10-R4** Create MUST make a fresh, empty instance with new secrets of its own (including its
  scheduler-gate credential and storage encryption key), from the pinned SPM build (S8) and the S1
  settings. S10 is the authority on which user owns an instance and which key hash reaches
  it. A user has one instance and at most one valid hash. A new hash is recorded only for the
  instance of the user who asked, and a recorded hash MUST NOT ever move to another instance.
  Commands that create, issue, replace or renew a key, or delete data, MUST carry the user's own
  proof, bound to that one command, used once and short-lived, that S10 can verify without
  outside access and the portal can't make (for example a passkey signature over the command). A
  sign-in token alone is not enough: the portal sees one on every visit and could reuse it. Revoke
  needs no proof, since it only closes access. What S10 uses to check the proof (for example the
  user's passkey public key) MUST be enrolled and changed only by a way the portal can't use alone,
  such as an owner-approved step (S13). Replacing or revoking a key changes no data.
- **S10-R13** The host MUST keep, for each key hash, its instance, expiry and revoked state, and
  give them to S3. Revocation is one-way: a revoked or deleted hash never becomes valid again.
  The host applies expiry by its own clock (S5-R19) and accepts a renew only before its own
  expiry (an expired key is not restored; the user makes a new one). If it can't pull records from the
  edge for longer than the S3-R4 bound, S3 stops accepting new requests until it can.
- **S10-R5** When a key expires or is revoked, it is refused and its instance may stop, but the data
  stays. A new key for that user reaches the same instance. Data is deleted only by R6.
- **S10-R6** Delete (by the user, by the owner, or at the end of the retention period, S11-R15) MUST stop the instance at once
  and destroy its storage encryption key, volume, secrets, gate channel and routing record within
  a stated bound (default: immediately; at most 24 hours), so the data can't be recovered, even
  from the disk (S11-R7), and the space is reclaimed. No backups of user data exist. A legal hold
  (S11-R16) blocks deletion of the held instance only.
- **S10-R7** The owner MUST be able to delete any instance, or all of them, at any time, and to
  block a user immediately on abuse: the key is revoked and no new key is issued to that user until
  the owner lifts the block. The data then follows S11's rules.
- **S10-R8** MUST stop an instance after it has been idle for a set time (default 30 minutes),
  keeping its data, and MUST start it again on S3's wake signal. The waking request waits until
  the instance is ready, within a recorded start bound, or gets "starting, retry". The number of
  instances starting at once MUST be capped, and the host MUST be shown (by test) to have memory
  for the maximum instances plus the model.
- **S10-R12** Starting an instance MUST NOT bypass any S1 protection: a woken instance is checked
  the same as a newly created one.

Safety
- **S10-R9** MUST run with only the rights it needs, through a privileged helper that performs a
  fixed set of operations (create, start, stop, delete an instance and its encrypted volume). It
  can't read instances' data, and it reaches only the S7-R12 command channel and S3's wake
  signal.
- **S10-R10** MUST log every lifecycle event as enumerated values (instance id, event, time,
  outcome), with no user content, keys or raw command text.
- **S10-R11** After any create or delete, the instance set on the host MUST match S9's records; a
  regular reconcile finds and reports differences (an instance with no
  allowlisted user, a valid key with no instance, a user with two instances). An instance with no
  valid key is normal.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S10-C1 | R1, R2 | Unknown commands, extra parameters, malformed ids and commands from anywhere but the portal's channel are refused and logged. Repeating a command changes nothing. |
| S10-C2 | R3 | Creates past the caps are refused; the host stays within resource bounds. |
| S10-C3 | R4 | A new instance is empty, passes S1's checks and has secrets different from every other instance. A command pointing an existing hash at another instance is refused. Create, issue, replace, renew and delete commands without the user's proof, or with a proof that is old, already used, another user's or made for another command, are refused. The portal's credential alone can't enrol or change what the proof is checked against. Replace keeps the instance's data unchanged. |
| S10-C4 | R5 | With a shortened clock for testing: at expiry the key is refused and the data is unchanged; a new key for that user reaches it; at the end of the retention period the instance and data are deleted within the delete bound. |
| S10-C5 | R6, R7 | A user blocked for abuse can't get a new key by any portal action until the block is lifted. After delete, nothing of the instance remains on the host (database, files, secrets, routing record), within the bound. The owner's wipe all leaves no instance except held ones, which it reports. |
| S10-C6 | R8, R12 | An instance idle past the set time is stopped with data kept; the next valid request starts it within the recorded bound and is answered; the woken instance passes S1's checks. |
| S10-C7 | R9 | S10's identity can't read instance data; the helper accepts only its fixed operations; S10 reaches only its listed channels. |
| S10-C8 | R10, R11 | Every event is logged without content or keys; a planted mismatch is found by the reconcile. |
| S10-C9 | R13 | A forged record that un-revokes a key or extends an expiry is refused; a renew after the host's deadline is refused; with the pull channel blocked past the bound, new requests are refused. |
| S10-C10 | R3 | A burst of deletes past the cap is refused and alerts the owner. |

## 6. Interfaces

- **Expects from S9:** commands on the control channel.
- **Offers to S3:** routing and key-state records (key hash, instance id, local channel, running or not, expiry, revoked), owned by the host.
- **Expects from S5:** a way to run isolated instances with resource limits.

## 7. Open decisions

- Delete bound (default: immediately, at most 24 hours; S11 may require shorter).
- Idle time before stopping (default 30 minutes).
- Capacity target: fewer than 10 users, all possibly active at once (owner, 2026-12-18); the cap
  in R3 is set from that per environment.

## 8. Changelog

- 0.2 (2026-12-27): the instance belongs to the user, not the key (owner): replace and revoke keep
  the data (R4), expiry stops the key only (R5), deletion is by the user, the owner or the retention
  period (R6). Because a new key can now reach existing data, key and delete commands carry proof
  the portal can't make (R4; tied to the command after the plan E7b review). Revocation for abuse also blocks new keys (R7), which would otherwise
  reopen the same data; R1 and R11 follow.
- 0.1 (2026-12-18): first draft from the owner's service model.
