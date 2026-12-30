# D6 review, round 3: Watcher `SPEC.md` v0.5 and `CONTRACT_state_file.md` v0.4

**[V]** means verified in repo files. **[E]** means experience, not tested here. I had no shell, so I ran no live checks and computed no file hashes. This can't serve as the hash check that `cells/README.md` asks for.

## 1. Verdict: **Not ready**

There is one blocking finding and five should-fix findings. All are text changes, and the architecture holds. Don't freeze the contract until R3-B1, R3-S1, R3-S2 and R3-S5 are in it. After that, a check of the diff is enough; a full fourth round isn't needed.

## 2. Round 2 disposition

| Item | Status | Where, and what remains |
|---|---|---|
| R2-B1 | **Partly resolved** | Contract §2.1–2.2; W-R5, W-R8, W-R10. Runs are now visible and `ld.so.conf.d` is split correctly, but a leftover mark mutes triggers indefinitely (R3-S1) |
| R2-B2 | **Partly resolved** | Contract §3.2–3.3. The fresh hash run fixes stale digests, but some categories can still never be refreshed (R3-B1) |
| R2-B3 | Resolved | Contract §4.3, W-R15, W-C2. See notes 1 and 2 |
| R2-B4 | Resolved | W-R9, W-C8 |
| R2-B5 | Resolved | W-R10, W-R13, W-R14, W-C2. See notes 3 and 4 |
| R2-S1 | **Partly resolved** | Contract §1.3, §4.2. The scope and `issued_at` rules are right, but the release condition is ambiguous (R3-S5) |
| R2-S2 | Resolved | W-R9, W-C8 |
| R2-S3 | **Partly resolved** | W-R4, W-R8. The SPEC is right, but the contract still requires a latch (R3-S2) |
| R2-S4 | Resolved | W-R10, contract §3.2 steps 1–3, W-C11 |
| R2-S5 | **Partly resolved** | W-R18. Overflow counts and save-before-return are in, but they bring new problems (R3-S3, R3-S4) |
| R2-S6 | **Partly resolved** | W-R10 `s_st_perms`. The digest is well defined, but the new-user steps don't recheck it (R3-S5) |
| R2-S7 | Resolved | W-R10 `p_gstories`, `p_perms` |
| Note 1 | Resolved | W-R18, W-C13 |
| Note 2 | Resolved | W-R10, W-R16 |
| Note 3 | Resolved | W-C2, W-R4, W-R5 (`egress_last_bad_at`) |
| Note 4 | Resolved | W-R8 |
| Note 5 | Resolved | Contract §1.3 |
| Note 6 | Resolved | Contract §4.3 |
| Note 7 | Resolved | W-R10 `u_accounts_sudo` |
| Note 8 | Resolved | W-R10 `s_spm` |
| Note 9 | Resolved | SPEC §1, §9 (a discovery task, as asked) |

## 3. New findings

### Blocking

**R3-B1. The baseline refresh can't accept live egress rules, or finish after an interrupted install**
- **Weakness [V]:**
  - **Live rules.** Contract §3.2 step 1 requires `sha256(detail)` to equal the digest, and every line to match `<64-hex>  /<path>`.
    - W-R4 computes `p_egress_live` directly from canonical JSON. That JSON can never match the line format, and no component is assigned to write its `detail` file.
    - `u_firewall` (live `firewall-cmd` output) and `s_st_perms` (rule results) have no line format either.
  - **Interrupted install.** When only `installing` exists, `update.unreviewed` is still true (W-R5), so the refresh pulls `detail update_packages`. That file is copied from `/var/lib/gs-update/unreviewed` (§2.4), which doesn't exist in this case.
- **Failure:**
  - W6 changes the egress rules, and the owner can't save the new `p_egress_live` baseline. When the hold ends, the front door closes, and it closes again after every unlatch. The first W4 baseline hits the same wall.
  - After a power cut mid-install, a strict refresh tool stops at the missing list and updates stay paused.
- **Fix:**
  - **W-R4, W-R10:** every category digest is the SHA-256 of its `detail` file, in the one line format. Use fixed pseudo-paths for items that aren't files: `/live/nft/<chain>/<n>`, `/live/firewalld/<zone>`, `/check/st_perms/<rule>`. `gsmon-status` writes `p_egress_live.txt` before `status.json`.
  - **Contract §3.2:**
    - Never accept `SHA256("NFT_CHECK_FAILED")` or a failed `s_st_perms` rule as a baseline.
    - If `unreviewed` is absent and `installing` is present, show "no package list" and continue.
  - **W-C11:** add a refresh after an egress rule change, and one after an interrupted install.
- **Owner cost:** none.

### Should fix

**R3-S1. A leftover update mark turns off triggers with no time limit**
- **Weakness [V]:**
  - W-R8 treats any non-null `installing_since` or `active_run_started_at` as an active update.
  - `installing` survives a crash until the owner's refresh. `/run/gs-update.running` survives a `SIGKILL` until the next reboot.
  - A leftover `running` mark also defeats the interrupted-install check, which needs `active_run_started_at` to be null.
  - Nothing stops a refresh during a real run.
- **Failure:** power fails mid-install while the owner is away. For days, `drop_other` rises and missing egress rules only alert, and the front door stays open.
- **Fix:**
  - **W-R8:** a mark counts only while it is under 3 hours old, measured against `status.generated_at`. After that, raise `update_stuck` and latch as normal.
  - **Contract §3.2:** the refresh takes `/run/gs-update.lock` with `flock -n` and holds it to the end. If the lock is held, refuse. If it is free, any `running` mark is stale, so remove it.
- **Owner cost:** none.

