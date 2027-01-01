# WA spec review, round 2 (`SPEC.md` v0.15)

## Verdict: Changes requested

The two-tier design, the hash chain and the `[PASS]` count are sound. There are five blocking findings, all fixable in spec text. B2 and B3 share one fix.

## Blocking findings

### B1. Raw addresses are collected from WA.1, but nothing deletes them until WA.3
- **Where:** `SPEC.md:1086` starts the detail log in WA.1. `SPEC.md:1087` publishes the tester notice in WA.2. Anonymization and purge arrive only in WA.3 (`SPEC.md:1088`), which waits on W6 and F5.
- **Failure:** If WA.3 lands more than 30 days after WA.1, both boxes hold raw `source_ip` past the limit. The notice (`SPEC.md:967-971`) is then false for any tester who joins after WA.2. Retired HMAC keys also pile up, because their destruction depends on the purge.
- **Fix:** Move both retention cuts, the checkpoints and key destruction into WA.1. At minimum, make them a hard gate before record 1 turns 30 days old and before any tester joins. WA.3 adds only the `country.jsonl` purge.
- **Cost:** None for the owner; this only reorders the build.

### B2. An anonymized IPv4 address can be recovered from the hash chain
- **Where:** `record_hash` is an unkeyed SHA-256 over the whole record, including `source_ip` (`SPEC.md:880`). After day 30 the record keeps its `/24` prefix and `source_hash` (`SPEC.md:913-915`).
- **Attack:** Someone who obtains the day 31–90 file knows every hashed field except the last octet, unless client-sent fields were stripped. They try 256 values until the SHA-256 matches, with no HMAC key needed. Dropping `record_hash` doesn't help, because it survives in the next record's `prev_hash` and in the `country.jsonl` key (`SPEC.md:868-869`).
- **Fix:** Keep raw values out of the hashed bytes:
  - The chained record always holds `source_prefix`, `source_hash` and `pii_commit = SHA256(nonce || canonical_json(pii))`.
  - `pii` (`source_ip` and any client-sent fields) and a random 32-byte per-record `nonce` sit beside the record, outside `record_hash`.
  - The 30-day cut deletes `pii` and `nonce`, and changes nothing in the chained record.
- **Cost:** A few more lines of stdlib code.

### B3. The checkpoint rule weakens tamper detection and trusts the wrong box
- **Anonymized records are barely checked.** Records at or below the cut are verified only for `seq` order and count (`SPEC.md:923-925`). Someone can change the outcome, account or time of any day 31–90 record without an alert.
- **A forged cut can excuse a deletion.** Nothing requires aiserver to check that a `retention_cut` is legitimate. Root on AMDServer can append a `purge_90d` cut covering recent or unpulled records, and the gap becomes "legitimately absent" (`SPEC.md:925-927`).
- **There may be two writers on one chain.** The job runs on both hosts (`SPEC.md:906-909`), and every cut is "chained into the live log" (`SPEC.md:918-921`). If aiserver appends its own cut, its `seq` collides with AMDServer's next record and raises a false `wa_chain_tampered`.
- **Fix:**
  - With B2's fix, anonymization no longer breaks any hash, so verify full links for all retained records.
  - Only AMDServer appends `retention_cut`. aiserver records its own cuts in its ledger only.
  - aiserver cuts by its own clock and its own verified copy. It accepts an AMDServer cut only if the boundary record is already verified, its `record_hash` equals `retained_head_hash`, and it is at least 30 or 90 days old. Otherwise it raises `wa_chain_tampered`.
  - Add a forged early cut and an edited day 31–90 record to W-C16.

### B4. The off-box pull conflicts with existing rules and can fail silently
- **It is forbidden today.** W-R11 says `detail <category>` "MUST NEVER be pulled by the 15-minute job" (`SPEC.md:515`). W-R6's exact allowlist has no `detail wa <after_seq>` form (`SPEC.md:256-272`). W-R20 and WA.1 require both.
- **The directory is unusable.** `root:gs-watch 0700` (`SPEC.md:834`) gives the `gs-watch` account no access. W-R3 also puts `gs-watch` state under `data/` (`SPEC.md:135-137`).
- **The ledger has no writer.** At `root:gs-watch 0640` (`SPEC.md:921`), `gs-watch` can't write it. The spec doesn't say who does, or where the seal key lives.
- **A backlog never alerts.** Root can block the detail pull while `status.json` keeps advancing. That looks like a permanent backlog (`SPEC.md:888-891`), so neither `wa_logger_silent` nor `pull_missed` fires, and the unpulled records can be rewritten freely. An ordinary bug would look the same.
- **Fix:**
  - Add a separate `wa-tail <after_seq>` command to W-R6, with a digits-only argument and line, byte and time caps, modelled on `gh-tail`. Leave W-R11 unchanged.
  - Store the copy in `/var/lib/gs-watch/data/wa-detail/` (`gs-watch:gs-watch 0700`).
  - Name the ledger's writer and the seal key's owner, or drop the seal.
  - Add `ALERT: wa_detail_stalled` for when the published head is ahead and the delivered `seq` has not advanced for two pulls, or the oldest backlog exceeds 60 minutes.
  - When the delivered `seq` reaches a published head, require its hash to equal that `head_sha256`.

