# Gatehouse spec

Version 0.7, 2026-12-28. Final for slice 0; 0.5 reviewed, see the changelog. Format and wording rules: `../docs/specs/README.md`.

## 1. Purpose and boundary

Gatehouse does three things (owner, 2026-12-27): it **keeps attackers out**, automated agents and
spies included; it **verifies that people are who they claim to be**; and it **gives each verified
person their own services and nothing else**. It has two parts, kept apart so that neither holds
everything:

| Part | Job | Sees chats | Internet |
|---|---|---|---|
| **home** | Sign-in with Google, whitelist, home page | never | Google only |
| **front** | The only door from the network. Encryption, sessions, passkeys, SPM keys and their confirm pages, sending requests to the right place | passes them through, never stores them | none |

**Not its job:** creating or deleting users' instances (S10), the chats (S1), sharing the model or
showing how busy it is (S12), Personal Agent's own access control. The home page is only a way to
reach services.

## 2. Inherits

`../docs/specs/00_context.md`, S9 (access gateway), S3 (key service), S11 (privacy). Section 6 says
which of their requirements apply in the MVP. Where this file is silent, they govern.

## 3. Assets and attackers

Protects: the whitelist, sessions, SPM keys, and the way into every user's stories.

| Attacker | MVP | At gstories.org |
|---|---|---|
| Someone not on the whitelist | on the Tailscale network only | anyone on the internet |
| A signed-in user aiming at another user | yes | yes |
| Hostile script in a SillyTavern page (cards are written by strangers) | yes | yes |
| Someone holding a stolen key or session | yes | yes |
| **An attacking agent**: software that probes every route, guesses and adapts at machine speed, without tiring | from a device on the network | from anywhere |
| **A spy**: someone who gets in quietly as a real person, with a stolen session, key or Google account, and wants to stay unnoticed | yes | yes |
| **A tricked helper**: a coding agent, or an AI agent in a person's browser, that follows instructions hidden in a card, chat or web page | yes | yes |
| A taken-over `home` | accepted in part (section 6) | must be contained (S9-R11) |

## 4. Requirements

Sign-in
- **GH-R1** Sign-in MUST use Google's OpenID Connect authorization code flow with state, nonce and
  PKCE (S256), one fixed HTTPS return address, and only the `openid email profile` scopes. Each
  attempt works once and expires within 10 minutes. Unfinished attempts MUST take a bounded amount
  of memory, however many are started, and starting more MUST NOT cancel other people's.
- **GH-R2** The ID token MUST be fully verified: Google's signature (RS256 only, keys cached no
  longer than Google allows), issuer, audience, expiry, nonce, verified email.
- **GH-R3** Only people on the whitelist get in. The first sign-in matches by email and records
  Google's account id (`sub`); every later sign-in matches by that id. `home` keeps these ids in a
  record of its own, apart from the whitelist. It may only add an id for a person who has none; the machine, not `home`'s own code, MUST stop it
  changing or removing one. Only the owner can clear one. Only `@gmail.com` addresses are accepted; every other address MUST be refused, Google Workspace
  included.
- **GH-R4** A refusal MUST NOT say why. A whitelist that is missing, unsafe or unreadable refuses
  everyone.
- **GH-R5** The owner MUST confirm that a person has Google 2-Step Verification on before adding
  them, and the entry records the date. Google can't be made to enforce it for personal accounts,
  so Gatehouse MUST NOT claim that it does.
- **GH-R6** Only the owner changes the whitelist, on the machine, not through the website. Each
  entry holds an email, a permanent internal id, and the services that person may use.

Passkey (owner, 2026-12-27: required from the MVP on)
- **GH-R30** After Google, a person MUST confirm with a passkey that checks it is them (fingerprint,
  face or device PIN), at each sign-in and again for each key created, renewed or replaced. Each
  confirmation is for one person and one action and works once. `front`, not `home`, serves
  the pages for this on a web origin of their own, says there what is being confirmed, makes the
  challenge and checks the answer and its origin. `home` never handles a passkey or an SPM key, so neither a
  stolen Google session, nor an agent driving the person's browser, nor a taken-over `home` can act
  without the person there.