**R3-S2. The contract still requires latches that the SPEC suppresses**
- **Weakness [V]:**
  - W-R8 and W-R10 make `live_rules_mismatch` alert-only during an update. Contract §1.3 has no such exception and says any armed trigger outside a hold MUST latch.
  - W-R8 says `kernel_mcast` never blocks `update_gate`. The contract exempts only `drop_service`.
- **Failure:** code built to the frozen contract closes the front door when an update briefly breaks `nft`, which is R2-S3 again. A service account could also hold back updates with repeated multicast joins.
- **Fix:** in contract §1.3, add "alert-only during `update_active` (W-R8)" to `live_rules_mismatch` and to the latch rule. Add `kernel_mcast` to the `update_gate` exemption.
- **Owner cost:** none.

**R3-S3. The shared alert queue can lose or delay alerts**
- **Weakness:**
  - **Two writers.** The 15-minute pull job (W-R9) and the Gatehouse daemon (W-R18) both write `data/alert_queue.json`, with no lock specified [V].
  - **Uncapped `log_tampered`.** This exemption was my Round 2 recommendation, and it was too broad. Gatehouse's watcher writes one such alert per log per poll while bad lines keep arriving (`watcher.py:539-543`, `695-697`). The poll interval is 2 seconds (`gatehouse-install.sh:166`) [V].
- **Attack path:**
  - Two simultaneous read-then-replace writes drop one alert that the collector already counts as delivered.
  - A taken-over `gh-front` writes one bad line every 2 seconds, causing about 1,800 uncapped messages an hour. ntfy's request limits then hold up everything from `gs-watch`, front-door and heat alerts included [E].
- **Fix:**
  - Give each process its own queue file, and send H2's alerts first.
  - Redefine "exempt": the first of each exempt event in a 5-minute window is always sent at once, and repeats go into the per-event count. Messages carry only the event name, so nothing is lost.
- **Owner cost:** none.

**R3-S4. The Gatehouse collector can stop for good without an alert**
- **Weakness [V]:**
  - The sink now raises if the queue can't be saved, and `_deliver()` passes that on to the daemon (`watcher_collector.py:117`, `144`, `284`).
  - W-R18 has the daemon catch only `TransportError`. After 5 failures in 300 seconds, `StartLimitBurst=5` leaves the unit stopped.
  - No requirement checks that the daemon is running.
- **Failure:** a brief disk or permissions fault ends Gatehouse monitoring, including `watcher_stopped`. The daily heartbeat still says `all_green`.
- **Fix:**
  - The daemon catches sink failures and retries on the next 60-second cycle. Only a damaged mirror ends it.
  - It updates a timestamp file after each cycle. The pull job raises `gh_collector_stale` if that file is over 10 minutes old, and the alert blocks `all_green`. Add this to W-C13.
- **Owner cost:** none.

**R3-S5. The check before releasing a hold can pass on old data**
- **Weakness [V]:**
  - Contract §4.2 asks for a "fresh pull newer than the change". A pull made after the change can still carry a status file up to 15 minutes old (W-R8).
  - `s_st_perms` is recomputed only by `gsmon-hash`, which runs daily. The new-user steps never run it, so the fresh pull doesn't check the new folders.
- **Failure:**
  - The owner releases the hold after W6 on a snapshot from before the change. The next pull sees the counters reset and closes the front door.
  - If the daily hash runs between creating and locking a user, its failed result stays for up to a day and stops SillyTavern after the hold ends.
- **Fix:**
  - **Contract §4.2:** release only when the exported status's own `generated_at` is later than the end of the change and of any refresh.
  - **W-R10 new-user steps:** hold, create, lock, restart `gsmon-hash` then `gsmon-status`, one such pull with `s_st_perms` matching, release.
- **Owner cost:** one more command when adding a user.

### Notes

1. **`unlatch.json` size [V]:** 32 IDs of 96 characters need about 3.2 KB, but the cap is 2,048 bytes. Raise it to 4,096, so a merged request isn't rejected.
2. **`unlatch.json` date [V]:** `issued_at` has no future limit. One future-dated request would block every later one until that date. Apply the hold's `now + 60 s` rule.
3. **Overlapping categories [V]:** `p_perms` and `p_admin_auth` both cover `authorized_keys/{gsmon,gsstew}`, against the "exactly one category" rule. Remove them from `p_perms`, since the file entries already include owner and mode.
4. **User crontabs [E]:** `/var/spool/cron/` is in bucket P. If `cronie` is installed, a service account able to run `crontab` could trigger a bucket-P mismatch. Check for it during discovery, and allow only root in `/etc/cron.allow`.
5. **Service type [E]:** make `gsmon-hash` and `gsmon-status` `Type=oneshot`, and use `restart` for both in the refresh and in `gs-update`. Otherwise `start` can join a status run that began before the hashes finished. The refresh would then refuse safely, but confusingly.
6. **`forward` during updates [V]:** the "Otherwise" in W-R8 can be read as skipping `forward` when `drop_other` also rose. Say that the two are evaluated separately.

## 4. What is already good enough

- **Latch IDs:** the new format passes its own validator, and each reason and category clears separately.
- **ntfy:** the setgid socket folder and tailnet-only listener close both Round 2 problems, and W-C8 tests both.
- **Multicast and `spm` subuid rules:** correctly placed, and exercised in the arming week.
- **Bucket-S handling:** failure markers, partial acceptance and result-only permission digests are sound.
- **Update mark order:** `unreviewed` is written before `installing` is removed, and refused runs leave earlier results alone.
- **Refresh order:** baseline first, marks second, with a fresh hash run every time.
- **Collector transport:** keeping `TransportError` outside `OSError` matches how the collector code behaves.
- **No further work needed:** heat guard, `gsmon` confinement, the two-pull restart rule and the root-owned `control/` folder.
