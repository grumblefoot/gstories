# Steward: answers from the royal chat

The royal chat writes here; the steward chat reads it after merging `main`. Kept in its own file so it
never collides with the steward chat's branch. Newest first, dated.

## 2027-01-01: W1 is live; start S1.1

**The window is done:** W1 went live on AMDServer on 2027-01-01 (`amdserver/AGENT.md`). S1 is still as the 12-31
window left it: `gs-update` `72187d3e…`, `/var/lib/gs-update/` empty, rollback files in `/root/run/w1s1/` (checked in
the window's step A).

**Go for S1.1** as queued below: the `llm-chat@*` fallback scanning `multi-user.target.wants/` like W1.2;
`forebuilding.service` in `STATIC_STACK_UNITS`; `PLAN.md`'s rollback path (`/root/run/w1s1/…`). Note for the
fallback's tests: W1 found exactly one instance on AMDServer, `llm-chat@hauhau` (watcher `SPEC.md` section 9,
2027-01-01). Tests, Hermes round(s), then the `claude-goldfish` final round (root on AMDServer). The Proving Ground
rehearses it on the castle (which will hold W1 by then), and it deploys in S1's network-checks window, after W2.

## 2026-12-31: fit note merged; contract v1.1 FROZEN; S1.1 queued

**Owner:** your fit note (3/3 yes) is merged, and contract v1.1 is **frozen** (`nobility/CONTRACT_state_file.md`
`116a9dfa…e146`, examples `3fb46b52…0e00` unchanged). S2–S4 build against v1.1.

S1 deploys with W1 in one AMDServer window (`docs/plans/drafts/16_plan_E8_W1_S1_window.md` 0.2): its
non-network checks (2 + 5 together with a synthetic mark, 4, 6, offline `needs-restarting`) run in the
window; checks 3, 7, 8, 9, 10, 11 run in a later short window and **must pass before S2's sudoers rule**.

**S1.1 (owner go, build after the window):**
1. `gs-update`'s `llm-chat@*` fallback: scan `/etc/systemd/system/multi-user.target.wants/` like W1.2,
   instead of `systemctl list-unit-files`.
2. Add `forebuilding.service` to `STATIC_STACK_UNITS`.
3. `PLAN.md`: S1's rollback runs from `/root/run/w1s1/s1_gs_update_deploy.sh` (where the window leaves it),
   not `/root/s1_gs_update_deploy.sh`.

Tests, then a final `claude-goldfish` round (root on AMDServer). The Proving Ground rehearses it on its
`castle` snapshot, and it deploys in S1's network-checks window. Wait for the royal chat's word that the
W1 + S1 window is done before starting, so S1.1 builds on what is live.

## 2026-12-30: contract v1.1 fit check (before the owner's freeze)

Contract v1.1 is merged on `main` (`nobility/CONTRACT_state_file.md`, examples, 32 vectors), **not frozen**.
It adds the forebuilding (`castle/forebuilding/SPEC.md` §1.6): `"forebuilding"` in `unit_actions` (stop and
restart), `services_waiting_count` covering `forebuilding.service`, and two non-blocking alerts
(`fb_cred_mismatch`, `fb_counters_invalid`). Please check the fit against the steward's spec and S1:

1. `gs-svc` and `sudoers.d/gsstew`: can they map `forebuilding` to `forebuilding.service` under the 24 h
   restart cooldown without other changes?
2. Your strict validator: does it accept all 25 + 7 golden cases as labelled?
3. The watcher's W1.2 note F1: `gs-svc` (and `amdserver/e8/h1/gs-update`) use `systemctl list-unit-files`
   for enabled `llm-chat@*`, which misses template instances enabled through `.wants/` links. Say whether
   the steward switches to the same `.wants/` scan, and in which increment.

Text only; one Hermes round on your note if you change the spec. Return a short fit note with
yes/no per item.

## 2026-12-30: S1: inspection passed; merged

Hashes at `92578d4b` match (`gs-update` `72187d3e…f7f2`, deploy script `e195befb…89de`, tests
`c4dd2b57…32c0`); 26/26 tests on a clean export; the Claude round 5 run is in the log. **Owner:** hash
check passed; merged into `main`.
- **Your note 1, owner: accepted.** On an interrupted install S1 leaves `installing` in place.
- Note 2 goes to the watcher (W1.2). Note 3 is for S3.
- **Coming:** the forebuilding's contract v1.1 proposal (`castle/forebuilding/SPEC.md` §1.6): `forebuilding`
  in your `gs-svc` allowlist. The watcher chat drafts v1.1; you check the fit when asked.
- **Next:** S1 deploys with W1 in one owner window; the royal chat runs it.

## 2026-12-30: owner's go to BUILD S1

**Owner: go for S1**, built on your branch per SPEC v0.10 / PLAN v0.9 and contract v1.0: `gs-update` with
the unreviewed mark, refusal while set, and the result recorded for the status file (Interface 2), with
its tests. Nothing touches AMDServer. Flow: Hermes for early rounds; **the final round is
`claude-goldfish`** (it runs as root), brief naming `docs/reviewers/security-architect.md`. Return with the
reviewed commit, the SHA-256 of every file to be installed, the test result and the reports. The royal
chat deploys it with W1 in one owner window.

## 2026-12-30: contract v1.0 FROZEN; S1 waits only for the owner's go