- **GH-R31** A new passkey MUST be approved by the owner on the machine, after comparing a short code
  with the person directly and seeing that it came from that person's device. A lost device follows the same path, with the old passkey removed. There
  is no recovery by email, by Google alone or by the website. Neither `home` nor `front` can add an
  approved passkey.

Sessions and pages
- **GH-R7** A session MUST last 12 hours at most and 2 hours without use, live in a `__Host-`, secure, HTTP-only,
  same-site cookie, and end at sign-out. The whitelist is checked on every request, so removing a
  person ends their access at once.
- **GH-R8** Every action on Gatehouse's own pages that changes something MUST check the page it came from (Origin) and a
  per-session token. Create, renew and replace of a key also need GH-R30's passkey approval.
  Requests to a proxied service that change something have their Origin checked too; a keyed API relies on the key.
- **GH-R9** The home page, the confirm pages (R30) and each proxied service MUST have separate web origins. `front` MUST
  remove Gatehouse's cookies before passing a request to a service, and MUST block a service from
  setting them. A page from another origin can't start a hidden sign-in.
- **GH-R10** Pages MUST load nothing from outside, can't be framed, and send the protective headers
  in S9-R14.

Home page
- **GH-R11** The home page MUST show only the services in the person's whitelist entry, their SPM
  key, and sign-out. Services come from the owner's configuration, in three kinds:

  | Kind | Meaning | MVP use |
  |---|---|---|
  | link | A plain link. No identity or token is passed | Personal Agent |
  | proxied | `front` sends the signed-in user to their own instance | SillyTavern |
  | keyed API | `front` sends a request with a valid key to that user's instance | SPM |

- **GH-R12** The page MUST always say, so also before the first chat or key, that this is an alpha, that chats are logged
  and may be read for development, and that they may be wiped.
- **GH-R13** The page MUST work on a phone, a tablet and a desktop, with keyboard and screen reader.

Reaching services
- **GH-R14** `front` alone decides whose instance a request reaches, from the session or the key.
  Nothing in the request can change that. Identity headers sent by the client are removed or
  overwritten.
- **GH-R15** `front` MUST pass only listed routes for each service, one clearly framed request at a
  time (S3-R20), and stream replies as they arrive (S3-R19). Keyed APIs and every request that
  changes something match the raw path exactly (S3-R13). Page files of a proxied service may match
  by listed folder and contain percent-escapes, as `stfront` does today, but none that decode to a
  slash, a backslash, a control character or a parent folder.
- **GH-R16** If `home`, the whitelist or the key records are unavailable, `front` MUST refuse.

SPM keys
- **GH-R17** One key per person: at least 128 random bits, a recognisable prefix, shown once, stored
  only as a hash, accepted only in the `Authorization` header, valid 30 days. Checking a key takes
  the same time whether or not it exists. The home page shows when the key was last used.
- **GH-R18** Issue makes a key. Renew extends it. Replace makes a new one and stops the old one.
  Revoke stops it. **None of them changes the person's stories or memories.** A stopped key fails
  within one minute, including a reply in progress.
- **GH-R19** One chat request in progress per key; a second gets "busy". The model list doesn't count (S3-R6).

Against agents and spies
- **GH-R23** Sign-in attempts, refused sessions and refused keys MUST be limited per source. `front`
  sees the source and tells `home`; a source named by the visitor is ignored. A high total raises an
  alert but never refuses other people. Floods from many sources at once are the edge's job at
  gstories.org (S7-R3).
- **GH-R24** A separate watcher MUST record and alert the owner to: refused sign-ins, a session or key
  used from a device not seen before for that person, every key created, renewed or replaced, every
  passkey added, and every change to the whitelist, configuration or code. It works from the event
  logs and from its own comparison of the files, so a taken-over `home` can't hide a file change.
  Bursts of refusals are summed into one alert and kept apart from the rest, so noise can't bury a
  real one. The record is copied off the machine, where neither Gatehouse nor an agent working on
  the machine can change it. If the copying stops, that raises an alert too.
