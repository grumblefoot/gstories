# Review round 2: plan E revision 0.2 (aiserver stays the admin seat): security architect (Claude)

2026-12-29. Brief: `plan_E_rev_admin_seat_0.2_review_brief.md`. Read-only; round 1's machine facts
re-checked and unchanged. Recorded by the royal chat from the reviewer's report (condensed, findings
complete).

## Section 11 answers

1. **Round 1 closed?** Mostly. Closed: S1 (on paper, owner to confirm), S2, S4, S5, S7, S8, N1–N4; Gemini
   1, 4, 5, 6, 8, 9. Partly: A0 (timing, `pam_u2f` on `su` meanwhile, hidraw wording: F1, F3); B1 (`gs-run`
   needs copy-then-check, clean environment, approval tied to the reviewed commit: F4, F5); S3 / Gemini 2
   (Cloudflare route vs 5.1, token handoff: F6); Gemini 3.1 (open hidraw handles: F1).
2. **Entry route sound?** Yes with F1–F5. Keeping `su` is acceptable only until `gs-run`, the manifest and
   `pam_u2f` exist, not until the tunnel opens (F3).
3. **Diagnostics safe?** Only with F7's conditions.
4. **Court model open points:** how the steward gets root on AMDServer (F8), where the cells' code lives
   (F9), what backups hold (F10).

## Findings

**F1. Should fix: hidraw claim (section 4, 5.5).** logind revokes input devices, but a hidraw handle an
`osmon` process opened while `osmon` was in front stays open after a VT switch (only the ACL changes).
Fix: unplug the Titan before Ctrl+Alt+F3, plug in at the console, unplug before F2; drop the claim that
logind handles it. (Belief, unverified: an open handle could send a FIDO reset just after power-up,
wiping all registrations: denial of service, prevented by the same discipline.)

**F2. Should fix: `sudo gs-run` doesn't fit AMDServer work.** Admin key handles and FIDO access belong to
`osmonadmin`; a root-run script would use root's SSH setup and give deploy scripts root on aiserver.
Fix: `gs-run <name>` runs as `osmonadmin` (no sudo) for AMDServer scripts; `sudo gs-run <name>` only for
scripts that change aiserver. Same export and manifest check.

**F3. Should fix: the `su` window erodes the manifest.** A takeover of `osmonadmin` through `su` from
`osmon` can edit the manifest, the export or `gs-run` and leave a backdoor that survives go-live (9a
rebuilds AMDServer, not aiserver). Fix: switch to the console route as soon as `gs-run`, the manifest and
`pam_u2f` exist (B1 steps 4–5), not at go-live; meanwhile `pam_u2f` touch plus PIN on `su` (the owner's
wish; stops silent escalation, not relay); at go-live re-baseline aiserver's admin side from the console
(`rpm -Va` on PAM, sudo, ssh, polkit; manifest re-read; `gs-run`'s hash against its review record).

**F4. Should fix: copy, then check, clean environment.** `gs-run` copies each staged input into a root- or
`osmonadmin`-owned 0700 work folder, hashes the copy, passes only the copy; runs scripts with `env -i`, a
fixed PATH (`/usr/sbin:/usr/bin`), the export as working directory; no `$HOME`, no `osmon` tree. Test: a
script that tries to source a file from `osmon`'s tree fails.

**F5. Should fix: tie approval to what was reviewed (gap 2).** Each reviewer names the commit ID and the
file's SHA-256 in its own output; the manifest update script computes the hash itself from the export at
that commit and shows the ID; the owner confirms it against the reviewer's ID, never the royal chat's
summary.

**F6. Should fix: Cloudflare session and token handoff (5.1 vs 4, 5.6).** Pick one route: the rare
`osmonadmin` SDDM session, a Cloudflare-only browser profile, the token pasted into `gs-run cf-token`
(stdin → 0600 file → tailnet SSH) in that session, then log out. Reword 5.1 ("terminal only, except the
Cloudflare session in 5.6"); `pam_u2f` on SDDM for `osmonadmin`. (A separate non-wheel browser account is
also fine, with a cross-account handoff.)

**F7. Should fix: diagnostics conditions.** (1) Numbers and fixed words only, size and schema checked on
aiserver; counts against fixed patterns, never matching lines (E-D4). (2) No new rights for `gsmon`;
root-needing reports pre-written by a root timer. (3) The request file is `osmon`'s one input to the
watcher: fixed words, rate-limited, separate from the state file the steward acts on (which `osmon` must
not be able to write). (4) Diagnostics pulls stay out of alert baselines.

**F8. Should fix: how the steward gets root on AMDServer.** Each forced command calls `sudo -n` on one
exact root-owned path with a matching `NOPASSWD` line in `/etc/sudoers.d/`, or starts a root unit through
a polkit rule scoped to that account and those units. Those files go in H2's P bucket. Name the steward's
AMDServer account (seed 2f doesn't).

**F9. Should fix: the cells' code and keys.** Watcher and steward code runs from the root-owned export,
never their homes; their SSH keys are generated in their own accounts by a `gs-run` script (only public
halves leave); their build chats write code into the repo and get no credentials; Royalty reads the
watcher's numbers from an exported copy.

**F10. Should fix: what gets backed up (gap 3).** E-D2 and plan E step 9: tester data isn't kept. The
off-site append-only backup holds the repo, manifest, recipe, specs and aiserver's admin-side
configuration, not tester chats (unless the owner decides otherwise and the testers' notice changes).

**N1.** Section 9, plan E step 2 row: also "daily alive push" → the watcher's tailnet pull plus heartbeat.
**N2.** 5.1: check `run0`, `pkexec` and `machinectl shell osmonadmin@` fail from `osmon` after polkit `pam_deny`.
**N3.** Section 7: losing aiserver takes down the admin seat, watcher, steward and ntfy together; the
missing heartbeat is the only signal.

Nothing else broken; section 9 consistent; dropping the laptop standby and deferring the several-castle
change key are good.

**Verdict: LGTM with changes.** F1–F10 before go-live; F2–F5 belong in the `gs-run` spec, settled before
B1 steps 4–5 are built.
