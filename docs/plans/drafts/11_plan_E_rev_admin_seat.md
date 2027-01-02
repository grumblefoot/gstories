# Plan E revision: aiserver stays the admin seat after go-live

REV 0.6, 2027-01-01 (0.6: header updated to reflect the owner's 2026-12-29 decision, the two interim controls built 2026-12-29, `ecdsa-sk` in 5.5 matching B1a's Titan finding, `gs-svc` wrapper naming in section 3 matching `nobility/steward/SPEC.md` ST-R7, and section 9 folded into Plan E rev 4, E8 rev 0.16, and Seed 0.10; 0.5, 2026-12-29: round 4 changes applied). **Decided (owner, 2026-12-29):** `aiserver` stays the admin seat with one admin account, `osmonadmin` (section 2, section 11). **Built so far:** B1a Titan `ecdsa-sk` admin keys (2026-12-29), `gs_interim_harden.sh` (`ptrace_scope=1` and `/dev/uinput` mask, 2026-12-29), `gs-appoint` (`/etc/gstories/appointments`, 2027-01-01), Steward S1 (2026-12-31), and Watcher W1/W2 (2027-01-01); the remaining go-live controls in sections 4–5 are not yet built. Two independent reviews before go-live (one not Claude, plan D) and the owner's go apply to each increment.

0.2 answered round 1 (Gemini and the security architect, both Not ready); 0.3 answers round 2 (security
architect LGTM with changes, F1–F10, N1–N3; Gemini Not ready, findings 1–8); 0.4 answers round 3
(security architect Not ready, G1–G6; Gemini LGTM with changes, findings 1–5); 0.5 applies round 4
(both **LGTM with changes**: the drop folder's permissions, two notes). Reviews:
`docs/audits/plan_E_rev_admin_seat_0.{1,2,3,4}_review_{gemini,security}.md`; the maps are section 10. Background:
`docs/research/2026-12-29_admin_access_and_agents.md`.

## 1. The question

Plan E names "the owner's admin device" for AMDServer after the move (step 4: tailnet SSH with Titan
keys; step 8: `sudo` with a password and a Titan touch; step 9c: Cloudflare tokens handled on it) and
leaves which device as an open question (section 6). The assumption behind it: the admin device is not
aiserver, because aiserver runs agents and browsers, so it shouldn't reach the box that holds users'
chats. The owner proposes (2026-12-29) that aiserver stays the admin seat, now that the seed separates
watching, routine jobs and changes.

## 2. The candidates

| Device | Role in the house | Fit as admin seat |
|---|---|---|
| **aiserver** (Fedora) | Dedicated dev work and the deploy path to AMDServer; agents and browsers run as `osmon`; untrusted research routed through goldfish cells, and Claude Code's own web tools prompt the owner | Risk concentrated in one account (`osmon`) the plan can wall off; the owner already has a no-agent administrator login (`osmonadmin`) |
| Small dedicated admin device (e.g. a mini-PC, minimal Fedora, SSH only) | None yet | Removes aiserver's root from the path to AMDServer (section 7); costs money, space and upkeep |
| AMD laptop (Windows) | General purpose: browsing, mail | Wide, unmanaged exposure |
| AMD box (Windows) | Primary gaming PC | Game launchers, mods, anti-cheat drivers: the widest exposure |
| Phone / tablet | Tailscale console (phone), household SillyTavern use | Not suited to SSH admin; fine for dashboards (section 5.6) |

The owner's judgement (2026-12-29): aiserver is the least risky of the machines in the house, because it
is used for dedicated dev work while the two Windows machines are general purpose. **Decided (owner,
2026-12-29):** aiserver, with the mini-PC rejected on cost and convenience and its one advantage (section 7)
accepted as a residual risk on paper.

## 3. The court after go-live: who thinks, who acts

aiserver is where admin happens; **agents on aiserver hold no admin power**. This is industry practice at
household scale (research note): Zero Touch Prod's safe proxies, reviewed code only, a privileged
access workstation, just-in-time access.

| Who | Does | Reaches AMDServer | Touch |
|---|---|---|---|
| **Royalty** and other agent chats | Plan, write specs and scripts, review, keep records, read the watcher's numbers and diagnose from them | **No.** No key; `osmon` is walled off (5.2) | — |
| **Watcher** (`gs-watch`, a basic cell, no model) | Pulls the numbers-only status, checks thresholds and hashes, alerts and heartbeat to the phone | `gsmon`: forced command, no shell, no `sudo` (E8 H2), over the tailnet | No |
| **Steward** (`gs-steward`, a basic cell, no model) | Routine jobs under standing approvals: `gs-update`, `gs-stop-front`, `gs-svc stop`/`restart <listed unit>` (`nobility/steward/SPEC.md` ST-R7) | One key per job, `restrict` plus forced command, into its own AMDServer account `gsstew` (5.8) | No |
| **The owner** | Approves scripts into the manifest; runs them; anything not routine | Full admin: Titan SSH key, `sudo` with password and touch | Yes, every connection and every `sudo` |

**The watcher and steward are basic cells** (seed 2a): a spec (DNA), fixed code (the phenotype) and a
hook. At runtime they run no model. Agentic capability enters only when a higher order (Royalty, on the
owner's go) changes the phenotype: the cell's spec and code are revised in its own chat, reviewed (D6)
and deployed by the owner. Each gets its **own dedicated chat** to build it (owner, 2026-12-29), from its
spec; this matches `AGENTS.md`'s split of runtime survival (deterministic) from evolution (off-host,
reviewed). The separate chats give each cell its own context, not OS isolation: all chats run as
`osmon`, so the real gate is review, the manifest and `gs-run`. The build chats write spec and code
into the repo and get no credentials. Each cell's code runs from the root-owned export, never from its
own home folder, so a taken-over cell can't rewrite its own program; its SSH keys are generated inside
its own account by a `gs-run` script (only the public halves leave). Royalty reads the watcher's numbers
from a copy the watcher exports to a `gs-watch`-owned, `osmon`-read-only folder, never from the
watcher's account.

**How a change runs:** an agent writes the script → reviewed (D6; each reviewer names the full git commit
hash, not jj's change ID, and the file's SHA-256 in its own output) → the owner approves it into the manifest, checking the commit ID
against the reviewer's own output, never the royal chat's summary (section 8, gap 2) → the owner runs
`gs-run <name>` at the console → the run's log (states and counts only: no secrets, no raw AMDServer
output) lands in `/var/log/gs-run/` (`root:osmonadmin 1775`, files `0644`: both modes can write, `osmon`
can only read) → Royalty checks it with the
watcher's numbers and records it.