- **GH-R25** A session MUST work only from the device it was started on. In the MVP the
  device is its Tailscale address. A person MUST be able to end
  all their sessions at once, and the owner anyone's; open replies end within one minute.
- **GH-R26** Every decision to let someone in MUST be made by fixed rules in code. No AI model takes
  part. There are no test accounts, default passwords, debug routes or bypass switches in the
  deployed version.
- **GH-R27** Gatehouse's accounts MUST NOT be able to change its code, configuration or whitelist.
  No agent adds a person or changes their services; the owner does it by hand.
- **GH-R28** Everything visitors send is hostile text: checked before use, escaped when shown, and
  never given to an agent that has tools.
- **GH-R29** All traffic from people's devices MUST be encrypted (HTTPS). No service has another door
  on the network that goes around Gatehouse.

Running
- **GH-R20** `home`, `front` and the watcher (R24) MUST run under separate accounts with no admin
  rights. `home` can reach Google and `front`'s private channel; `front` can reach the users'
  instances and `home`; the watcher starts no connections. Nothing else on the machine or the home
  network is reachable, and no other account can open the channel between `home` and `front`.
- **GH-R21** Logs MUST hold only fixed event names, internal ids (a stand-in id for a device
  included), times and outcomes. No emails,
  keys, tokens, addresses visited or chat text.
- **GH-R22** The sign-in provider MUST be replaceable without changing internal ids, so that
  Cloudflare can take over sign-in later (S9-R1).

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| GH-C1 | R1, R2 | The request to Google carries state, nonce, S256 and only the three scopes. Forged, expired, reused, wrong-audience and unsigned tokens, replayed or mixed-up attempts, and attempts older than 10 minutes are refused. Keys are fetched again when Google's time limit passes. Memory stays bounded under a flood of started attempts, and another person's attempt still completes. |
| GH-C2 | R3, R4 | A listed person gets in. An unlisted one, an address that isn't `@gmail.com`, and a different Google account with a listed person's old address get the same refusal. `home`'s account can't change or remove a recorded id. A damaged whitelist refuses everyone. |
| GH-C3 | R5, R6 | Every entry has a 2-Step Verification date. No web request can read or change the whitelist. |
| GH-C4 | R7, R25 | Cookies carry the flags. Sign-out, 2 hours idle, 12 hours, and removal from the whitelist each end access. A session cookie copied to another device is refused and raises an alert. Switching Google accounts in one browser never shows the first person's page. |
| GH-C5 | R8, R9 | From a script running in a real SillyTavern page: no key action, no hidden sign-in, no read of the home page. The service never receives a Gatehouse cookie, and its attempt to set one is dropped. |
| GH-C6 | R10, R13 | The page makes no outside request, can't be framed and sends the S9-R14 headers. It works at phone, tablet and desktop size and passes an automated accessibility check. |
| GH-C7 | R11, R12 | Two people with different entries see different services. The link carries no identity. The notice is on the page for a person without a key too. |
| GH-C8 | R14 | Signed in as B, or with B's key, no header, cookie, path or chat id reaches A's instance. |
| GH-C9 | R15 | S3-C14 (framing) passes for every service. S3-C11 (exact paths) passes for SPM and for SillyTavern's changing requests. For SillyTavern's page files, unlisted folders and escapes that decode to a slash, backslash, control character or parent folder are refused, and normal pages load. |
| GH-C10 | R16 | With `home` stopped, or the key records missing, every request is refused. |
| GH-C11 | R17, R18, R19 | Keys have the stated length and prefix; the stored record can't be used as a key; a key in a web address, or past 30 days, is refused, in the same time as an unknown one. After each key action the stories are unchanged, old keys fail within a minute, a reply in progress on one ends, and SillyTavern keeps working. A second request gets "busy". |
| GH-C12 | R20 | From each account, the watcher included, only the listed destinations answer. A fourth account can't open the channel. |
| GH-C13 | R21 | A planted email, key and phrase don't appear in any log. |
| GH-C14 | R22 | With a stand-in sign-in provider, the same person keeps their id, services and key. |

