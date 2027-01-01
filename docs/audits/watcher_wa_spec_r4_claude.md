# WA spec review, round 4 (`nobility/watcher/SPEC.md` v0.15)

## Verdict: LGTM with minor notes

There are no blocking findings. R3-B1 is resolved, and so are NB1–NB10. The notes below are wording-level edits. I recommend making 1–4 before WA.1 code is written and 5 before WA.3.

## Blocking findings

None.

## Round 3 fixes

| Item | Status | Evidence |
|---|---|---|
| **R3-B1** one-time evaluation, saved by `(seq, record_hash)` | **Resolved** | `:971-974` |
| **R3-B1** pre-purge anchors and re-walk start | **Resolved** | `:967-970` |
| **R3-B1** conditions 1–3 accept retained copy or anchors | **Resolved** | `:975-980` |
| **R3-B1** legitimate absence under either host's purge | **Resolved** | `:981-983` |
| **R3-B1** genuine-cycle test, either host first, next-day re-walk | **Resolved** | `:1134` |
| **NB1** `pii_commit` checks, premature `pii: null` | **Resolved** | `:917-919`, `:1025-1027`, `:1134` |
| **NB2** missing `access` after it has been seen | **Resolved** | `:254-255`, `:932-933` |
| **NB3** `wa_retention_stale` | **Resolved** | `:1032-1034`, `:1134` |
| **NB4** shared `flock` | **Resolved** | `:950-953` |
| **NB5** "about 30 days" notice | **Resolved** | `:1039-1040` |
| **NB6** drain, disk cap, refusal aggregation | **Resolved as requirements** | `:926-928`; see note 5 |
| **NB7** total-refusals threshold | **Resolved as a requirement** | `:1014-1015`; see note 5 |
| **NB8** live-key `/24` caveat | **Resolved** | `:940-942` |
| **NB9** overlong line, isolated `wa-tail` | **Resolved** | `:279-283`, `:1134` |
| **NB10** text fixes | **Resolved** | `:972`, `:1005-1006`, `:1134`, `:1238` |

**R3-B1 trace:**
- **AMDServer purges first:** aiserver still holds the boundary record, so the cut verifies and its result is saved.
- **aiserver purges first:** the saved anchor satisfies conditions 1–3.
- **Next-day re-walk:** it starts from the last purged hash and reuses the saved result, so it raises no alert.
- **Forged early cut:** it still fails on the boundary record's age.

## Non-blocking observations

1. **Zero clock tolerance on cuts (`:978-980`).**
   - With 15-minute heartbeats, a boundary record may be only seconds past 30 or 90 days when it is cut. If aiserver's clock is slightly behind and the pull follows at once, a genuine cut fails, and that result is saved.
   - **Fix:** have AMDServer wait an extra hour before cutting, or allow about 10 minutes of tolerance on aiserver.
2. **Two cut rules are unstated (`:967-974`).**
   - Only an **accepted** `purge_90d` cut should release anchors. "Evaluated" could be read to include rejected ones.
   - AMDServer should write no cut when nothing new was pruned, such as after a day it was switched off. A repeated cut could point to an anchor that has already been released and raise a false `wa_chain_tampered`.
3. **Stripping `pii` can race with `wa-tail` (`:950-953`).**
   - `gsmon` cannot open the `root:root 0600` lock, so the lock does not protect readers. An in-place rewrite could give `wa-tail` a torn line and cause a false alert.
   - **Fix:** require a temp file, `fsync` and atomic rename, keeping `root:gsmon 0640`.
4. **"`seq` rewind" needs a definition (`:921`).**
   - `wa-tail` runs after `status`, so `delivered_through_seq` can normally be ahead of the published `access.chain.seq`.
   - **Fix:** define a rewind as the published `seq` falling below the **previously published** `seq`.
5. **The WA.3 flood controls are missing from the WA.3 row and its checks (`:1162`, `:1134`).**
   - Multi-batch draining, the disk cap, refusal aggregation and the total-refusals threshold appear only in `W-R20`. A builder working from §7 could miss them before internet exposure.
   - **Fix:** add them to the WA.3 row and add a flood test to `W-C16`.
6. **A failed 90-day purge on AMDServer is silent (`:1032-1034`).**
   - `wa_retention_stale` covers only `pii`. If `purge_90d` cuts stop, old records and the HMAC key could remain, and aiserver's anchors would keep growing.
   - **Fix:** also raise the alert when records older than about 92 days have no `purge_90d` cut.
7. **Retired HMAC keys may be kept longer than needed (`:986-992`).**
   - Chain verification does not use the key. Destroying it about 31 days after its month ends would shrink the brute-force window in `:940-942`.
   - The cost is that the owner could no longer test a known address against older hashes. This is optional and the owner's choice.
8. **Small text fixes:**
   - Add `wa_retention_stale` to the WA.1 row (`:1160`).
   - Make `source_hash` nullable for `heartbeat` and `retention_cut` records (`:999`).
   - Name the alert aiserver raises on an overlong `wa-tail` line (`:279-280`).
   - In `W-C16`, say "`/24` preimage recovery **from `pii_commit`**", because the live-key route remains (`:1134`).
   - The "Contract §4.2" citation that Round 3 called wrong is still at `:241`.

## Already good enough

- The separation between agent-safe numbers and owner-only detail.
- The `pii` envelope, which keeps hashes checkable after addresses are removed.
- A single chain writer, with aiserver judging age by its own clock.
- The plain statement that the chain detects tampering but does not prevent it.

## Verification basis

- **Read:** the charter, the Round 3 report and all the `SPEC.md` ranges in the brief.
- **Also read, beyond the listed ranges:** `SPEC.md:800-909` and `:1161-1199`, for the `W-R20` opening, the envelope definition and the WA.2/WA.3 rows. I also searched `SPEC.md` for old and renamed terms.
- **By reasoning only:** the R3-B1 trace and notes 1–4. This is a spec review, so I ran no code or tests.
- **Not checked:** the OWASP, NIST and CIS mappings, DB-IP's licence and size, the cited Gatehouse and contract files, and the charter's wider reading list. I relied on Round 3 for the "Contract §4.2" error.
- **Not accessed:** `logs/`, `qa-logs/`, `.env`, credentials or SillyTavern data. I changed no files, so this report exists only in this reply.
