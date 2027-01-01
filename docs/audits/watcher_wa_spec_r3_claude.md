# WA spec review, round 3 (`nobility/watcher/SPEC.md` v0.15)

## Verdict: Changes requested

There is one blocking finding, fixable with a short spec edit. B1, B2, B4 and B5 are resolved. B3's design is right, but its `retention_cut` acceptance rule contradicts the 90-day purge.

## Blocking finding

### R3-B1. Valid `retention_cut` records will raise false `wa_chain_tampered` alerts once purging starts

**Where:** `SPEC.md:951-958`, with `:938-943`, `:997-998` and `:1102`.

**Weakness:** aiserver accepts a cut only if the boundary record is "already in aiserver's verified copy". aiserver also purges that copy at 90 days. This fails in three ways:

1. **Re-walk:** Tampering is checked "during aiserver's detail chain re-walk" (`:997-998`, `:1102`).
   - Each `retention_cut` stays in the chain for about 90 days, but the record a `purge_90d` cut points to is gone almost immediately.
   - An `anonymize_30d` cut loses its boundary record about 60 days after it was written.
   - Every later re-walk therefore fails condition 1 on a genuine cut.
2. **Purge order:** If aiserver's daily purge runs before it receives AMDServer's cut, the boundary record is already gone. The cut fails even on first receipt.
3. **aiserver's own purge isn't excused:** Only a verified AMDServer `purge_90d` cut makes a record "legitimately absent" (`:957-958`). The spec never says aiserver's own ledger cuts count, so its own purge can look like a gap.

**Security impact:** The main tamper alarm would fire routinely from about day 91, and the owner would learn to ignore it. The obvious quick fix, skipping the check when the boundary record is missing, reopens the forged-cut hole from Round 2 B3.

**Fix (about one paragraph):**
- Evaluate each AMDServer cut **once, on first receipt**. Save the result in `checkpoints.json`, keyed by the cut's own `(seq, record_hash)`. Re-walks use the saved result.
- Before aiserver purges a record, save its `(seq, record_hash, ts)` in `checkpoints.json`. Keep these entries until AMDServer's matching cut has been evaluated. They hold no raw address.
- Let conditions 1–3 be met from the retained copy **or** those saved entries. A boundary found in neither is still `wa_chain_tampered`.
- Treat records as legitimately absent if they are covered by aiserver's own ledger purge **or** a verified AMDServer `purge_90d` cut. Start the re-walk from the ledger's last purged hash.
- Add to `W-C16`: a genuine 30-day and 90-day cycle raises **no** alert, with either host purging first and on a re-walk the next day.

**Cost:** A few lines of stdlib code and one more fixture. There is no extra work for the owner.

## Round 2 fixes

| Item | Status | Evidence |
|---|---|---|
| **B1** retention in WA.1 | **Resolved** | `:933-934`, `:1128`. WA.3 adds only the `country.jsonl` purge (`:1130`) |
| **B2** `pii` envelope | **Resolved** | `:897-909`. Once the nonce is gone, the 256-candidate attack on the hash fails |
| **B3** checkpoints | **Partly resolved** | Full links, a single chain-writing host and the forged-cut tests are in (`:911-915`, `:938-943`, `:1102`). See R3-B1 |
| **B4** `wa-tail` | **Resolved** | `:275-279`, `:844-848`, `:910-919`. W-R11 is unchanged (`:525`) |
| **B5** re-HMAC | **Resolved** | `:886-892`, and it matches `gatehouse/CONTRACT.md:43,46` |
| **NB1** notice content | **Resolved** | `:1004-1011` |
| **NB2** journal addresses | **Resolved** | `:1011-1013` |
| **NB3** zero-session count-only | **Resolved** | `:826-831`, `:991-994` |
| **NB4** country dependency | **Resolved** | `:892-895`, `:1130` |
| **NB5** silence check | **Resolved** | `:920-925` |
| **NB6** `access` in W-R5 | **Resolved** for `access` | `:252-256`. The old "Contract §4.2" citation is still wrong at `:194` and `:241`; that section is "Change-window hold" (`CONTRACT_state_file.md:529`) |
| **NB7** SSH burst in WA.1 | **Resolved** | `:986-987`, `:1128` |
| **NB8** wording gaps | **Resolved** | `:867-873`, `:905` |

