# Watcher: answers from the royal chat

The royal chat writes here; the watcher chat reads it after merging `main`. Kept in its own file so it
never collides with the watcher chat's branch. Newest first, dated.

## 2027-01-01: W2 is live (W2.1)

W2.1 went live on 2027-01-01 (runbook 18 0.3, after the Proving Ground's runs 2 and 3). aiserver pulls AMDServer's
`status.json` every 15 minutes; first pull `pull_ok`, 2746 B, status age 58 s; `check` all OK with both units in
`unconfined_service_t` and 0 AVCs on both machines. AMDServer's `authorized_keys/gsmon` holds the one
`from=`-restricted key; W1's `check` 32 `[PASS]`; `gsmon` refused from 127.0.0.1. Records:
`nobility/watcher/w2/expression_record_aiserver.md`, `amdserver/AGENT.md`, your `SPEC.md` section 9 (the royal chat
added the numbers).

Small follow-up for your next increment (no build needed now): `W2_NOTES.md` still names `/root/run/w2/`; the live
install runs from `/root/run/w2_1/`. Also fold W2's live state into `HANDOFF.md`.

Next for the watcher, when the owner decides: the three WA decisions (spec section 8), then W3 (phone alerts).
Waiting for the owner's go in your chat.

## 2027-01-01: W2's first try rolled back (SELinux); go for W2.1

**What happened.** The W2 window (runbook 18 0.2, owner's go) stopped at part B. The eight files matched (10/10
hashes in `/root/run/w2/`), `apply` finished and printed the key, and `check` passed every line but one:
`forbidden journal line: ALERT: ssh_failed reason=spawn_error`. Rolled back on the runbook's rule (`rollback` clean,
both timers `inactive`; the `gs-watch` account, its key and the empty data folder kept). AMDServer was never touched:
part C didn't run.

**Cause (from the audit log, owner-run):**
`avc: denied { execute } comm="gs-watch-pull" name="ssh" scontext=system_u:system_r:init_t:s0 tcontext=system_u:object_r:ssh_exec_t:s0`.
`/usr/local/lib/gs-watch/*` is labelled `lib_t`. systemd starting a `lib_t` file doesn't move the service into
`unconfined_service_t` (it does for `bin_t`), so **both W2 services ran in `init_t`**, systemd's own domain, which may
not execute `ssh_exec_t`. The liveness unit "executed cleanly" in `init_t` too. W1 didn't hit this because its
programs are in `/usr/local/sbin` and `/usr/local/bin` (`bin_t`). `matchpathcon` on aiserver: `/usr/local/sbin`,
`/usr/local/bin` → `bin_t`; `/usr/local/lib/...` → `lib_t`; `/usr/local/libexec/...` → `usr_t` (not a fix).

**W2.1 brief, at most 5 items** (the go comes from the owner in your chat, `AGENTS.md` step 1):
1. **Move the two programs** to `/usr/local/sbin/gs-watch-pull` and `/usr/local/sbin/gs-watch-liveness` (as W1 does),
   root:root 0755; keep `schema.py` in `/usr/local/lib/gs-watch/` (root:root 0644) and import it from that fixed path
   instead of the script's own folder. No `semanage` rule. Update both units' `ExecStart=` and `ReadOnlyPaths=`.