| GH-C15 | R23 | An automated run of thousands of sign-in, session, key and route guesses from one source gets nothing but the same refusal and is slowed, while a person on another device signs in and chats as normal. A made-up source address changes nothing. |
| GH-C16 | R24, R25 | Each listed event raises its alert, also in the middle of a flood of refusals. Changing the whitelist, configuration or code with `home` stopped still raises one. Stopping the watcher raises one from the off-machine side. The off-machine copy can't be changed from Gatehouse's machine. The person and the owner can each end all sessions, and open replies end within a minute. |
| GH-C17 | R26, R27 | A read of the deployed code finds no bypass, test account or AI call. From Gatehouse's own accounts, writing to its code, configuration or whitelist fails. |
| GH-C18 | R28, R29 | Script and control characters planted in every input are shown as text or refused. A scan from another device finds only Gatehouse's encrypted ports. |
| GH-C19 | R30, R31 | With a valid Google sign-in but no passkey, nobody gets in. A confirmation that is old, reused, or made for another action or person is refused. With `home` replaced by a hostile version, no session starts and no key is created without the person's tap; it can't pass a tap on to another device, put its own passkey in place of the person's, or read a new key. A passkey answer made on any origin but the confirm pages' is refused. An unapproved passkey doesn't work, and no web request can approve one. |

## 6. How the MVP differs from the full specs

| Spec | In the MVP | Ends |
|---|---|---|
| S9-R1 sign-in at the edge | Gatehouse signs people in itself; Tailscale is the outer wall | gstories.org |
| S9-R3, S3-R10 limits on attempts | Limits and alerts apply (R23, R24), but in the MVP every source is a known device on the network | gstories.org |
| S9-R9 people delete their own data | They ask the owner | gstories.org |
| S9-R12 SPM downloads | Not offered | later |
| S9-R16, S11-R12 full terms and privacy notice | The short notice in R12 | gstories.org |
| S10-R4 deleting data with the user's proof | Key actions meet it (R30). Deletion goes through the owner | gstories.org |
| S9-R10 commands pulled from the edge | `home` and `front` share one machine and a private channel | gstories.org |
| S3-R7 misuse flags, S3-R9 usage ceilings, S3-R12 waking instances | Not in the MVP | S12, S10 work |
| R25 session tied to a device | Uses the Tailscale address, which has no equivalent on the internet; needs a key held by the browser or device instead. The same goes for R31's check of the person's device | gstories.org |
| Separate host names per service | Ports on one host name share cookies, so a hostile page can sign a person out (plan E7b, 3.2) | gstories.org |
| S11 storage rules (encryption, retention, legal holds, no viewing) | They concern the instances, not Gatehouse; plan E7b records them | step 9a |
| GH-R27 no agent changes the whitelist | The owner's agents have admin rights on AMDServer during testing (E-D4), so there it is a rule, not a wall. R24's alert is the check on it | the step 9a rebuild |
| S3-R1 edge credential | None; there is no edge | gstories.org |

**Layers.** MVP: Tailscale, Google with the whitelist, and the passkey. At gstories.org Tailscale is
gone; Cloudflare takes its place in front, and Google and the passkey stay.

## 7. What Gatehouse needs from the machine

A fuller list with AMDServer's answers is in plan E7b.

- A host name that Google accepts as a return address, with a trusted HTTPS certificate that renews
  itself.
- A separate port or host name for each web origin.
- An outbound rule per account, with internet access for `home` only, on HTTPS.
- For each user, addresses for their SillyTavern and SPM that only `front` can reach.
- A Google OAuth client made for Gatehouse, its secret readable by `home` only.

- A way for the admin machine to collect the watcher's log and notice when it stops, without the
  service machine starting the connection.

## 8. Decisions and open questions

Decided (owner, 2026-12-27)
1. The name Gatehouse, and this folder.
2. The home page only gives access to services. Model status and sharing belong to S12.
3. A passkey after Google, from the MVP on (R30, R31). Google can't be made to require 2-Step
   Verification and may sign a person in again silently, so Google alone doesn't prove who is there.
   Accepted costs: a one-time setup with the owner, one extra tap per sign-in and key action, and a
   new setup when the address becomes gstories.org.