## Non-blocking observations

Observations 1–4 are worth adding in the same edit.

1. **Nothing checks `pii_commit`.** aiserver verifies `record_hash`, but the spec never tells it to recompute `pii_commit`. A changed `source_ip` on an unpulled record would pass, despite `W-C16`'s "one byte" claim. Check it on receipt and on re-walks while `pii` is present. Also flag `pii: null` with a non-null commit on a record under 30 days old.
2. **`access` has no end to its optional period.** If a bug drops the field after rollout, the spec doesn't say whether `wa_logger_silent` fires. Once aiserver has seen `access`, treat its absence as `seq` not advancing.
3. **A failed retention job is silent.** Add a fixed-word alert, such as `wa_retention_stale`, for when either host still holds `pii` past about 32 days. aiserver can judge AMDServer by its missing `anonymize_30d` cuts.
4. **Two AMDServer jobs may append to one chain.** The regular writer and the daily retention job need a shared lock, or two records could take the same `seq`. The lock should also cover the file rewrite that strips `pii`.
5. **"30 days" is really up to about 31.** A daily job that strips records aged over 30 days runs up to a day late. Change the notice to "about 30 days", or state the daily-run delay.
6. **Flooding can outrun the pull.** At 1,000 lines per 15 minutes, a sustained rate above about 1.1 records per second builds a backlog, and WA detail has no disk cap. `wa_detail_stalled` would show it. Before internet exposure, add several `wa-tail` calls per run within a time budget, a disk cap and aggregation of repeated refusals.
7. **Many-address attacks miss the burst alert.** `wa_refused_burst` counts per `source_hash`. Add a total-refusals threshold before internet exposure.
8. **AMDServer root can still recover old addresses.** With the monthly key, 256 guesses against `source_hash` reveal an IPv4 address until that key is destroyed. This is acceptable, but list it under the threat-model limits.
9. **`wa-tail` edge cases:** Say what happens with a line over 4,096 bytes. Also say that a hung `wa-tail` must not delay or fail the `status` pull or the `state.json` write.
10. **Small text fixes:**
    - The changelog still says detail arrives "via W4 pull" (`:1207`).
    - The record format omits the `retention_cut` fields.
    - `retained_head_hash` actually holds the hash of the last *pruned* record.
    - `W-C16` covers all three slices, so mark which parts must pass at WA.1.

## Already good enough

- The separation between the agent-safe numbers and the owner-only detail.
- The envelope construction, including the nonce and canonical JSON.
- The `wa-detail` directory ownership and the digits-only `wa-tail` argument.
- The head-hash match, the silence and stall alerts, and the plain statement that the chain detects tampering but doesn't prevent it.
- Offline country lookup on aiserver, with no lookups from AMDServer.

## Verification basis

- **Read in full:** the charter, the Round 2 report and the three `SPEC.md` ranges in the brief.
- **Also read for cross-references:** `SPEC.md:120-333`, `:512-529` and `:1156-1215`, plus search results from `SPEC.md`, `gatehouse/CONTRACT.md`, `gatehouse/SPEC.md` and `CONTRACT_state_file.md`.
- **By reasoning only:** R3-B1 comes from tracing the written rules through days 30, 90 and 120. This is a spec review, so I ran no code or tests.
- **Not checked:** the OWASP, NIST and CIS mappings, and DB-IP's licence and size.
- **Charter reading I skipped:** `README.md`, `AGENTS.md`, `docs/plans/` and the Playbook, because the brief set a narrower file list.
- **Not accessed:** `logs/`, `qa-logs/`, `.env`, credentials or SillyTavern data. I changed no files.
