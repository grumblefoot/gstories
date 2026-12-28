<!-- What the gate must do: gatehouse/SPEC.md, which governs. This plan covers bringing it up on AMDServer. -->
# Plan E, step 7b: sign-in gate, user home and personal instances (stack v1.0 alpha)

DRAFT rev 0.4, 2026-12-27 (0.4 folds in the D6 review, section 7; 0.3 settles that keys don't own data; 0.2 adds measured memory, containers per user, Google's
current guidance and the owner's answers). Not committed, nothing built. Follows step 7a
(`../07_plan_E7a_stack_v0.1.md`). Plan D's rules apply: the owner's go before each step, one
reviewer per step (D6), two before anything opens to the internet.

## 1. Goal

An internal user on the tailnet opens one address, signs in with Google, and lands on a home page
where they can:

- open their own SillyTavern;
- issue, renew, replace or revoke one SPM key for other clients;
- open Personal Agent, if they are allowed to use it.

Only whitelisted people get in. This is the internal alpha of the gstories.org portal (S9), so the
parts are split the way the specs split them, and sign-in can later be handed to Cloudflare.

**Not in this step:** Cloudflare, gstories.org, outside testers, the scheduler gate (S12),
self-service sign-up, moving Personal Agent to AMDServer, card uploads (still barred, E-D8).

## 2. What exists today

| Fact | Source | Consequence |
|---|---|---|
| SillyTavern accounts have no passwords; `stfront` allows `/api/users/list` and `/api/users/login` | 7a P4; `stfront_allowlist.json` | Any device that reaches port 8000 can open any account |
| SPM's proxy checks no key | `proxy/` source | A key check must sit in front of it |
| SPM picks the chat's data from a header the client sends (`X-SPM-Chat-ID`, then others) | `proxy/api/routes.py`, `_extract_session_id` | With one shared SPM, a key holder who sends another user's chat id reaches that chat's memories. Keys need one SPM per user |
| `X-SPM-User` is a label (statistics, rate limits) | same file, `_header_st_user` | It is not access control |
| One model slot (`--parallel 1`) | 7a P2 | Users queue behind each other |
| AMDServer's service accounts have no internet | E-D8, `egress-rules.service` | Google sign-in needs one narrow exception |

## 3. Design

```
browser ─tailnet, HTTPS─▶ front ─┬─ :443   ─▶ home (Google sign-in, home page)
                                 ├─ :8446  ─▶ confirm pages (passkey, SPM key), served by front itself
                                 ├─ :8444  ─▶ session check ─▶ that user's SillyTavern ─┐
other client ─tailnet, HTTPS─────┴─ :8445  ─▶ key check ──────▶ that user's SPM ◀────────┘
                                                                     (through front) ─▶ model
home page ── plain link ──▶ Personal Agent on aiserver:8443 (its own sign-in and passphrase)
```

| Piece | Spec | Job | Internet |
|---|---|---|---|
| `home` (new) | S9 | Google sign-in, whitelist, home page. Never sees chats | Google only |
| `front` (`stfront`, extended) | S3 | TLS, sessions, passkeys, SPM keys and their confirm pages, routing to the user's instance. Keeps its route allowlist and request-framing rules | none |
| `inst` (new, script) | S10 | Create, start, stop and delete one user's SillyTavern + SPM + Postgres. Run by the owner or an agent on the owner's go; the website can't call it | none |

`home` listens on a Unix socket only. `front` holds the sessions and passes it the
home page's requests. `home` can tell `front` one thing only: Google verified this person
(`../../../gatehouse/briefs/00_contract.md`). If `home` or the
key records are unavailable, `front` refuses (fail closed). Only these two accounts can open the socket.

### 3.1 Sign-in: what is reused from Personal Agent

`backend/app/auth/google_oidc.py` is copied, with its tests. It depends on the rest of Personal
Agent for one exception class only. Personal Agent keeps its own copy and its own gate.

| Kept | Changed for `home` |
|---|---|
| Authorization code flow with PKCE, state and nonce | A Google OAuth client of its own, with its own secret |
| RS256-only token check, issuer, audience, expiry, verified email | Whitelist entries become users: email, internal id, allowed services |
| Single-use sign-in attempts | Google's account id (`sub`) is pinned at first sign-in, so a reassigned address doesn't inherit an account |
| Whitelist re-checked on every request, so removal takes effect at once | One generic refusal. Personal Agent's `not_allowlisted` message tells the visitor why, which S9-R3 forbids |
| Session bound to the Google identity (the M6 review's P1 fix) | Host name from config; Personal Agent's is hard-coded to aiserver |
| Origin check, CSRF token, security headers | Done by `front`. Key actions need the person's passkey (3.4) |
| Signing keys cached for one hour | Cached for as long as Google's `Cache-Control` header says |

Dropped: the vault, passphrase and recovery key. They encrypt Personal Agent's documents and have
no counterpart here.

- **Whitelist:** a root-owned file on AMDServer. Emails never go into git.
- **Sessions** live in `front`'s memory, so restarting `front` signs everyone out. Accepted for the alpha.
- **Google can't prove presence:** Google doesn't support forcing a user to re-enter their password, so
  a new sign-in proves only a round trip to Google. The passkey proves the person is there.
- **Later, at Cloudflare:** the sign-in module is replaced by one that verifies Cloudflare Access's
  signed token (S9-R1). Users keep their internal id, so instances and keys carry over.

#### Google's guidance (docs read 2026-12-27 through `goldfish-research`; recheck at build)

| Google says | What we do |
|---|---|
| Identify users by `sub`, never by email | Email is matched once, at the first sign-in; `sub` from then on |
| Google vouches for an email only if it ends in `@gmail.com`, or `hd` is set (Workspace) | Only `@gmail.com` is accepted (owner, 2026-12-28). Personal Agent doesn't check this |
| Don't put the client secret in code or git | Made for this app only, stored root-owned, handed to `home` by systemd |
| Exact HTTPS redirect address, no wildcards | One fixed address |
| Ask for the fewest scopes | `openid email profile` only |
| "Testing" status doesn't restrict who signs in when only these scopes are used | Our whitelist is the only gate |
| Cross-Account Protection reports hijacked accounts, by calls to a web address of ours | Not possible while the box takes no inbound traffic. Sessions last 12 hours at most; revisit at gstories.org |

**2FA can't be enforced through Google.** Google offers no way to require 2-Step Verification on
personal accounts. It can report the method used (`amr`), but only to published, verified apps, and
the field may be missing. So:

- **Alpha:** 2-Step Verification is a condition of the invite. The owner confirms it with each user
  before adding them. The tailnet stays the second, independent layer.
- **Passkey:** required from the MVP on (owner, 2026-12-27; Gatehouse R30, R31). It stays when the
  tailnet layer is gone at gstories.org.

### 3.2 Browser separation

SillyTavern renders cards written by strangers, so its pages must not be able to act on `home`.

- Separate ports give separate origins, so SillyTavern pages can't read `home` pages.
- **Cookies ignore ports.** All Gatehouse cookies (session, sign-in attempt, ticket) use the `__Host-`
  prefix, so a page on 8444 can't plant a look-alike for a narrower path. `front` removes them before
  passing a request to SillyTavern, and drops any attempt by SillyTavern to set them.
- Script on 8444 can't start a hidden sign-in: `front` accepts the start address only from its own
  pages or as a full page visit. Personal Agent's code refuses only other sites, and two ports on
  one host count as the same site.
- **Left over until gstories.org:** script on 8444 can flood the browser's cookies, which signs the
  user out. It can't sign them in as someone else: a session works only from the device it began on. Separate host names end this.
- `SameSite` doesn't separate two ports on one host. The Origin check and CSRF token on every key
  action do that work, and each gets a test run from a SillyTavern page.
- The session cookie is `SameSite=Strict`, which browsers withhold on the redirect back from
  Google. The landing page is static and loads its data with a same-origin call, as in Personal
  Agent.
- At gstories.org, separate host names replace ports.

### 3.3 One instance per user

Each user gets four rootless Podman containers with their own secrets: SillyTavern, SPM's proxy,
SPM's engine, and Postgres. They run under **two** Linux accounts per user, one for SillyTavern and
one for the three SPM parts, because the outbound rules work per account. The images are
shared and read-only; the data is not shared. SillyTavern's own accounts are turned **off**:
`front` decides whose instance a request reaches, so there is no user list, login page or account
switch. Its account routes (`/api/users/list`, `login`, `logout`, `/login`, `/login.html`) come off the allowlist
for 8444.

**Memory, measured on AMDServer 2026-12-27** (56 minutes after boot, light use, one shared stack):

| Part | Now (MiB) | Peak since boot (MiB) |
|---|---|---|
| SillyTavern | 258 | 464 |
| SPM proxy | 60 | 62 |
| SPM engine | 76 | 78 |
| Postgres, with its container tooling | 135 | 143 |
| **One user's set** | **about 530** | **about 750** |

The machine has 64 GB, with 42 GB unused and 59 GB available, models loaded. Budgeting 1.5 GB per
user, twice the peak, 3 users need 4.5 GB and 10 need 15 GB. The model and embedding servers are
shared, not repeated per user. Caps per user are set in G2 after a long chat has been measured;
these figures don't cover that.

SPM ships a Containerfile and Quadlet units (`config/quadlet/`) to start from. SillyTavern needs an
image built on aiserver from the staged 1.20.1 release (E-D8).

A user can point their SillyTavern at any address (7a P4), so the network must hold, not the
setting:

- The SillyTavern account may reach only `front`'s address for that user.
- SPM's three parts share a private network. The engine and Postgres publish no port on the host.
  The proxy is reachable by `front` only, through a Unix socket or a port the outbound rules close
  to every other account.
- The SPM account may reach only the two model ports.
- No user's account may reach anything of another user's.

SillyTavern calls SPM through `front` with an internal
credential of its own, so replacing the user's key doesn't break it. `front` overwrites
`X-SPM-User`.

SillyTavern 1.20.1 can also accept a trusted `Remote-User` header. Not used: it is read only when
no SillyTavern session exists, so an older session for another account would win.

### 3.4 SPM keys

- One key per user, shown once, stored as a hash, sent only in the `Authorization` header,
  30-day expiry (S9-R5 to R7).
- It works on port 8445 for chat completions and the model list only.
- One request in flight per key (S3-R6). Failed keys are counted and get one generic refusal.

| Button | Effect |
|---|---|
| Issue | Creates the key and shows it once |
| Renew | Same key, 30 more days |
| Replace | New key, the old one stops at once, stories and memories stay |
| Revoke | Key stops at once, stories and memories stay |

**The user owns the instance; the key is only a way in** (owner, 2026-12-27). Draft spec changes:
S9 0.2, S10 0.2, S11 0.2, with S1, S3 and the context following. An expired key works the same way:
the user issues a new one and finds their data there. Deleting data is a separate request to the
owner in the alpha.

**Passkey (owner, 2026-12-27).** Each sign-in and each key created, renewed or replaced also needs
the person's passkey, checked by `front` (Gatehouse R30, R31). This meets S10-R4 for key actions, so
a taken-over `home` can't issue itself keys.

### 3.5 Home page

```
┌──────────────────────────────────────────────────────────┐
│ gstories                         Signed in as A. · Sign out │
├──────────────────────────────────────────────────────────┤
│ SillyTavern                      Personal Agent           │
│ Your own chats and characters    Private documents        │
│                      [ Open ]    Asks for your passphrase │
│                                               [ Open ]    │
├──────────────────────────────────────────────────────────┤
│ SPM key                                                   │
│ gst_…7f2c · expires 26 Jan · last used today              │
│ [ Renew ]  [ Replace ]  [ Revoke ]      How to connect ▸  │
├──────────────────────────────────────────────────────────┤
│ Alpha: chats are logged, may be read for development,     │
│ and may be wiped at any time.                             │
└──────────────────────────────────────────────────────────┘
```

- A user sees only the services their whitelist entry lists.
- The Personal Agent tile is a plain link; no identity or token is passed. The user signs in there
  again (usually one account click) and enters their passphrase. The whitelists are separate.
- Static page, no outside scripts, fonts or images.
- The notice is true today (E-D4) and is shown before the first key.

### 3.6 Network changes (each needs the owner's OK)

| Change | Where |
|---|---|
| Open 443, 8444, 8445 and 8446 on the tailnet only, each in the step that first needs it (443 and 8446 in G1, 8444 in G2, 8445 in G3); close 8000 at the end | AMDServer firewall and tailnet policy |
| Let only the `home` account reach the internet, TCP 443; home LAN, tailnet and the machine's own loopback stay blocked, except the local DNS resolver. Outbound only: nothing on the internet can connect in | egress rules; amends E-D8 (owner agreed 2026-12-27) |
| HTTPS certificate from Tailscale, renewed by a root timer | AMDServer. The machine's tailnet name becomes public in certificate logs |
| Keep tablets' and phone's access to aiserver on 8443 | tailnet policy and 7a's P7 |

Google's addresses change, so the exception is by account and port, not by destination. A
taken-over `home` could send data out. That is why it never handles chats and why loopback is closed
to it: otherwise it could try the users' services directly and send out what it reads.

## 4. Steps

| # | Step | Done when |
|---|---|---|
| G0 | **Clear the way.** Independent re-review of Personal Agent's M6 fixes. Fix 7a's P7: its policy removes the tablets' access to Personal Agent, and its firewall script fails while 8443 is open. Spec changes from 3.4. (Memory: measured, 3.3) | Review passes; P7 corrected; spec changes agreed |
| G1 | **Sign-in and home page.** `home`, `front` on 443, certificate, whitelist. Personal Agent tile works; the others say "coming soon". Port 8000 unchanged | A listed user gets in; an unlisted one gets the generic refusal; removing a user ends their session; no other account reaches the internet; `home` reaches nothing on loopback, LAN or tailnet but DNS; with the whitelist broken or `home` stopped, nobody gets in |
| G2 | **Personal SillyTavern, owner only.** `inst` creates the owner's containers; `front` on 8444 | Owner chats end to end; a second test user can't reach it by any port, header or cookie; from inside the SillyTavern container, only `front` answers (not SPM's proxy, engine, Postgres, the model or another user's parts), and from inside SPM's containers only the two model ports and its own parts; the read-only content locks hold (7a P4, layer 2); a SillyTavern page can't trigger a key action or a sign-in |
| G3 | **SPM keys.** Key card and port 8445 | A client on another device chats with the key; replaced, revoked and expired keys fail within a minute, ending a reply in progress; stories are unchanged after replace, after revoke then issue, and after expiry then issue; the user's SillyTavern keeps working throughout; a second request at once gets "busy"; each key created, renewed or replaced asks for the passkey; user B's key with user A's chat id reaches nothing of A's |
| G4 | **Everyone moves; port 8000 closes.** | One user at a time: chats copied, content locks checked, memories rebuilt, user confirms. Port 8000 closes only after the last one; then nothing answers on it |

**Until G4, the gate can be bypassed** through port 8000 and its passwordless accounts.

**Moving existing chats (G4):** each account's SillyTavern folder is copied without being read
(E-D4). SPM memories stay in the old shared database. SPM imports a long chat when it first sees
it (`_check_bulk_import`), so memories should rebuild from the chat; tested on the owner's account
first.

**Rollback:** through G3, turn off the new units; v0.1 on port 8000 is untouched. After G4, reopen
8000; the v0.1 data is kept until the owner says otherwise.

## 5. Known limits of the alpha

- **Waiting.** One model slot serves everyone. A 27,000-token prompt was read at about 2,700
  tokens/s (load test, 2026-12-27), so a turn may wait about 10 seconds for someone else's prompt
  alone, plus their reply. S12 comes next.
- **Speed of page loads.** `front` closes the connection after each request, and HTTPS adds a
  handshake each time. SillyTavern loads many files. Measured in G2.
- **Agents with `sudo`** on AMDServer can still reach every user's data. The isolation here is
  between users, not from the operator (S11-R5 applies at go-live).
- **No time limit on stored data.** Stories stay until the owner deletes or wipes them. S11-R15
  requires a retention period before anyone outside the internal test gets access.
- **No backups** of the new instances (7a follow-up F4).

## 6. Owner decisions

**Answered 2026-12-27**
- `home` may reach the internet for Google sign-in, following Google's best practices.
- A personal container set per user, if memory allows. It does (3.3).

- Replacing or revoking a key keeps the user's stories and memories (3.4). Storage tiers (about 30
  days free, longer for premium) come later and are out of scope.

**Answered 2026-12-28**
- First whitelist: two people, the owner and one privileged user, both with every service. Testers
  follow as standard users, without Personal Agent. All users are adults. Names and emails are entered
  at the console, never in git.
- Gmail accounts only; anyone else is refused.
- The Google sign-in client goes in the owner's existing Google Cloud account. Firebase isn't used: its sign-in
  would add another service between Google and `home` that keeps accounts of its own.
- Personal Agent will move to AMDServer later, as its own task
  (`../../../../../WifeAI/PersonalAgent/docs/HANDOFF_AMDSERVER.md`). Until then it stays on aiserver:8443.
- Ports may be opened as each step needs them, as few and as narrow as possible. Each change is
  recorded the same day where the next agent will look: AMDServer's in `amdserver/AGENT.md`
  ("Services" and a status entry), aiserver's in the playbook's "Network security". The step 9a rebuild
  works from those records.

**Open:** none for G1.

## 7. Review (D6, 2026-12-27)

One outside reviewer (Gemini, `docs/audits/plan_E7b_review_gemini.md`), verdict **not ready**, two
blocking findings. The elephant checked each against the files; all were taken.

| # | Finding | Handled in |
|---|---|---|
| 1 | BLOCKING: one Linux account per user can't keep SillyTavern away from SPM's unprotected parts | 3.3, G2 |
| 2 | BLOCKING: `home` could reach loopback, so a taken-over `home` could read chats and send them out | 3, 3.6, G1 |
| 3 | Cookie and same-site gaps between ports on one host | 3.2, G2 |
| 4 | Specs disagreed on commands, reconcile, abuse block and stored ids | S9, S10, S11, S13 |
| 5 | A sign-in token can be reused by a live taken-over portal; alpha data has no time limit | S10-R4, section 5 |
| 6 | Leftover login routes, missing checks, all-at-once cutover | 3.3, section 4 |
| 7 | Sign-in code: the M6 review's P1 is fixed. Don't copy the `http://testserver` origin into `home` | G0, build brief |

**Recheck of the fixes (same reviewer, same day):** plan part **ready**, specs part **ready with
changes** (`docs/audits/plan_E7b_recheck_gemini_plan.md`, `..._specs.md`). Its two should-fix items
and all notes are folded in: how a user's proof key is enrolled, stored and approved (S10-R4, S11,
S13), and wording. These last text edits have not been reviewed again.