4. aiserver, the admin machine, collects the watcher's alerts and log copy from AMDServer (R24).
5. (2026-12-28) Gmail accounts only (R3).
6. (2026-12-28) Kinds of user (updated per `../docs/plans/drafts/castle_layers.md`). They are names for what the owner puts in a whitelist entry, not something the code knows. No kind has any power over Gatehouse through the website (R6).

   | Kind | Services |
   |---|---|
   | Owner, privileged user | SPM key, SillyTavern, Personal Agent |
   | Basic user (testers) | SPM key only |

   SillyTavern and Personal Agent are privileged services. Note for slice 6 (home page): a basic user's whitelist entry has only a `keyed_api` service, so the home page must render cleanly with no service doors above the SPM key section.

Open
1. How alerts reach the owner from aiserver, for example on the phone. Needed before slice 7.

## 9. Suggested build slices

Each is small enough for one goldfish brief, and each is tested without real accounts or network.

| Slice | Contents | Checks |
|---|---|---|
| 0 | The contract between `home` and `front`: messages, refusals, event names. Text only, frozen first | reviewed |
| 1 | Sign-in, adapted from Personal Agent's `google_oidc.py`, and the whitelist | C1, C2, C14 |
| 2 | Sessions in `front`, page and action protections | C3, C4 (without the device part) |
| 3 | `front`: extend `../amdserver/e7/stfront.py` with encryption, per-user routing, limits, sessions tied to a device | C4, C8 to C10, C15 (each without keys) |
| 4 | Passkeys: the confirm pages and checking in `front`, approval on the machine | C19 |
| 5 | SPM keys: records and checks in `front`, then the key pages on the confirm site (two briefs) | C11, and the key parts of C8, C10, C15 |
| 6 | The home page | C6, C7 |
| 7 | The watcher | C16 |
| 8 | On the machine: accounts, rules, and a full run with a real browser | C5, C12, C17, C18, then all |

C13 (nothing private in logs) runs with every slice.

## 10. Changelog

- 0.7 (2026-12-28): owner's decision (`../docs/plans/drafts/castle_layers.md`): basic user gets SPM key only; SillyTavern and Personal Agent are privileged services (section 8). Neither `CONTRACT.md` v1.0 nor Slice 1 changes.
- 0.6 (2026-12-28): owner's decisions: Gmail only (R3, C2), kinds of user (section 8). Neither changes the
  slice 0 brief.
- 0.5 (2026-12-28): `front` holds the sessions, not `home`. With them in `home`, a taken-over `home`
  could start one, which GH-R30 and GH-C19 forbid. For the same reason `front` serves the passkey and
  key pages itself, on a separate origin (R9, R30, R31, C19). The alpha notice is
  always shown (R12); wording in R8, R19 and R21. Reviewed with the slice 0 brief: LGTM from Gemini and
  Hermes in round 8 (`HANDOFF.md`).
- 0.4 (2026-12-27): owner's decisions: passkey required, aiserver collects the log.
- 0.3 (2026-12-27): fixes from two parallel reviews (`../docs/audits/gatehouse_spec_review_gemini_*.md`)
  and their recheck (`gatehouse_spec_recheck_gemini.md`, "ready with changes"; its new points are
  fixed here and not reviewed again):
  passkey (R30, R31, C19, proposed), sessions tied to a device in place of a browser marker, limits
  per source only, a separate watcher with an off-machine record, a place for Google ids, path rules
  that fit SillyTavern, fuller checks and MVP gaps, new slices.
- 0.2 (2026-12-27): the owner's focus: keep attackers out, verify identity, grant access. Agents,
  spies and tricked helpers as attackers; R23 to R29 and C15 to C18; idle limit in R7. Service and
  model status removed from the home page (S12's job).
- 0.1 (2026-12-27): first draft, from plan E7b rev 0.4 and its review.