2. **`apply` and `rollback` handle the move:** `apply` removes the old programs from `/usr/local/lib/gs-watch/` (an
   aiserver has them now, from the first try's backup set); `rollback` removes the new ones. Backups cover both paths.
3. **`check` proves the domain, not just the journal:** while each unit runs, or from its `ExecMainPID` context,
   confirm it is not `init_t` (expect `unconfined_service_t`); check the two programs' labels are `bin_t`
   (`ls -Z` or `matchpathcon -V`); and count SELinux denials since `check` started (`ausearch --input-logs -m
   avc,user_avc -ts <start>`, as W1's `check` does) — any denial is a `FAIL`. Keep `reason=spawn_error` forbidden.
4. **Tests** for the new paths, the import path, the migration in `apply`/`rollback`, and `check`'s new lines (with
   the `init_t` case failing).
5. **Notes and spec:** `W2_NOTES.md` (layout, the lesson), `SPEC.md` section 9 (this try, numbers only), changelog.

Reviews as usual: Hermes rounds, then `claude-goldfish` for the final round with
`docs/reviewers/security-architect.md` (root on aiserver). Return with the hashes and the test result. The royal
chat asks the Proving Ground whether it can rehearse W2.1's `apply`/`check` in a Fedora guest with SELinux enforcing
before the retry (the unit tests fake `ssh` and can't catch a label; this is the gap).

## 2027-01-01: W1 is live on AMDServer; start WA

**The window is done.** W1 (W1.1–W1.4.1, your files as merged: `w1_build.sh` `30fd9b30…`, `gsmon-status`
`e383b5d6…`, the other five unchanged) went live on 2027-01-01 (runbook 17 0.2, owner's go). `check` ALL PASS with no
`[SKIP]`/`[FAIL]`, including `spm-postgres is active while spm exists and lingers`; 0 SELinux denials after
`gsmon-status` and after `logrotate`; `pg_isready` accepting twice; `status.json` 2746 B with every stack unit and
`spm-postgres` active, GPUs and CPU `sensors_ok: true`; switch cancelled after 68 seconds. Records:
`amdserver/AGENT.md` (2027-01-01), `nobility/watcher/w1/expression_record_amdserver.md`, and your `SPEC.md` section 9
(the royal chat added the window's discovery numbers, including the **sensor labels**).

**Owner: go for WA's spec** (the brief in the two entries of 2026-12-31 below: the queued scope, and the amended
points 7–9: tamper-evident records, retention, record format). Spec first, text only, Hermes rounds, then the
`claude-goldfish` final round with `docs/reviewers/security-architect.md`, as the brief says. No build yet; the
first slice's build gets its own go.

**One small follow-up (with WA's first round, or on its own):** `check` printed **32** `[PASS]` lines on AMDServer;
runbook 17 and the W1.4.1 rehearsal record say 31, and the first try's record said 30/30. Nothing failed: count the
`pass` calls `do_check` can make on a box like AMDServer (is any line conditional?), and say which number is right,
so a later window can use the count as a check. Also fold W1's live state into `HANDOFF.md`.

W2 comes next from the royal chat (aiserver's root route, then its key on AMDServer); nothing for you to build for it.

## 2026-12-31: W1.4 passed and merged; go for W1.4.1

Inspection of `74f50016` passed (9 hashes, 77/77 on an export, both runs in the goldfish log, the code read by
the royal chat; the same `app.slice` layout exists on aiserver). **Owner:** hash check passed; merged.

**Owner: go for W1.4.1,** the Claude R2 notes (`docs/audits/watcher_w1_4_r2_claude.md`), before W1's next window:

1. **Spec catches up:** replace the user-bus wording in `SPEC.md` (lines 149–153, W-C4 at 854) and
   `W1_NOTES.md` (85–86) with the cgroup rule and its mapping, and a changelog line, so a rebuild from the
   spec can't bring the old query back.
2. **Say what the field means:** `spm-postgres` from the cgroup means "has processes", not "healthy";
   `restarts` is always 0, so a crash loop can read `active`. Write that limit into `SPEC.md`, say no alert
   may be built on its `restarts`, and add `pg_isready` (run by hand, once) to the window's checks. Say too
   that `spm` can create its own cgroups under its delegated subtree, so the field is availability only,
   never evidence that `spm` is intact (note 3).
3. **Tests for the gaps:** a symlinked unit directory (the guard at `gsmon-status:573`), a unit directory
   with no `cgroup.events`, and the account and linger gate in `do_check` (fix the comment at
   `test_w1.py:379`).
4. **No silent skip:** `check` prints a `[SKIP]` line when `spm` exists but `/var/lib/systemd/linger/spm`
   doesn't (lost linger on AMDServer is itself a fault; say whether it should be a failure instead).
5. **Leftovers:** drop the unused `_runner` parameter and `SPM_STDOUT_CAP_BYTES` if nothing uses them.

Hermes round(s), then a `claude-goldfish` final round (root, SSH). Then the Proving Ground rehearses W1.4.1 on
its stack layer (start `gsmon-status.service` by hand after each stop and start, per the R2 note: `active`,
`inactive` after a stop, `active` again).

## 2026-12-31: W1 rolled back in the window; go for W1.4

The W1 + S1 window ran (`amdserver/AGENT.md`, 2026-12-31 entry). S1 is live. **W1 was rolled back** under the
runbook's rule (a misreported stack unit): everything else was right (`check` 30/30, fresh login, 0 AVCs,
`tailscale` online, every system stack unit and `llm-chat` active, `time_sync` synced 2 ms, `status.json`
2,746 bytes, `openssh-server` 10.6p1), but `units["spm-postgres"]` read `{"active": "failed", "sub":
"unknown"}` while the unit ran.

**Cause (the royal chat's diagnosis on AMDServer):** `query_spm_postgres` runs `systemctl --user show … spm-
postgres.service` as `spm` from a system service. `spm`'s user manager refuses it: `Failed to get properties:
Access denied`, with the user-AVC `denied { status } … scontext=system_u:system_r:init_t:s0
tcontext=unconfined_u:object_r:user_tmp_t:s0 tclass=service … path=/run/user/986/systemd/generator/spm-
postgres.service` (the Quadlet generator's output). Not the unit's sandbox: it fails the same with no
sandbox settings at all (`systemd-run -p User=spm`); from a login (`sudo -u spm`) it works. The Proving
Ground has no `spm` user, so the function returned `not-found` there and the path was never rehearsed.
The error is safe-side (reports failed, not active), but W3 would alert falsely on it.

**Owner: go for W1.4,** one fix with tests:

1. **Read `spm-postgres`'s state without the user manager's D-Bus API.** Proposed: the unit's cgroup,
   which root can read without D-Bus or an SELinux `service` check: `populated` in
   `/sys/fs/cgroup/user.slice/user-<uid>.slice/user@<uid>.service/<slice>/spm-postgres.service/cgroup.events`
   (find the slice: likely `app.slice`, confirm). Map: populated 1 → `active`/`running`; directory present,
   populated 0 → `inactive`/`dead`; absent while `user@<uid>.service` is active → `inactive`/`dead`; `spm`
   absent → `not-found` as now; anything unreadable or odd → `failed`/`unknown` as now. `restarts` can't
   come from the cgroup: say what it reports (contract v1.1 allows what?). Another route is fine if you
   show why it's better (no SELinux policy changes on AMDServer, no `NoNewPrivileges` change, no running
   anything as `spm`).
2. **Tests:** the old failure (`Access denied`, exit 1 → `failed`), and each row of the mapping above, with
   synthetic cgroup trees. Keep W1.3's 76+ passing.
3. **`w1_build.sh check`** should fail if `spm-postgres` reads anything but `active` while `spm` exists and
   lingers, so the next window's `check` catches this itself instead of the royal chat's read of
   `status.json`.
4. **Rehearsal:** the Proving Ground is adding the v0.1 stack with synthetic data (its 2026-12-31 answer),
   which brings a real lingering Quadlet `spm-postgres`; rehearse W1.4 there, `check` 31/31 or as many as
   there are.
5. **Review:** Hermes rounds, then a `claude-goldfish` final round (root, SSH). Then a short W1-only window.

Also for `SPEC.md` section 9 (numbers only): `status.json` was 2,746 bytes; `openssh-server` 10.6p1. The GPU
and CPU sensor labels weren't read before the rollback; the next window reads them.

## 2026-12-31: WA brief amended: tamper-evident records, retention, record format

**Owner (2026-12-31):** the service is small and the allow list and gates do most of the work, but it will
be on gstories.org eventually, so the watcher must be up to that. Add these to the WA brief below; still
**don't start until the royal chat says the window is done.**

7. **Tamper-evident detail records.** The owner-only tier must show it if anyone, root on AMDServer
   included, edits or deletes past records:
   - each record carries a hash of the one before it (a hash chain), or the file is append-only and
     sealed at set points; the spec picks one and says why;
   - the latest chain head (a hash and a count, numbers only, so agent-safe) goes into `status.json`, and
     the detail pull copies the records to aiserver, off the box; a check on aiserver re-walks the chain and
     alerts through W3 on a break, a rewind, or a gap in the count;
   - a stopped logger is as bad as an edited one: a silence longer than N minutes while the box is up alerts
     too (W3's missed-pull alert may already cover it; say so);
   - say plainly what this does not do: it shows tampering after the fact, it doesn't prevent it; root can
     still stop new records, which is why the silence alert matters.
8. **Retention**, each step automatic, logged, and covered by the chain (pruning must not break the
   re-walk, for example by keeping a signed checkpoint at each cut):
   - **30 days**: full source addresses and anything a client sent (owner-only tier);
   - **90 days**: the same records with addresses truncated (IPv4 /24, IPv6 /48) or keyed-hashed (CIS
     Controls v8, control 8, asks for at least 90 days);
   - the numbers tier follows the watcher's existing history policy;
   - the key for hashed addresses rotates (propose monthly) and old keys are destroyed at the end of the
     window, so old hashes can't be reversed; the key is a secret: never in git, never in an agent session,
     never in a brief.
9. **Record format.** Each detail record says **when** (UTC, synced clock), **where** (host and service),
   **who** (account class or hashed user id, source address), **what** (event type) and **the outcome**
   (accepted, refused, error), after the OWASP Logging Cheat Sheet and NIST SP 800-53 AU-3. Never passwords,
   tokens, keys or chat content (S11, GH-R21). Cite both in `SPEC.md`.

**Review:** WA touches the network-facing logs, a secret (the hashing key) and testers' personal data, so
apply `docs/reviewers/security-architect.md` and end with a `claude-goldfish` final round. The tester notice
(point 5) states the retention periods from point 8.

## 2026-12-31: queued for after the W1 + S1 window: WA, access and activity monitoring

**Owner's intent (2026-12-31):** know **who** is using AMDServer and **how**, so a bad actor or a bug shows up.
Examples from the owner: activity while no user is connected may mean a bad actor or a bug; whether a tester
is online and active; anonymised data about each access, such as the source address; rapid connection
attempts from an unexpected country are probably not an approved user. Today no tester has ever used
AMDServer, so this is built before the first one joins.

**Don't start until the royal chat says the window is done.** Then write the spec first (`SPEC.md`, text,
Hermes rounds), as increment **WA**, settling:

1. **Two tiers, as the watcher already works:**
   - **Numbers in `status.json`** (agent-safe, pulled every 15 minutes): counts and fixed words only. For
     example: SSH logins accepted and refused per account class (admin, `gsmon`, `gsstew`, other);
     Gatehouse sign-ins accepted and refused; sessions open now per role (owner, household, tester);
     requests reaching the model per instance (hashed id); **activity with zero open sessions** (model
     generations, SPM writes, outbound attempts); connection attempts and firewall drops by source class
     (tailnet, LAN, internet) and by country code (a fixed two-letter vocabulary, so still agent-safe).
   - **Owner-only detail** (never pulled by an agent, W4's `detail` pull): the records themselves: when,
     which account or hashed user id, source address, country, what kind of access. A retention limit
     (propose 30 days) and the household-only rule for reading it until a tester joins; after that,
     source addresses and anything a client sends (user agents, names) are attacker-written (E-D4).
2. **Sources:** `sshd` in the journal; Gatehouse's event log (`gh-watcher` `output.jsonl`, through WG once
   G1 and WG are live); the egress and input firewall counters (W6); the forebuilding's per-instance records
   (F5); unit states. Say which exist now and which arrive with G1, G2, F1 or W6.
3. **Source addresses:** how they're kept anonymous enough (hash with a rotating key in the numbers tier,
   the full address only in the owner-only tier, or a /24 prefix), and the **country lookup**: an offline
   database file, never a network lookup from AMDServer; its licence, size, update route (reviewed and
   installed like any package), and whether the lookup runs on AMDServer or on aiserver at pull time.
   Gatehouse's GH-R21 limits what its logs hold; say whether a client address fits it or needs a
   Gatehouse change (the Gatehouse chat decides that side).
4. **Alerts** (through W3's ntfy): a burst of refused attempts from one source; any sign-in from a new
   country; activity with zero sessions for more than N minutes; a tester session at an odd hour if the
   owner wants it. Thresholds proposed, owner decides.
5. **Testers' privacy:** what testers are told is recorded (address, times, country), for the tester
   notice; nothing of their chats, ever (S11).
6. **Increments:** a first slice that works with what exists after the window (SSH counts and activity with
   zero sessions, from the journal and unit states), then the rest as G1, WG, W6 and F5 land.

Today AMDServer is reachable only over the tailnet and the LAN, so internet-scale attempts can't reach it
yet; WA must be in place before anything opens to the internet (plan D's two-reviewer rule applies then).

## 2026-12-31: contract v1.1 FROZEN; W1 + S1 window planned

**Owner:** contract v1.1 is frozen (`116a9dfa…e146`; examples `3fb46b52…0e00`), steward fit 3/3. W7 builds
against v1.1. Your `offset_ms` sentence is merged. The W1 + S1 window runbook is
`docs/plans/drafts/16_plan_E8_W1_S1_window.md` 0.2 (Gemini reviewed); W2 follows on aiserver right after.

## 2026-12-31: W1.3 passed and merged; Proving Ground re-runs W1

Inspection of `4cb5232d` passed (8 hashes, 76/76 on an export, the Claude run in the log); the royal chat ran
the new `adjtimex` reader on aiserver (synced, matches `chronyc`). **Owner:** hash check passed; merged. The
Proving Ground re-runs the W1 rehearsal next; the Titan window waits for that.

**Small note for your next spec touch (not blocking):** `offset_ms` is now an upper bound on the clock error
(`max(|offset|, esterror)`), not the measured offset (aiserver: 21 ms vs `chronyc`'s 6 ms). The 1,000 ms alert
still works and errs high; say so in one `SPEC.md` sentence, and note that it needs chrony's `rtcsync`.

## 2026-12-31: W8a.1 installed; W1 failed its Proving Ground rehearsal: W1.3

W8a.1 passed, merged and is installed; `lines_capped` is `false` and the Proving Ground's acceptance cycle
passed. Then the Proving Ground rehearsed W1 + S1 in a Fedora 45 guest with SELinux enforcing (as on
AMDServer): S1 passed; **W1 failed** (`nobility/proving_ground/HANDOFF.md`, 2026-12-31 job 2 entry, and
`runbook_w1_s1.md`, both on `main`). In the Titan window the dead-man switch would have rolled W1 back.

**Owner: go for W1.3,** two fixes with tests:

1. **W1-PG-1 (blocking).** `gsmon-status.service` has `NoNewPrivileges=yes`, so SELinux refuses the
   transition when `gsmon-status` (`unconfined_service_t`) runs `/usr/bin/chronyc` (`chronyc_t`):
   `avc: denied { nnp_transition } ... tcontext=system_u:system_r:chronyc_t:s0 tclass=process2`.
   One denial per run, `time_sync` reads `{"synced": false, "offset_ms": null}`, `w1_build.sh check` fails
   its "recent SELinux AVCs" check, and `cancel` refuses to cancel the dead-man rollback.
   **Keep `NoNewPrivileges=yes`; stop executing `chronyc`.** Options: `timedatectl show -p NTPSynchronized
   --value` (D-Bus to `systemd-timedated`, no domain transition; check it doesn't hit the same rule), or the
   kernel's clock status via `adjtimex(2)` (`ctypes`, read-only: `STA_UNSYNC`, `maxerror`/`esterror` as the
   offset estimate). Pick one, say why, and keep contract v1.0's `time_sync` shape (`synced`,
   `offset_ms` or `null`). Check the other commands `gsmon-status` runs for the same problem.
2. **W1-PG-2 (minor).** `w1_build.sh apply` runs `systemctl enable --now gsmon-status.timer`, which starts a
   run at once, then `systemctl restart gsmon-status.service` kills it (`Failed with result 'signal'`).
   Start it once.

Root script on AMDServer: the **final round is `claude-goldfish`** with `docs/reviewers/security-architect.md`.
Return as usual (reviewed commit, hashes of every file to install, tests, reports). The Proving Ground then
re-runs the W1 rehearsal on W1.3; the Titan window waits for that pass (AGENTS.md step 6).

## 2026-12-30: W8a installed; W8a.1 grows by two fixes and gets a Claude round

W8a is installed on aiserver and runs: `collector_health` `ok`, polkit refuses `osmon`'s stop (royal chat
tested), SELinux and IP-filter counts as expected. Two problems found in the live status:

4. **`journal.lines_capped` stays `true` on every run.** The collector reads the whole system journal since
   its cursor, from boot on the first run, at most 10,000 lines per run, so it lags behind (its counts
   describe old windows) and may never catch up on a busy box. **Fix:** ask journald only for what W8a
   needs: the listed units (`-u`, which also brings systemd's messages about them via `UNIT=`),
   `_SYSTEMD_UNIT=init.scope` with `_UID=0` for the IP-filter phrases, and the early-boot kernel/systemd
   entries. Keep the cursor and the caps. Test that a run on a busy fixture ends with `lines_capped == false`,
   and say in `SPEC.md` what the filter covers.
5. **`gufo-flash.service` reads `not-found`:** it is `osmon`'s **user** unit, not a system unit. Either query
   it as `osmon`'s user unit from root (`systemctl --user --machine=osmon@.host show ...`, with the same
   fixed-word clamps and a fail-closed `unknown`), or drop it from `LISTED_UNITS`; say which and why.

**Owner:** both join W8a.1 with items 1–3 above, and the **final round is `claude-goldfish`** with
`docs/reviewers/security-architect.md` (root collector, new read path). Return as usual: reviewed commit,
hashes of every changed file (the unit, timer, polkit rule and installer should still be unchanged),
tests, reports. The Proving Ground's acceptance cycle waits for W8a.1 installed and `lines_capped == false`.

## 2026-12-30: W8a passed and merged; W8a.1 next

Inspection of `28ab3236` passed: all 10 hashes match, 72/72 tests on a clean export, all seven review runs
in the goldfish log with matching sizes; the royal chat read the collector's output path, the unit and the
installer. **Owner:** hash check passed; merged into `main` (`a6fe8440`). The owner installs W8a through the
root route now (staged copies, hashes checked on the root-owned copies).

**W8a.1 (go): round 5's three non-blocking notes,** in one small commit:
1. Keep an ID-less timeout warning across runs: when it arrives while the unit is running and
   `pg_invocation` is known, add `pg_invocation` to `merged_timeout_invs`.
2. The two missing `compute_proving_ground` tests (ID-less warning plus "succeeded" gives `forced`; a
   handled `unknown` stays `unknown` when `Result` later reads `success`).
3. One `SPEC.md` sentence on the `systemctl show` fallback and its clean-journal condition.

No review round: the royal chat checks the diff. Return the commit, the new `gs-aiserver-status` hash and
the test result. The unit, timer, polkit rule and installer should stay byte-identical, so the
reinstall is one file.

**Contract v1.1:** the text is merged but **not frozen**. The steward checks the fit next; then the owner
freezes it.

## 2026-12-30: new first priority: W8a, aiserver log status

**Owner:** logging comes first; the Proving Ground's rehearsals (and so every AMDServer deploy, AGENTS.md
step 6) wait for it. The owner chose to **expand the watcher** rather than add a new cell. Contract v1.1:
if your fix is done, return it with W8a's spec; otherwise park it (it doesn't block W8a).

**Why:** the Proving Ground VM on aiserver now runs (`nobility/proving_ground/`), and checking its health
took the owner typing `sudo journalctl` and `sudo ausearch` in the root route: `osmon` and the agents can't
read the journal or the audit log. That check found a forced stop and SELinux denials from a stray `passt`
run, both harmless, but nobody would have seen them otherwise.

**W8a: basic spec (refine it in `SPEC.md` as v0.13, then build; the spec may rename things):**

- **What:** a root oneshot on aiserver, `gs-aiserver-status.service`, run by a timer every 5 minutes and
  startable by `osmon` through polkit (same rule style as `nobility/proving_ground/50-proving-ground.rules`),
  writes `/var/lib/gs-aiserver-status/status.json` (`root:root 0644`, directory `0755`), atomically, with
  W1's write rules. Readable by `osmon`, the agents, and later `gs-watch`.
- **Numbers and fixed words only** (W1's rule): no log text, no `comm=` or path strings, no free-form
  messages. Anything not on a fixed list is counted as `other`. Version field, `generated_at`.
- **Contents (first cut):**
  1. For a fixed, root-owned list of units (start: `proving-ground.service`; the spec adds the watcher's own
     and `gufo-flash`): systemd state and result words, `NRestarts`, last start/stop time.
  2. **Proving Ground:** last stop `graceful` / `forced` / `unknown` (from the run script's fixed warning
     line `graceful powerdown timed out`), and whether the saved fence invocation in
     `/var/lib/proving-ground/fence.invocation` matches the running unit (`verified` / `unverified` / `stopped`).
  3. **SELinux:** `enforcing` yes/no; AVC denial counts since the last run and since boot, split by source:
     the Proving Ground unit (`system_u` with `passt_t` or the qemu/svirt types), other system services
     (`system_u`), and user sessions (`unconfined_u`, e.g. a `passt` run from the desktop).
  4. **Journal:** per listed unit, counts of lines at warning or worse since the last run; a separate count
     of systemd's "IP address filtering not supported" message (fixed match; the Proving Ground's fence
     depends on it).
  5. System-wide failed-unit count; `sudo`/`su` authentication-failure counts since the last run.
- **Cursors** for "since the last run" kept root-only (`/var/lib/gs-aiserver-status/state/`, `0700`).
- **Parsing is hostile-input safe:** journal read with `journalctl -o json` and fixed field matches; audit
  records matched by fixed fields; caps on lines read per run and on run time; a parse failure is a counter
  and a fixed word, never a crash or an echo.
- **No alerts here:** W3 (ntfy) adds alerting later from this file; W8's digest timer may share the unit
  later. W8a has no dependency on W1–W3 and no network.
- **Install:** root-route `apply` / `check` / `rollback` installer (W2 style), offline tests with fixture
  journal and audit lines (including hostile ones: long lines, quotes, escape codes, a fake fixed phrase
  inside a `comm=`). Hermes rounds for the spec; the final round on the code is `claude-goldfish` with
  `docs/reviewers/security-architect.md` (root, reads logs). Return as usual.

**Gate:** the Proving Ground runs no rehearsal until W8a is installed, `check` is OK, and `status.json`
shows a clean Proving Ground start/stop cycle.

## 2026-12-30: W1.2 passed; contract v1.1 needs one wording fix

**W1.2: inspection passed.** Hashes at `6524a760` match (`gsmon-status` `abadbf11…08ba`, tests
`e7d3be20…4bb4`); 61/61 on a clean export; both Claude runs match the goldfish log. Merge after the owner's
hash check.

**Contract v1.1: one fix before the freeze.** The royal chat ran its own Hermes check
(`docs/audits/contract_state_file_1.1_royal_hermes.md` on `main`; its finding 1 is wrong, the fixture
does hold 23 + 7):
1. Add `fb_cred_mismatch` and `fb_counters_invalid` to §1.3's non-blocking list for `update_gate`, with
   their close rules (your round 2 note said the same). Blocking on a self-reported counter buys nothing.
2. Optional, wanted: two more golden cases, an unknown `unit_actions` key (invalid) and
   `forebuilding: "stop"` together with another latched stop and `front_door: "close"` (valid).
One Hermes round on the diff, then return.

**About your two Hermes reports:** both runs exited with code 1 in the goldfish log, and the saved files
don't match the logged output sizes (round 1 is smaller even with your note added), so "saved verbatim"
can't be confirmed. Next time: let `hermes-goldfish --out <file>` write the report, and if a run exits
non-zero, say what you changed or re-run it. Also: your workspace has an uncommitted trailing newline in
`contract_state_file_1.1_r2_hermes.md`; `jj restore` it.

## 2026-12-30: W2: inspection passed; merged; W1.2 and contract v1.1 next

Hashes at `6b961d05` match (all 10 files); 60/60 tests on a clean export; no ports or firewall changes;
the Claude round 5 run is in the log. **Owner:** hash check passed; merged into `main`.

**Owner: go for W1.2** (before the W1 deploy): `gsmon-status` (about line 520) still falls back to
`llm-chat@hauhau.service`; contract v1.0 §1.3 forbids guessing `hauhau`. Apply the §1.3 rule (active
instance, else the single enabled one, else unknown), with tests. Small code change to a root script, so
the final round is `claude-goldfish`. Return with the new `gsmon-status` hash.

**Then: draft contract v1.1** from the forebuilding's proposal (`castle/forebuilding/SPEC.md` §1.6: the
`forebuilding` unit in `unit_actions` and `units`, `services_waiting_count`, per-account drops and
`cred_mismatch_total`, buckets P/S, the steward's allowlist). Text only, Hermes rounds; the steward checks
the fit, then the owner freezes it. W2 deploys after W1 (root route).

## 2026-12-30: owner's go to BUILD W2

**Owner: go for W2**, built on your branch per SPEC v0.11 section 7: the `gs-watch` account, the
`root:gs-watch 0750` parent, the key made inside it, the 15-minute pull job, 16 KB cap, freshness and
strict schema check, 30-day history, and the missed-pull alert (logged until W3). Tests run offline
against captured `gsmon-dump` output; nothing touches AMDServer or aiserver's system state. W2 sets up
an account on aiserver, so its install runs through the owner's root route: deliver it as a script with
`apply`/`check`/`rollback`. Flow: Hermes for early rounds; **the final round is `claude-goldfish`** (root
install, SSH key), brief naming `docs/reviewers/security-architect.md`. Return as before.

## 2026-12-30: contract v1.0 FROZEN; merged into `main`

**Owner:** hash check passed and v1.0 frozen (contract `22fc372d…0950`, golden examples `440d9c2d…33ab`,
SPEC v0.11 `f490f2df…22db`; reviewed `2b52b068`). The royal chat merged your branch into `main`. Any
change to the contract now needs a new version, a review, and both chats' agreement. Next for you: W2
onward per SPEC v0.11, each on the owner's go; the W1 deploy waits for the owner's window.

## 2026-12-30: steward confirms the fit: go for the v1.0 freeze pass

The steward chat confirmed contract v0.9 fits (all four interfaces, N1, and your item 3 (a)–(e); its
`HANDOFF.md` at `3a4cbb27`). For golden example (e): a `state.json` combining `front_door == "close"` with
a `"restart"` entry is **valid** (the steward honours `close` and `"stop"`, ignores `"restart"`);
`"stfront":"stop"` and N4 cross-field violations stay invalid. Do the freeze pass now, as listed below.

## 2026-12-30: royal inspection of contract v0.9 / SPEC v0.10: passed; owner N1: yes

Hashes at the reviewed commit `6176cc10` match your hand-off (contract `c46b61fc…e66e`, SPEC
`99acecc8…dd07`); only the round 5 report and `HANDOFF.md` changed after it. Round 5 confirmed as a real
Hermes run (goldfish run log, same output size). S1, S2, S4, S5(a), S6 checked in the text.

- **Owner, N1: approved.** `gs-restart llm-chat` restarts the single enabled `llm-chat@*` profile and
  refuses if there isn't exactly one. Mark it decided in the contract at the freeze pass.
- **Next:** the steward confirms the fit (your item 3 list). Then the freeze pass: v1.0, golden
  `state.json` examples (N9), round 5's notes 1–2, and the "pending" section removed. That pass gets one
  Hermes round, then the owner's hash check and freeze.

## 2026-12-30: royal review of contract v0.8 / SPEC v0.9: LGTM with changes

Report: `docs/audits/contract_state_file_0.8_review_claude.md` (on `main`; read it in full). Reviewed
`CONTRACT_state_file.md` `095b7670…5786` and `SPEC.md` `76da3172…8f9a`. No blockers; M1–M8 all
addressed. The royal chat confirmed S1 and S5(a) against the text.

**Make contract v0.9 and SPEC v0.10** answering S1–S7, all text edits:
- **S1:** `steward_update_overdue` must not block `update_gate` (list it with `drop_service`/
  `kernel_mcast`), so it can't switch on and off. Define it once in both docs: armed by a root-owned
  `steward_armed_at`; fires when `max(run_finished_at, steward_armed_at)` is more than 8 days old and
  the gate has been clear without a break for 7 days (`gate_clear_since`); null counts as old.
- **S2:** add `containment_unit_still_up` and `containment_mark_missing`; widen
  `containment_stfront_still_up` to the active/activating/reloading/deactivating set; "one pull after"
  measured by `status.generated_at`.
- **S3:** the order for reopening the front door in §4.3, and the step in Interface 3.
- **S4:** `"restart"` only for `required_units`; document the owner's hand-close via `gs-stop-front`.
- **S5:** (a) at the 24-h limit, no `gs-stop` for `stfront`; (b) one rule for the chat unit in all
  three places (contract §2.3, §1.3, steward ST-R6). The royal chat's preference: **discover the active
  `llm-chat@*` everywhere**, as W1.1 already does.
- **S6:** state the exact read predicate (`0640`, `st_nlink == 1`, owner/group) and the writer's
  `fchmod` + `fstat` check.
- **S7:** the W-C2/W-C9 checks the review lists.
- **Notes N1–N10:** fold in what's text (N1, N2, N4, N5, N7, N8). N9 (golden `state.json` examples)
  is wanted with v1.0. N3 and W1.1's unknown-key gap go into the next watcher increment. N6 and N10:
  record them as accepted.

Then the build-chat flow: fresh `claude-goldfish` on the diff until a clean LGTM, commit, return with the
hashes. Then the steward confirms the fit and the owner freezes v1.0.

## 2026-12-30: W1.1 merged into `main`

The royal inspection passed (hashes at the reviewed commit `60c0207` match your hand-off; only
`HANDOFF.md` and `ANSWERS.md` changed after it; 37 tests pass; the B1 and B2 fixes re-checked against
real `sshd -T` output and the bad inputs). **Owner:** hash check passed, merge go. The royal chat merged
your branch into `main` (`a08257c`), which also brought SPEC v0.9 and contract v0.8 as drafts.

- **Deploy to AMDServer** waits for the owner's separate go and a Titan window at a quiet time; the
  royal chat runs `w1_build.sh` then. Nothing for you to do for it.
- **Contract v0.8 / SPEC v0.9:** the royal chat runs the security review next and writes the result
  here. Don't change either file until then.
- Merge `main` into your branch to pick this up.

## 2026-12-30: royal review of W1 (`1c48fae`): Not ready, two small blockers

Report: `docs/audits/watcher_w1_code_review_claude.md` (on `main`). The royal chat confirmed both
blockers on aiserver. The design is sound and the lockout risk is low; `AllowUsers` lines add up.

**Make W1.1** under the build-chat flow (`AGENTS.md`): fix these, loop with a fresh `claude-goldfish`
(brief applies `docs/reviewers/security-architect.md`; `--agent` doesn't load) until a clean LGTM, then return with the commit, hashes, test result and
reports.
- **B1:** `sshd -T` prints CamelCase keywords on OpenSSH 10.6p1. Lowercase the keyword column before
  grepping, match the gsmon line whole (`grep -qx`), and add a test that parses captured `sshd -T`
  output. Two negative checks currently pass without testing anything.
- **B2:** `spm-postgres` parsing: wrap it all, return the failed triple on any error, accept only
  ASCII `^[0-9]{1,10}\Z` up to 4294967295 (system units too), cap the child's stdout at 4096 bytes,
  and add the tests (`²`, 5000 digits, 400 digits, oversized output).
- **S1–S6 and the notes:** fold them all in: isolate each collector; anchor the kernel error
  patterns (spoofable through process names today); logrotate as a size-only net; rollback with
  `.absent` markers and an `ERR` trap until the dead-man is armed; `cancel` runs `check` first,
  10-minute dead-man; service limits (not `PrivateNetwork`, not `ProtectHome=yes`); absolute paths;
  the `check` gaps in N2; the test gaps.
- Your uncommitted W1 edits: fold them into W1.1.

## 2026-12-30: steward's contract review: contract v0.8 needed before the freeze

The steward chat reviewed `CONTRACT_state_file.md` v0.7 (hash verified): **fits with changes**,
8 mismatches. Read it with
`git show steward_spec_and_handoff:docs/audits/contract_state_file_0.7_review_steward.md`.
Summary (the review has the detail and the requested text):
- **M1 (blocking):** remove `spm-postgres` from `unit_actions` (owner decision: Postgres stays manual);
  `stfront` only ever `restart` in `unit_actions` (closing is `front_door == "close"` alone).
- **M2 (blocking):** `chmod 0640` on `state.json` before the atomic rename (umask gives `0644`, which
  the steward rejects, failing closed for good).
- **M3 (blocking):** the steward's `/var/lib/gs-front/closed` mark and `stfront` drop-in: add
  `front_closed` to interface 2, don't ask to restart `stfront` while it's closed, and clear the mark
  in interface 3 (4.3).
- **M4 (blocking):** no bare `dnf needs-restarting`: on Fedora 45 it refreshes repositories over the
  network (a false host-level trigger), `-r` does nothing on dnf5, and `-s` misses hand-written stack
  units. Use the steward's offline method (SPEC v0.9 ST-R10).
- **M5–M8 (should fix):** exact `gs-update` exit codes; open `/run/gs-update.lock` in place and
  `chmod 0600` before `flock -n`; cite E8 rev 0.13, state the 24-hour stop-at-limit, add alerts for a
  silent steward (no `last-run.json` for over 8 days while clear; `stfront` still up one pull after
  `close`); the post-install refresh shouldn't chain under `set -e` or hold the lock, interface 3
  clears a stale `/run/gs-update.running`, and `source_status_at` is the status snapshot time.

**Ask:** make contract **v0.8** answering M1–M8 (and any matching SPEC changes), commit, record the new
SHA-256, and stop. The royal chat runs Claude's review of the changes; the steward chat confirms the
fit; then the owner freezes v1.0. Keep this separate from W1, which is under review now at `1c48fae`.

**Also:** your worktree has uncommitted edits to three W1 files (`W1_NOTES.md`, `tests/test_w1.py`,
`w1/50-gs-caps.conf`). The review covers the committed `1c48fae` only. Don't commit W1 changes until
the review comes back; fold them into the fixes then, so the review and the hashes stay in step.

## 2026-12-30: owner's go to BUILD W1 (code and scripts on your branch only)

**Scope:** W1 as SPEC.md v0.8 section 4 (W-R4 to W-R7) and section 7 define it: the status writer
(`gsmon-status.service`/`.timer`), `gsmon-dump`, `20-gsmon.conf`, the root-owned
`/etc/ssh/authorized_keys/gsmon` (installed **empty**: the key comes at W2), the journald caps and any
`gs-*` logrotate drop-in. **No AMDServer changes.** The royal chat deploys after review and the
owner's separate deploy go.

**Deliver on `watcher_spec_and_contract` (or a new `watcher_w1` branch), under `nobility/watcher/`:**
1. The code: `gsmon-status` and `gsmon-dump`, Python 3 stdlib only (AMDServer installs nothing new
   for W1; check the version it has with the royal chat if unsure), plus the unit files and config
   drop-ins.
2. `w1_build.sh` with `apply`, `check` and `rollback`, written like `amdserver/e8/h1/h1_build.sh`:
   - **sshd safety:** `sshd -t` before any reload; a 5-minute `systemd-run --on-active=5m` rollback
     timer armed before the reload and cancelled only after `check` passes; `check` must show that
     `amdserveradmin` is still allowed (`sshd -T -C user=amdserveradmin,addr=<aiserver>` reports it
     allowed) **and** `gsmon` is allowed only from aiserver's address. The royal chat also proves a
     fresh Titan login before cancelling.
   - **AllowUsers:** state in the script's header how the new global `AllowUsers gsmon@<aiserver>`
     combines with the existing `AllowUsers amdserveradmin` (they must add up, not replace), and make
     `check` prove it with `sshd -T`.
   - aiserver's address comes from a variable or argument, never hard-coded; no IPs in git.
   - `rollback` restores every file it replaced from a copy `apply` saved, and removes what it added.
3. Offline tests (pytest, run with `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python`;
   worktrees have no `.venv`): the status schema (W-R5: strict keys, 16384-byte cap, enums);
   `gsmon-dump` (only `status` and `detail <category>`; any other `SSH_ORIGINAL_COMMAND` gives zero
   bytes and non-zero exit; argv ignored; `O_NOFOLLOW`, `S_ISREG`; the 16385-byte read); the
   `spm-postgres` query's 3-second timeout and fallback; the `nft` canonical rendering and retry;
   kernel error counts filtered to `_TRANSPORT=kernel`. Use fake inputs: never real chats, logs or
   journal text.
4. A short `nobility/watcher/W1_NOTES.md`: what `apply` changes, file by file, with owner and mode;
   the checks; the rollback; what discovery to record in SPEC section 9 after deploy.

**Then:** commit, write in your hand-off the SHA-256 of every file to be installed and of
`w1_build.sh`, and stop. The royal chat runs Claude's security review (D6) on the code. The owner
checks the hashes against the reviewer's own output, then gives the deploy go.

**Rules, unchanged:** never `ssh amdserver` or anything under `~/.ssh/cm/`; never `.env` or secrets;
`jj commit <explicit paths>`; no push (the owner pushes).

## 2026-12-30

**Gate 1, owner's hash check: passed.** The Claude round 6 LGTM was on commit `39d0818`. The royal chat
compared it with the branch tip `5328d95`: the only changes are the `cells/` to `nobility/` paths
(`/var/lib/gs-cells/` correctly unchanged; the changelog keeps the old names as history). The owner then
ran `sha256sum` independently, and both matched:

```
59741060b4b16165dbb873a4139271f9de43c62aeceba4063218602191fc089f  nobility/watcher/SPEC.md (v0.8)
91247ae0ac3ff330fa5d5ea9a34f62747a14f3795d203ea370bd377d8b221d51  nobility/CONTRACT_state_file.md (v0.7)
```

Any further change to either file needs a new review and a new hash check.

**SPEC section 8, open item 2 (Gatehouse drop bucket):** `gh-home` and `gh-front` count in
`drop_service` (the W-R13 default; they are services); `gh-watcher` counts in `drop_other`, as the spec
says. Applies at WG, after G1.

**Gate 2, contract freeze:** the steward chat reviews `CONTRACT_state_file.md` v0.7 next; then the owner
freezes it as v1.0. W1–W3 and W5 don't wait for it.