### B5. The notice's "monthly-rotating keyed hash" is false for Gatehouse users
- **Where:** WA uses Gatehouse's hash "unchanged" (`SPEC.md:872-873`). Gatehouse's source key is "made once, at installation" and never rotates (`gatehouse/CONTRACT.md:46`). Testers arrive through Gatehouse, so this is the hash that applies to them.
- **Fix:** Before writing the detail record, apply HMAC again with WA's monthly key, and store only that result. Use Gatehouse's stable value only in memory for new-device checks. Gatehouse's own log keeps its stable hash, so limit the notice wording to match. Also correct the name: the Gatehouse field is `source`, not `source_hash` (`gatehouse/CONTRACT.md:43`).

## Non-blocking observations

1. **Notice completeness:** It omits `user_hash`, session open and close events, and model-request events (`SPEC.md:942-947`). Also say that `user_hash` is keyed. An unkeyed hash of a small user list is easily reversed.
2. **Other copies of addresses:** `sshd` addresses also stay in AMDServer's journal, which has a size cap but no age limit here (`SPEC.md:276-277`). Limit the 30-day promise to WA records, or add an age limit.
3. **Zero-session false alarms:** In WA.1 only SSH/logind sessions count (`SPEC.md:816-819`), so ordinary household chat looks like activity with no session. Keep it count-only until Gatehouse sessions exist.
4. **Country alerts for testers:** Gatehouse supplies no raw address, so `wa_new_country` can't cover web sign-ins until the Gatehouse chat decides. List that as a WA.3 dependency.
5. **Silence check:** Base it on `seq` not advancing by aiserver's clock. A future-dated `last_record_at` currently suppresses the alert.
6. **Schema rollout:** Contract §4.2 is actually "Change-window hold" (`CONTRACT_state_file.md:529`), so the citation is wrong, as it already was at `SPEC.md:194` and `:241`. W-R5 also needs `access` added. During rollout the validator must accept it present or absent, because a schema refusal closes the front door (`SPEC.md:292-296`).
7. **Burst alert timing:** SSH refusals exist in WA.1, but `wa_refused_burst` waits for WA.2. It could ship in WA.1 for SSH.
8. **Small wording gaps:** Specify `ensure_ascii` for canonical JSON, list the allowed client-sent fields or remove them, and note DB-IP's attribution requirement.

## Round 1 findings

| Item | Status |
|---|---|
| B1: retention host and re-walk | **Partly resolved.** Both hosts are named, but see B1–B3 above |
| B2: country sidecar | **Resolved.** Pulled records are never changed, and `by_country` has a pre-WA.3 rule |
| N1: backlog vs gap | **Partly resolved.** The definition is right but has no time limit (B4) |
| N2: forged new records | Resolved (`SPEC.md:899-904`) |
| N3: key erasure wording | Resolved (`SPEC.md:931-935`) |
| N4: two evaluations | Resolved as asked; see observation 5 |
| WA.1 pull deliverable | Added (`SPEC.md:1086`), but conflicts with W-R11 (B4) |

## Already good enough

- **Tier separation:** The numbers tier holds only counts, fixed words, bounded keyed hashes and the chain head. The E-D4 reading rule is clear.
- **16 KB headroom:** I estimate `access` adds about 1.5 KB at most to today's 2,746 bytes.
- **Threat-model limits:** The spec says plainly that the chain detects tampering and doesn't prevent it.
- **Record format:** It covers when, where, who, what and outcome, and excludes secrets and chat content.
- **`GH-R21` and country lookup:** Keeping raw addresses out of Gatehouse logs is the right call, and AMDServer makes no network lookups.
- **`[PASS]` count:** **32 is correct** (12 + 5 + 8 + 3 + 4). It is 31 if either conditional line is absent, and 30 if both are.

## Verification basis

- **Read:** every file and range in the brief. To check cross-references, I also read or searched other parts of `SPEC.md` (W-R3, W-R5, W-R6, W-R8, W-R11), `CONTRACT_state_file.md`, `w1_build.sh:116-167`, and the `gatehouse/` and `castle/` docs and source.
- **Counted by hand:** the `[PASS]` calls. I did not run `w1_build.sh`.
- **From experience, not checked:** OWASP, NIST AU-3 and CIS alignment, and DB-IP's licence and size. The `access` size is my estimate.
- **Not accessed:** `logs/`, `qa-logs/`, `.env`, credentials or SillyTavern data. I changed no files.
