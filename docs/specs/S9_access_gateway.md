# S9: User access gateway (portal and wall layer)

Version 0.2 (draft), 2026-12-27.

## 1. Purpose and boundary

The user access gateway is everything users touch at the edge: the portal (sign-in, dashboard,
keys, downloads) and the wall layer, which checks API keys before a request may enter the tunnel.
The portal is where invited users sign in at gstories.org. It runs at the edge provider, behind
the outer wall: nobody sees any page until they have signed in with an allowlisted email account.
Its dashboard lets a user:

- download an SPM release to run themselves;
- get one time-limited API key for the hosted service (one user, one instance, one key);
- see the key's expiry and their usage, and renew the key before it expires;
- replace or revoke the key, which keeps their instance and data;
- delete their data, which is a separate action.

The service is invite only, and the portal says plainly that gstories may delete and wipe the
service and any data at any time.

**Not its job:** serving chats (S3, S1), running instances (S10). It sends S10 only fixed,
narrow commands.

## 2. Inherits

`00_context.md`; S3 (reads the key records); S10 (carries out commands); S7 (edge); S8 (release
integrity).

## 3. Assets and attackers

Protects: the allowlist and users' sign-in details (personal data), key issuance, the control path
to the host.
Attackers: A10 (anyone at the sign-in page), A9 (a taken-over login), A2 (a signed-in user probing
the dashboard), A8 (a user acting on another user's key or instance).

## 4. Requirements

Who gets in
- **S9-R1** Only email identities on the owner's allowlist can sign in, enforced by the edge
  provider before any portal page or code runs. Not on the list: no page, no detail, no further
  reach. Invites are made only by the owner (S13). The portal MUST verify the edge's signed
  identity token itself (signature, audience, expiry) on every request, never trusting an email
  header alone.
- **S9-R2** Sign-in MUST go through an established identity provider (for example Google) with
  the identity checked against the allowlist by exact email. No portal-managed passwords. Users
  SHOULD be asked to have a second factor on their provider account.
- **S9-R3** The sign-in page MUST NOT reveal whether an identity is on the allowlist, and MUST
  limit attempts per identity and per source.
- **S9-R4** Sessions MUST be short-lived, bound to secure cookies (secure, http-only, same-site),
  and protected against cross-site request forgery; sensitive actions (issue, renew or replace a key,
  delete data) need a
  recent sign-in.

Keys
- **S9-R5** A user MUST have at most one key at a time. Making a new key revokes the old one
  at once. Replacing or revoking a key MUST NOT delete or change the user's instance or data.
- **S9-R6** Keys MUST be random with at least 128 bits of entropy and a recognisable prefix (so a
  leaked key is easy to spot and scrub), shown to the user once, and stored only as a hash. The
  portal can't show a key again. Keys are sent only in the Authorization header, never in a URL.
- **S9-R7** Every key MUST expire 30 days after issue or last renewal. Renewal keeps the same key
  value and is possible only before expiry and only after a fresh sign-in
  (re-authentication proves the user is still active).
- **S9-R17** Retired in 0.2 (recovery of an expired key during a grace period). After expiry the
  user signs in and makes a new key, which reaches the same instance.
- **S9-R18** The portal MUST NOT offer export or viewing of hosted data (S11).
- **S9-R8** A user MUST be able to act only on their own key and instance. Every action checks
  ownership on the server, never from what the browser sends.
- **S9-R9** Deleting data MUST be an action of its own, with its own confirmation, never a side
  effect of a key action. It MUST revoke the key at once and tell S10 to delete the instance and
  its data.

The wall layer
- **S9-R19** The wall layer MUST check each API request's key (by hash) before the request enters
  the tunnel, and MUST fail closed: on any error, timeout or provider limit, the request is
  refused at the edge, never passed through. It adds a separate edge credential that the host
  requires (S3-R1).
- **S9-R20** The wall layer MUST NOT log or read request bodies; it reads only the Authorization
  header and the route.

Control path to the host
- **S9-R10** Commands and records MUST move between the edge and the host by one defined channel
  (S7-R12): the host pulls a fixed set of commands (create, issue, renew, replace, revoke,
  delete, status) with an instance id, a key hash and, where S10-R4 asks for it, the user's proof,
  and nothing else. The host validates every command (S10-R1). No
  shell, file, or free-form parameters, and no inbound listener on the host for it.
- **S9-R11** A full takeover of the portal MUST NOT give the attacker more than those commands. In
  particular it can't point a key at a user's instance without that user's own proof for that
  action, which the host checks itself (S10-R4), and it gives no access to instances' data, the model, the host's shell or the household.

Downloads
- **S9-R12** Release downloads MUST be of a pinned, published SPM release, signed with a key that
  is not held at the edge, with instructions to verify the signature. The portal serves no other
  files.

Personal data and pages
- **S9-R13** The portal MUST keep only what it needs about a user (identity, key hash, expiry,
  instance id, invite record), and deletes it when the user is removed.
- **S9-R14** Pages MUST send standard protective headers (content security policy, no framing,
  no content sniffing, strict transport) and reveal no versions or internals in errors.
- **S9-R15** The portal MUST log sign-ins, failed attempts, key creation, renewal and deletion, as
  enumerated values only (event, key id, outcome, time), without keys, session tokens, raw
  request text or more personal data than needed.
- **S9-R16** The terms shown to users MUST state: invite only; one request at a time per key, and
  concurrent sending is flagged; keys expire after 30 days unless renewed by signing in again;
  replacing or revoking a key keeps the data; how long data is kept (S11-R15), and that deleted
  data can't be restored; the
  service is private and unpaid, and abuse means immediate revocation; hosted data can't be exported or
  viewed; for long-term storage, run your own SPM and own your data; gstories may delete and wipe
  the service and data at any time; the privacy notice (S11).

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S9-C1 | R1 | An identity not on the allowlist can't sign in; removing a user revokes the key and ends sessions within the bound. |
| S9-C2 | R2, R4 | Sign-in requires the chosen strong method; cookies carry the required flags; a forged cross-site request to make or delete a key fails; sensitive actions after the recent-sign-in window ask again. |
| S9-C3 | R3 | Responses and timings for listed and unlisted identities are the same; repeated attempts are limited. |
| S9-C4 | R5, R6, R7, R18 | A second key revokes the first; keys are long random strings shown once; the stored record holds only a hash. Renewal asks for a fresh sign-in and keeps the key. After replace, after revoke then issue, and after expiry then issue, the old key fails and the new key reaches the same instance with its data unchanged. No page or route exports or shows hosted data. |
| S9-C5 | R8 | User B, changing any id or parameter, can't view, renew or delete user A's key or instance. |
| S9-C6 | R9 | No key action deletes data; deleting data asks for its own confirmation. After delete, the old key is refused by S3 within the bound and S10 reports the instance deleted. |
| S9-C7 | R10, R11 | Only the fixed commands reach the host; malformed or extra parameters are refused by S10; a replace sent with the portal's credential but without the user's proof, or with another user's or an old proof, is refused; from the portal's identity, nothing else on the host or the household network is reachable. |
| S9-C8 | R12 | The release signature verifies with the published key; the signing key is not present at the edge. |
| S9-C9 | R13, R15 | Stored and logged data match the list; no keys or tokens in logs. |
| S9-C10 | R14 | Headers are present; errors are generic. |
| S9-C11 | R16 | The terms text is shown before the first key. |
| S9-C12 | R19 | With the wall layer forced to error or hit its provider limit, requests are refused at the edge and nothing reaches the host. A request sent to the host without the edge credential is refused by S3. |
| S9-C13 | R20 | The wall layer's logs contain no bodies; its code reads only the header and route (reviewed). |

## 6. Interfaces

- **Offers to S3 and S10 (by the S7-R12 channel):** commands and key records (hash, expiry, revoked). The host decides which instance a hash maps to.
- **Offers to S3:** the edge credential on each API request.
- **Offers to S10:** commands create, issue, renew, replace, revoke, delete, status, by instance id, with
  the user's proof where S10-R4 asks for it.
- **Expects from S7:** a public hostname for the portal (decided in S7).

## 7. Open decisions

- Which identity providers besides Google, if any.
- How long before expiry the renewal button appears, and whether users are reminded (a reminder
  needs email use; S11).
- Where SPM releases are hosted for download.

## 8. Changelog

- 0.2 (2026-12-27): the user owns the instance and the key is only a way in: replacing or revoking a
  key keeps the data (R5, owner); deleting data is its own action (R9); expiry no longer deletes
  data (R7, R17 retired); key commands carry the user's own proof, so a taken-over portal can't
  use them to reach data (R10, R11).
- 0.1 (2026-12-18): first draft from the owner's service model; portal at the edge,
  allowlisted email sign-in (owner).
