# Review round 3: plan E revision 0.3 (aiserver stays the admin seat): security architect (Claude)

2026-12-29. Brief: `plan_E_rev_admin_seat_0.3_review_brief.md`. Read-only. Recorded by the royal chat
from the reviewer's report (condensed, findings complete).

Checked on aiserver: `/dev/uinput` is `crw-rw----+ root root` with ACL `user:osmon:rw-`, from
`/usr/lib/udev/rules.d/40-kdeconnect-uinput.rules` (`kdeconnectd-26.12.0-1.fc45`: `TAG+="uaccess"`). KDE
Connect is not running. (Re-checked by the royal chat: confirmed.)

## Section 11 answers
1. Round 2 closed: all (F1–F10, N1–N3, Gemini 1–8); follow-ups G1 (same kind as F1), G3 (F2 broke the log
   folder), G4 (F5's commit binding).
2. `gs-cf` sound; handoff details and a forged-token path in G2.
3. Broke: G3, G4. G1 was present since 0.2.

## Findings

**G1. Blocker: `osmon` can inject keystrokes into the admin console.** Any `osmon` process can open
`/dev/uinput` while `osmon`'s desktop is in front and keep the handle after a VT switch (logind changes
the ACL, doesn't revoke open handles). A virtual keyboard types into the text console: after the owner's
login it can append to `~osmonadmin/.bashrc`, answer `gs-run`'s y/N or reuse `sudo`'s timestamp; the code
then runs as `osmonadmin` at every login. Write-only (no password theft), but enough. Fix: mask the rule
with an empty `/etc/udev/rules.d/40-kdeconnect-uinput.rules` (or remove `kdeconnectd`); reboot; check
`getfacl /dev/uinput` shows no user entry; 5.1 checks no device node grants `osmon` an input-injecting
ACL; the aiserver watch hashes both udev rule folders and `/dev/uinput`'s ACL (a future package could add
the same rule); keep `loginctl terminate-user osmonadmin` after each session. Cost: KDE Connect's remote
keyboard stops working. **Do it now**, with `ptrace_scope=1`, since the `su` exception and B1a are live.

**G2. Should fix: token handoff (5.6).** (1) A taken-over `gs-cf` could drop a token for the attacker's
own tunnel; `gs-run cf-token` decodes it (believed base64 JSON with account tag and tunnel ID; confirm in
the spec), refuses an account tag other than the one pinned in the manifest, shows the tunnel ID. (2) "A
small form" = a stdin script in a terminal in `gs-cf`'s session, not a web form. (3) The drop file is
opened `O_NOFOLLOW`, regular, owned by `gs-cf`, one link, size-capped; its folder root-owned, group
`gs-cf`+`osmonadmin`, sticky `1770`, `osmon` outside.

**G3. Should fix: log folder.** `/var/log/gs-run/` `root 0755` can't take logs from the non-sudo mode:
make it `root:osmonadmin 0775` (files `0644`), or a root helper takes logs on stdin.

**G4. Should fix: tie the export to the reviewed commit.** (1) Drop the plain-copy option, or check each
file's SHA-256 against the reviewer's. (2) Use the full git commit hash, never jj's change ID (it survives
edits). (3) Fill the clean clone from the private remote or a `git bundle` root checks against the
reviewed hash; root never fetches from `osmon`'s repo path.

**G5. Nit:** refuse `osmonadmin` at the SDDM login (`pam_succeed_if`); `gs-cf`: no linger, a system
browser package, Titan discipline for the Cloudflare login too.
**G6. Nit:** diagnostics "unit states" are systemd's fixed words, never unit names.

Good as written: the `su` exception and its end; `gs-run`'s modes, clean environment, copy-then-check;
diagnostics conditions; `gsstew`; backup contents; section 9.

**Verdict: Not ready** (G1). With G1–G4: LGTM with changes.