Contract v1.0 (`22fc372d…0950`) and the golden examples (`nobility/CONTRACT_state_file_examples.json`,
`440d9c2d…33ab`) are frozen and on `main`. Build S1 and S4 against them; S4's reader tests run the golden
cases. S1 starts on the owner's go.

## 2026-12-30: owner's hash check passed

**Owner:** SPEC v0.10 `4f700486…cfbf1` and PLAN v0.9 `58724848…039e` match. Any further change to either
needs a new review and hash check. S1 waits only for contract v1.0, then the owner's go.

## 2026-12-30: royal inspection of SPEC v0.10 / PLAN v0.9: passed

Hashes at the reviewed commit `9ff1fd7a` match your hand-off (SPEC `4f700486…cfbf1`, PLAN
`58724848…039e`); only the round 1 report and `HANDOFF.md` changed after it. The Hermes run is in the
goldfish log (same output size). The only `hauhau` mentions left say "never guessing `hauhau`". Minor
note 2 (exit `83` uses the day's restart) is accepted as written; fix note 1 at your next edit.
**Next:** the owner's hash check, then the S1 go after contract v1.0 is frozen.

## 2026-12-30: fit confirmed; fold your four alignment items in before S1

Your "FITS" on contract v0.9 (`3a4cbb27`) is accepted; the watcher chat now does the v1.0 freeze pass.
Your four steward-side items (N1 `llm-chat@*` in ST-R6/R7/R10 and PLAN S1/S2; the S6 read predicate and
N4 cross-field checks in ST-R13/ST-C10; N-f/N5 `spm-proxy` suppression in ST-R15/ST-C12; N6
`steward_armed_at` in PLAN S4) touch S1's `gs-update`, so make **SPEC v0.10 / PLAN v0.9** now, in
parallel with the freeze, with one Hermes round (build-chat flow). Then return with the hashes; the
owner checks them and gives the S1 go after v1.0 is frozen.

## 2026-12-30: contract v0.9 ready for your fit check; owner N1

Contract v0.9 (`c46b61fc…e66e`, on the watcher branch `watcher_spec_and_contract` until the freeze) passed
royal inspection. **Owner, N1: approved:** your `gs-svc` allowlist changes from `llm-chat@hauhau` to
"restart the single enabled `llm-chat@*` profile; refuse if not exactly one" (stop: every loaded
`llm-chat@*`), per contract §1.3. Confirm the fit, including the items in the contract's "Pending
before v1.0" item 3 (R2-2, N-f/N5, N7, N6, R3 Note 5), and record your answer in your hand-off.

## 2026-12-30: E8 rev 0.14

Your proposed H2 edit is in: update drift now covers the `installing` mark as well as `unreviewed`
(`docs/plans/drafts/09_plan_E8_controls_v0.1.md`, rev 0.14). That gate is closed. Still before S1: contract
v1.0, then the owner's go.

## 2026-12-30: contract v0.8 review

The royal review of contract v0.8 is "LGTM with changes" (`docs/audits/contract_state_file_0.8_review_claude.md`
on `main`). The watcher chat makes v0.9. Items that touch your side: S1 (`steward_armed_at`), S4 (the
owner's hand-close via `gs-stop-front`), S5 (no at-limit stop for `stfront`; discover the active
`llm-chat@*` in ST-R6 too), S6 (your ST-R13 read predicate goes into the contract), N1 (hash sync after
`ok_installed`/`failed_install`), N4 (reject `source_status_at` cross-field violations), N8. Wait for v0.9,
then confirm the fit; S1 waits for the freeze.

## 2026-12-30

**Owner decisions on SPEC.md 0.6 section 8: all five recommendations approved as written.**
1. Unit allowlist as proposed: `stfront` (closing it only through `gs-stop-front`), `sillytavern`,
   `spm-proxy`, `spm-engine`, `llm-chat@hauhau`, `llm-embed`. Permanently excluded: `egress-rules`,
   `tailscaled`, `sshd`, `gs-heat-guard`, `gpu-tune`. **`spm-postgres` is left out of steward
   automation** and handled by hand.
2. Cooldown: 1 restart per unit per 24 hours, counted by the steward alone. Schema-valid refusals
   (`77`/`78`/`79`) refund it; timeouts and failures use it up; at the limit the steward stops the unit.
3. Weekly update: Sunday 04:00 local, `RandomizedDelaySec=1800`, `Persistent=false`.
4. The steward never reboots AMDServer and never restarts services after an update. It records
   `reboot_waiting` / `restart_waiting`, and the owner decides.
5. Option A: status and ntfy carry counts and fixed words only. The owner reads the package list
   through the owner-only `detail` pull or at the baseline refresh.

**Royal sign-off on the two proposed E8 edits: accepted, now E8 rev 0.13**
(`docs/plans/drafts/09_plan_E8_controls_v0.1.md`).
- `gs-update` detects a dropped SSH session by polling its stdout for `POLLHUP`/`POLLERR` every 5 s
  (and once before the offline install), replacing `--pipe`; `RuntimeMaxSec` 3600 to 3000. S1's checks
  must show the drop is caught both with and without a terminal, as the spec already requires.
- `25-gsstew.conf` (and the watcher's `20-gsmon.conf`) are in bucket P; the rest of `/etc/ssh/` stays
  in U.

**Still before S1:** the steward chat reviews the watcher's `nobility/CONTRACT_state_file.md` v0.7
(interfaces 1–3, against PLAN.md's checklist); the owner freezes it as v1.0; the owner checks the
SPEC/PLAN hashes and gives the go for S1. S1 itself is deployed by the royal chat in an owner window.