**Optional: read-only diagnostics by name.** A fixed set of read-only reports (unit states, error
counts against fixed patterns, GPU state, drop counters). It keeps troubleshooting workable without
giving agents a shell (Google's ladder: reads before actions). Conditions:
1. **Numbers and fixed words only.** Every report passes a size cap and a fixed schema on aiserver, as
   `status` does; unit states are systemd's own fixed words (`active`, `failed`, ...), reported for the
   listed units only; counts against fixed patterns, never the matching lines, unit descriptions, process
   or file names (E-D4: that text is attacker-written). Responses go to a `gs-watch`-owned,
   `osmon`-read-only folder.
2. **No new rights for `gsmon`.** Reports that need root (nft counters, the journal) are written ahead of
   time by a root timer into `/var/lib/gsmon/`, as `status.json` is; `gsmon` gets no `sudo` and no
   `systemd-journal` group.
3. **The request file is `osmon`'s one input to the watcher.** Fixed names only, read with
   `O_NOFOLLOW` and a small size cap; a cooldown per report and a global rate limit; the names are a
   separate list from H2's owner-only `detail <category>`, which is never available to agents. It is
   kept apart from the watcher-to-steward state file, which `osmon` can't write (5.2).
4. Diagnostics pulls stay out of the alert baselines.

## 4. The owner's entry route (finding A0)

**Console route** (owner, 2026-12-29): unplug the Titan → Ctrl+Alt+F3 → plug the Titan in → log in as
`osmonadmin` with password and touch → `gs-run <name>` → `exit` → unplug → Ctrl+Alt+F2. When the console
is in front, logind takes the keyboard away from `osmon`'s desktop, so `osmon` can't read the password.
logind does **not** revoke a device handle an `osmon` process opened while its desktop was in front, so two
more things keep `osmon` out of the console:
- **The Titan discipline:** plugged in only while the console is in front (a newly plugged key is a new
  device node `osmon` can't open).
- **No virtual keyboard for `osmon`** (security G1): Fedora's KDE Connect package ships a udev rule
  (`40-kdeconnect-uinput.rules`) that gives the desktop user `/dev/uinput`. A handle kept open across the
  switch would let an `osmon` process type into the admin console after login (for example appending to
  `~osmonadmin/.bashrc`, or answering `gs-run`'s y/N). The rule is masked by an empty file of the same
  name in `/etc/udev/rules.d/` (KDE Connect is already switched off; its remote keyboard is the only
  loss), checked after a reboot (`getfacl /dev/uinput` shows no user entry), and watched (5.9).
- `loginctl terminate-user osmonadmin` after each session, so an injected line would have a short window.

**Why not `su` from an `osmon` terminal:** the terminal window and the desktop belong to `osmon`. A
compromised `osmon` could show a fake `su` that passes the owner's touch through to a real one it holds,
type into the genuine admin shell through the terminal (any `osmon` process can attach to another while
`ptrace_scope=0`), or read the password as it is typed. A Titan touch proves the owner is there, not
which program is asking.

**When the switch happens (security F3, Gemini 3).** Keeping `su` from `osmon` is a **temporary owner
exception** to seed section 5 ("never `su` from the dev user's shell"), recorded as such (section 9). It
ends **when `gs-run`, the manifest and `pam_u2f` exist** (B1 steps 4–5), not at go-live: a takeover of
`osmonadmin` through `su` could edit the manifest, the export or `gs-run` and survive go-live, since 9a
rebuilds AMDServer, not aiserver. Until then:
- `kernel.yama.ptrace_scope=1` and the `/dev/uinput` mask **now** (no cost in daily use). **Done
  2026-12-29** (`aiserver/hardening/gs_interim_harden.sh`, run by the owner through the root route, held
  across a reboot);
- `pam_u2f` with touch (and PIN if the Titans support it) on `su` as soon as it is installed: stops silent
  escalation, not relay (the owner's wish);
- the controls themselves (`pam_u2f`, `pam_wheel`, `gs-run`, the manifest, aiserver's outbound rules) are
  installed **from the console, never through `su`**.

 At the switch: `pam_wheel.so use_uid` in `/etc/pam.d/su` refuses `su` from `osmon`; `osmonadmin`'s
password is changed at the console (any password typed through `su` may have been seen); and aiserver's
admin side is re-baselined once from the console (`rpm -Va` on PAM, sudo, ssh and polkit; the manifest
re-read; `gs-run`'s hash checked against its review record). **Network and key transition ordering
(added in 0.6, for owner sign-off with the fold):** `osmon`'s outbound deny to every non-SSH AMDServer
port (`8000` and Cockpit `9090` included), G7, and denies for non-`osmon` accounts can land early with
B1 step 2 (closing `osmon`'s path to Cockpit and permitting the watcher's outside port-8000 check once
granted), whereas `osmon`'s outbound deny to AMDServer's SSH port (`22`) and the deletion of B1a's
`osmon` key handles take effect **at this steps 4–5 switch**, once `gs-run`, the manifest, and the
export are working.

**No long typing at the console** (owner's blocker): the console can't paste from the desktop, on purpose.
Every long command, hash and path lives in a reviewed script in the export; at the console the owner types
one short `gs-run` command.

**`gs-run`** (root-owned, part of B1 steps 4–5; its spec settles these before it is built):
- **Two modes.** `gs-run <name>` runs as `osmonadmin`, without `sudo`, for AMDServer scripts (the Titan SSH
  keys and FIDO access belong to `osmonadmin`; a deploy script gets no root on aiserver).
  `sudo gs-run <name>` only for scripts that change aiserver itself.
- **Checks.** Finds the named script in the root-owned export of the approved commit; checks its SHA-256
  against the owner's manifest; shows its name, commit and review record; asks y/N.
- **Inputs: copy, then check.** Each staged input (tarball, package, model) is copied into a 0700 work
  folder owned by the running account, hashed there against the manifest (or a publisher's signature),
  and only the copy is passed to the script: nothing is checked in place in `osmon`-writable `~/staging`.
- **Clean environment.** `env -i`, `PATH=/usr/sbin:/usr/bin`, working directory the export; no `$HOME`,
  no relative paths outside the export, nothing from linuxbrew or `osmon`'s tree. Tested with a script
  that tries to source a file from `osmon`'s tree and must fail.
- **Log.** States and counts only, to `/var/log/gs-run/` (`root:osmonadmin 1775`).
- **The export** is filled by a root script from a root-owned clean clone, fetched from the private
  remote (or a `git bundle` root checks against the reviewed commit), never from `osmon`'s local repo
  path; `osmonadmin` and root never run `git` or `jj` in `osmon`'s repos (repo config can run code). The
  binding is the **full git commit hash**, never jj's change ID (which survives edits); every file's
  SHA-256 in the manifest is checked against the hash the reviewer named.

## 5. What must be true before go-live

1. **The admin account (`osmonadmin`) is small and hardened** (plan D step 3, rest):
   - `pam_u2f` (both Titans, `/etc/u2f_mappings`) on `sudo` and on `osmonadmin`'s console login; with a
     PIN (`pinverification=1`) if the Titans support FIDO2 PIN (check `fido2-token -I`);
   - `pam_wheel.so use_uid` in `/etc/pam.d/su` (section 4);
   - `/etc/pam.d/polkit-1` always refuses (`pam_deny`, plan D's proposal, for every account): never type
     `osmonadmin`'s password into a prompt in `osmon`'s desktop;
   - `kernel.yama.ptrace_scope=1` (set now, section 4);
   - check from `osmon`: `run0`, `pkexec` and `machinectl shell osmonadmin@` all fail after polkit's
     `pam_deny`;
   - no device node gives `osmon` an ACL that can inject input: the `/dev/uinput` rule masked (section 4);
   - SDDM refuses `osmonadmin` by PAM (`pam_succeed_if user != osmonadmin` in the `account` section of
     `/etc/pam.d/sddm`, so autologin can't bypass it), so "console only" is a setting, not a habit;
   - **text console only**: no desktop session, no browser, nothing autostarted; never anything from
     `osmon`'s files (`~/bin`, linuxbrew, repos); `mktemp` for temporary files.
   - Already true (checked 2026-12-29): `osmon` is in no group but its own (not `wheel`, not `input`).
2. **Walls between `osmon` and AMDServer** (seed 2f step 2). aiserver's per-account outbound rules are
   the one network wall (the tailnet policy and `from=` can't tell Linux users apart), so they are
   checked as `osmon`, every way out: **every port** on AMDServer (22 and 8000 included) unreachable over
   LAN and tailnet, also from rootless podman/pasta containers and the goldfish web cell (G7 fixed);
   `tailscale nc <AMDServer> 22` refused; `tailscale set --operator` unset (`tailscaled.sock` is 0666).
   aiserver's outbound rule to AMDServer is default-deny for every account except `osmonadmin`,
   `gs-watch` and `gs-steward` (so `gs-cf` is walled off too).
   `osmon` can't read the watcher's, steward's or admin's keys, agents or connection sockets, and can't
   write the watcher-to-steward state file or anything under `gs-watch`'s or `gs-steward`'s folders.
3. **The watcher and steward built and deployed** (section 3), with their own aiserver accounts and keys,
   even with one castle: go-live is where the split earns its keep.
4. **The owner's manifest, the root-owned export and `gs-run`** (seed 2f steps 4–5; finding B1): the
   admin account runs only exported, manifest-checked scripts; staged inputs (tarballs, packages,
   models) are checked against the manifest or publishers' signatures. Without this the copy-first
   route checks against a hash the authoring agent supplies, which is circular.
5. **New admin keys** (finding S5): `ecdsa-sk` keys (Titans refuse `ed25519-sk`, verified in B1a
   2026-12-29) generated in `osmonadmin` with `-O verify-required` (PIN, after `fido2-token -I` shows
   the Titans support it) and their own `application=`; B1a's handles in `osmon` deleted; the 9a
   check proves no B1a line survives in AMDServer's `authorized_keys`; admin key handles kept out of any
   backup `osmon` can read. `ControlPersist` short; `ssh -O exit` and `loginctl terminate-user
   osmonadmin` at the end; never agent forwarding; `ControlPath ~osmonadmin/.ssh/cm/%C` (`0700`), never
   `/tmp`. **Titan discipline** (section 4): plugged in only while the admin console is in front;
   unplugged before switching back.
6. **Cloudflare** (step 9c; security S3/F6, Gemini 2 and round 2's 1): the dashboard session controls
   the tunnel's routing and Access policies, so it never runs in `osmon`'s browser, and no browser ever
   runs in `osmonadmin`. A separate account **`gs-cf`** (not in `wheel`, no `sudo`, no AMDServer key, no
   agents, no linger) is used only for the dashboard: a rare SDDM session, one browser profile of the
   system browser package (not a Flatpak or anything from `osmon`'s tree), logged out after.
   - **SDDM's PAM** scopes `pam_u2f` to `gs-cf` only (`osmon`'s desktop login is unaffected) and refuses
     `osmonadmin` (5.1).
   - **Handoff:** in a terminal in `gs-cf`'s session, a short script reads the tunnel token from stdin
     (one paste) and writes a `0640` drop file into a folder `root:gscfdrop 2770` (a dedicated group
     whose only members are `gs-cf` and `osmonadmin`; setgid so the file takes the shared group; not
     sticky, so `osmonadmin` can delete it). No web form, no listener.
   - **Checks in `gs-run cf-token`:** opens the file with `O_NOFOLLOW`; regular file, owned by `gs-cf`,
     one link, size cap, strict token character set (no newlines or control characters); decodes the
     token (believed base64 JSON with account tag and tunnel ID; confirmed when the spec is written) and
     **refuses an account tag other than the one pinned in the manifest**, so a taken-over `gs-cf` can't
     slip in a token for an attacker's tunnel; shows the tunnel ID to compare with the dashboard; sends it
     to AMDServer over tailnet SSH by stdin; deletes the drop file.
   - **Titan discipline covers `gs-cf` too:** log out of `gs-cf` (`loginctl terminate-user gs-cf`) and
     unplug the Titan before Ctrl+Alt+F3.
   - The per-user service tokens of plan E step 9c use the same handoff and file and character checks,
     without the tunnel token's decode (they are opaque ID and secret strings); their exact format check
     is settled in the `gs-run cf-token` spec.
   Never as a command argument, never in `osmon`, an agent session, the USB stick or git.
7. **Tailnet policy:** SSH to `tag:amdserver` port 22 from aiserver only, named by its tailnet address
   (aiserver stays untagged, plan D step 2); `tag:amdserver` still starts no connections. Plain `sshd` on
   `tailscale0`, not Tailscale SSH. Console changes on the phone. Decide Tailnet Lock at go-live, since
   `from=` and the policy now trust aiserver's tailnet address.
8. **AMDServer side (H3):** `AllowUsers` names the admin user, `gsmon` and the steward's account
   `gsstew`; each key carries `from=` aiserver's tailnet addresses (IPv4 and IPv6, or the client pinned to
   one family); `sudo` with password and touch for the admin; no Cockpit; SSH only in the `tailnet` zone.
   **`gsstew`** (security F8, Gemini 6): root-owned `authorized_keys` (`/etc/ssh/authorized_keys/gsstew`,
   `0640`, like `gsmon`); each forced command calls `sudo -n` on one exact root-owned wrapper with fixed
   arguments, matched by a `NOPASSWD` line in `/etc/sudoers.d/` and nothing wider; the wrappers can never
   clear `/var/lib/gs-update/unreviewed` or refresh H2's baselines (owner only); `gsstew` has no outbound
   or loopback access in H1's rule 2; its `authorized_keys`, `sudoers.d` file and wrappers sit in H2's
   bucket P.
9. **aiserver's own exposure is go-live relevant** (finding S1): prompt kernel and security updates on
   aiserver; its watch (seed 2f step 6, which hashes polkit rules and group membership, `empower`
   included, both udev rule folders and `/dev/uinput`'s ACL, since a future package could add an
   input-device rule back); plan D steps 4–5 (managed settings, sandbox) reviewed with the go-live check.
10. **The append-only off-site backup** of the means to rebuild (section 8, gap 3), restored once.

## 6. Break-glass and loss

- **AMDServer's console** stays the break-glass. A one-page "rebuild the admin seat" procedure: fresh
  admin account, new `-sk` keys, keys added at AMDServer's console.
- **aiserver down or lost:** no remote admin until the seat is rebuilt. The services keep running; the
  missing heartbeat shows on the phone. (The laptop cold standby of 0.1 is dropped: both reviewers showed
  it needs the console anyway, or else puts a live admin path on the Windows laptop.)
- **A Titan lost:** the other works; the lost key's lines come off AMDServer and the `pam_u2f` map.

## 7. Residual risk, accepted on paper (if aiserver is chosen)

A kernel privilege escalation from `osmon` to root on aiserver gives the attacker the admin key handles,
the sessions and the owner's next touch. A separate admin device would make that a two-machine
compromise; on aiserver it is one. Section 5's items reduce it (updates, `ptrace_scope`, the watch, a
small admin account) but don't close it, and a root attacker can forge aiserver's own watch. Accepted (owner, 2026-12-29, with the choice of aiserver)
for a household service of this size, reviewed again if the service grows. Losing aiserver
also takes down the admin seat, the watcher, the steward and ntfy together; the missing heartbeat on the
phone is the only signal.

## 8. Gaps against industry practice (research note, section 4)

1. **No second person.** The owner is the only human approver. Two independent reviewers (one not
   Claude) stand in for two-person review of code, not for approving the action. Accepted for a
   household; stated here.
2. **Exploitation of human trust.** The owner approves from the royal chat's plain-language summaries.
   Guards: independent reviews read the scripts themselves; each reviewer names the commit ID and file
   hash in its own output, and the owner checks the manifest against that, never against the royal chat's
   summary (security F5); `gs-run` shows what will actually run at the moment of running.
3. **Backups agents can't delete.** The means to rebuild sit where an agent can reach. Required before
   go-live: an append-only, off-site backup that neither aiserver's agents nor AMDServer can delete (home
   network plan, phase 3), restored once to prove it. It holds the repo, the manifest, the recipe, the
   specs and aiserver's admin-side configuration; **not testers' chats** (E-D2, plan E step 9: tester data
   isn't kept and testers are told so) unless the owner decides otherwise and the testers' notice changes
   (security F10).

## 9. What changes in which document (on the owner's go)

| Document | Change |
|---|---|
| Plan E E-D4, E-D5 | "no aiserver key" and "admin flows one way by USB" → aiserver stays the admin seat through its admin account; watcher and steward keep narrow keys; agents hold none |
| Plan E step 2 (9b check) | `tailscale status` on AMDServer lists aiserver (the admin seat); "daily alive push" → the watcher's tailnet pull plus the heartbeat |
| Plan E step 4 | "the owner's admin device" → aiserver's `osmonadmin` (sections 3–4); tailnet policy of 5.7 |
| Plan E step 8 | adds section 5 items 1–6 and 9, and section 8 gap 3, to the go-live hardening |
| Plan E step 9a | "no aiserver key" → no agent key; new admin keys (5.5); B1a lines gone |
| Plan E step 9c | "admin device" and "never through aiserver" → section 5.6 |
| Plan E section 5 (threats) | the tricked agent on aiserver: its way in is no longer only the USB but the watcher's, steward's and admin's paths, each closed by section 5's walls; section 7's residual risk |
| Plan E section 6 | the admin-device question answered (owner, date) |
| E8 H2 | the `gsmon` pull continues after 9b over the tailnet (`from=` aiserver's tailnet address), not "test phase only" |
| E8 H3 | "from the owner's admin device" → aiserver's admin account at the console; `gs-update` by the steward's key or `gs-run` |
| Seed 1, 2e, 2f step 1(c), 4 | at go-live no agent gets a window; `gs-noble` isn't needed with one castle (the owner runs changes); whether the several-castle design keeps an agent-loaded change key is decided when there are several castles; seed 2c notes aiserver's admin-seat role |
| Seed 2f step 1(b), 4, 7 Q5 | "the steward's account waits for several castles" → the watcher and steward get their own accounts at go-live even with one castle |
| Seed 5 | `su` from the dev user's shell: a temporary owner exception until `gs-run`, the manifest and `pam_u2f` exist (section 4) |

## 10. Round 1 findings map

| Finding | Where answered |
|---|---|
| Sec A0 / Gemini 7 (entry route, session separation) | Section 4; 5.1; 5.5 |
| Sec B1 / Gemini 7 (manifest, export, git in `osmon`'s trees) | Section 4 (`gs-run`); 5.4 |
| Sec S1 / Gemini Q1 (aiserver root; the mini-PC) | Section 2; section 7; 5.9 |
| Sec S2 / Gemini 6 (contradicted documents) | Section 9 |
| Sec S3 / Gemini 2 (Cloudflare) | 5.6 |
| Sec S4 (one-layer wall; `tailscaled.sock`) | 5.2 |
| Sec S5 / Gemini 3 (B1a keys, PIN, hidraw) | 5.5 |
| Sec S6 (session hygiene) | 5.1, 5.5 |
| Sec S7 / Gemini 8 (laptop standby) | Section 6 (dropped) |
| Sec S8 / Gemini Q5 (seed) | Section 9, last row |
| Sec N1 / Gemini 5 (tagging) | 5.7 |
| Sec N2 / Gemini 4 (polkit wording) | 5.1 |
| Sec N3 (web research wording) | Section 2 |
| Sec N4 / Gemini Q2 (one or two accounts) | One account, `osmonadmin`, kept small (5.1); Cloudflare off it (5.6). Decided (owner, 2026-12-29) |
| Gemini 1 (`input` group) | Out of date: `osmon` is in no other group (checked 2026-12-29); noted in 5.1 |
| Gemini 9 (`AllowUsers`, `from=` families) | 5.8 |

### Round 2

| Finding | Where answered |
|---|---|
| Sec F1 / Gemini 7 (hidraw, unplug, `ControlPath`, PIN check) | Section 4; 5.5 |
| Sec F2 / Gemini 2.1 (`gs-run` modes) | Section 4 (`gs-run`, two modes) |
| Sec F3 / Gemini 3 (`su` window, bootstrap, password, seed 5) | Section 4 (when the switch happens); section 9 seed 5 row |
| Sec F4 (copy then check, clean environment) | Section 4 (`gs-run`) |
| Sec F5 (approval tied to the reviewed commit) | Section 3 (how a change runs); section 8 gap 2 |
| Sec F6 / Gemini 1 (Cloudflare, browser out of `osmonadmin`) | 5.1 (console only); 5.6 (`gs-cf` account) |
| Sec F7 / Gemini 4 (diagnostics) | Section 3 (conditions 1–4) |
| Sec F8 / Gemini 6 (steward's root on AMDServer) | 5.8 (`gsstew`) |
| Sec F9 (cells' code and keys) | Section 3 |
| Sec F10 (backup contents) | Section 8 gap 3; 5.10 |
| Gemini 2.2–2.3 (log folder, export ingestion) | Section 3; section 4 (`gs-run`) |
| Gemini 5 (all ports, state file) | 5.2 |
| Gemini 8 (chats vs OS isolation; backup in checklist; seed row) | Section 3; 5.10; section 9 |
| Sec N1–N3 | Section 9; 5.1; section 7 |

### Round 3

| Finding | Where answered |
|---|---|
| Sec G1 (`/dev/uinput` injection) | Section 4 (the mask, now); 5.1; 5.9 |
| Sec G2 / Gemini 2 (token handoff: forged token, form, drop folder, input checks, `gs-cf` Titan discipline, wall) | 5.6; 5.2 |
| Sec G3 / Gemini 1 (log folder) | Sections 3, 4 (`root:osmonadmin 1775`) |
| Sec G4 / Gemini 4 (export binding: plain copy, jj change ID, clone source) | Section 4 (the export); section 3 |
| Sec G5 / Gemini 3 (SDDM PAM scoping, `osmonadmin` refused, `gs-cf` hygiene) | 5.1; 5.6 |
| Sec G6 (unit states) | Section 3, diagnostics condition 1 |
| Gemini 5 (service tokens) | 5.6, last bullet |

### Round 4

| Finding | Where answered |
|---|---|
| Sec R1 / Gemini 1 (drop folder: sticky blocks delete, no shared group) | 5.6 (`root:gscfdrop 2770`) |
| Gemini 2 (service token format) | 5.6, service tokens bullet |
| Sec N1 (SDDM refusal in the `account` phase) | 5.1 |

## 11. Status

Round 4: both reviewers LGTM with changes; the changes are applied in 0.5. Owner decided (2026-12-29):
aiserver is the admin seat (mini-PC rejected on cost) with one admin account, `osmonadmin`. Section 9
folded into Plan E rev 4 (`06_plan_E_amdserver.md`), E8 rev 0.16 (`09_plan_E8_controls_v0.1.md`), and
Seed 0.10 (`nobility_seed.md`) on 2027-01-01 (0.6 aligns the header, `ecdsa-sk` in 5.5, `gs-svc` in
section 3, and the B1 step 2 vs steps 4–5 SSH switch ordering in section 4 after Claude Opus Rounds 1–3
`docs/audits/plan_E_rev05_fold_r{1,2,3}_claude.md`); this file remains the authoritative admin-seat
specification.
