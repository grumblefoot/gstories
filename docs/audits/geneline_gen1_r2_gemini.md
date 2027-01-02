LGTM with changes

## Round 1 findings (1–12)

1. **Handled.** `ANSWERS.md` carries no go; owner go only in the build chat's conversation (`AGENTS.md`, seed section 3 & 6).
2. **Handled.** Precedence banners added to seed and E8, and rev 0.5 + `nobility/README.md` added to Gen 2's reading list (full fold queued for Gen 2 per owner decision).
3. **Handled.** `~/.ssh/cm/` window exposure, `su` from `osmon`, and `/tmp` staging (copy-to-`/root/run`-first) are stated honestly; `osmon` confirmed not in `input`.
4. **Handled.** [security-architect.md](file:///home/osmon/Desktop/Experiments/gstories/docs/reviewers/security-architect.md) rewritten as read-only (`Read, Grep, Glob`), aligned with Plan D/E/rev 0.5, covering specs, code, and root scripts.
5. **Handled.** `nobility/README.md` aligned on `personal-agent.service`, reviewer routing, and hashing (with Royalty-authored script caveat); Plan D banner added; seed 2f step 1 fixed to `ecdsa-sk`.
6. **Handled (as design draft; see should-fix #1–#2 below before building).** Tightened into [APPOINTMENTS.md](file:///home/osmon/Desktop/Experiments/gstories/royalty/APPOINTMENTS.md) with TSV state table, regex validation, content pinning, `/dev/tty` confirmation, atomic write, and Proving Ground gate.
7. **Handled.** Seed section 3 renamed to checklist with `[rule: …]` tags; review waiver removed; `runs.jsonl` accurately scoped as mix-up check only.
8. **Partly.** Seed bumped to 0.9, `gsstew` added to seed 2d & E8 `AllowUsers`, and status file updated to 15 min — missing: `gsstew` in seed section 4's `authorized_keys` list, E8 Heat guard's leftover "5-minute timer", and E8's unbumped rev/date header (see should-fix #3).
9. **Handled.** [STATE_OF_THE_REALM.md](file:///home/osmon/Desktop/Experiments/gstories/royalty/STATE_OF_THE_REALM.md) now marks recorded gos as history (section 1), lists live interim gaps (section 3), and notes the seed table row needs the owner's go (section 8).
10. **Partly.** Main stale banners refreshed across all files; minor leftovers remain in `nobility/README.md` and seed 2f step 4 (see note #4).
11. **Handled.** Same-UID (`osmon`) workspace separation stated as habit-only in seed section 2c.
12. **Handled.** Checklist phrasing and `jj file show` updated in seed section 3; workspace/handoff/goldfish summary added to `STATE_OF_THE_REALM.md` section 2.

## Findings

### Should-fix

1. **Should-fix — [APPOINTMENTS.md](file:///home/osmon/Desktop/Experiments/gstories/royalty/APPOINTMENTS.md#L21-L23) and [First use](file:///home/osmon/Desktop/Experiments/gstories/royalty/APPOINTMENTS.md#L53-L59): bootstrap contradiction and wrong review report pinned.**
   - **What is wrong:** (a) "First use" step 1 runs `--end-gen 1 --ended <date>` with Gen 1's seed commit and hashes, but `/etc/gstories/appointments` does not yet contain a Gen 1 row, and `--end-gen` (line 42) does not accept `--seed-commit`, `--seed-sha256`, or `--review`. (b) Both example rows (lines 22–23) and First use pin `docs/audits/geneline_gen1_review_gemini.md`, which is Round 1's **"not ready"** report rather than the passing review report. (c) Lines 33–34 define `seed_commit` and `review` as what a generation *inherited at its start*, while First use puts Gen 1's closing seed 0.9 and end-of-Gen-1 review in Gen 1's row.
   - **Fix:** Add an explicit bootstrap step for Gen 1 (either `--add-gen 1` followed by `--end-gen 1`, or allow `--status ended --ended <date>` on `--add-gen` for the historical Gen 1 row), point `review` to the **passing** round-2 review path, and state that Gen 1's row records its closing seed 0.9 (since no whole-geneline review existed on 2026-12-28).

2. **Should-fix — [APPOINTMENTS.md](file:///home/osmon/Desktop/Experiments/gstories/royalty/APPOINTMENTS.md#L27-L51): `gs-appoint` validation and file-handling edge cases missing from design.**
   - **What is wrong:**
     - `review` (`PATH:HEX`) specifies no regex for `PATH`; an unvalidated path containing tabs, newlines, colons, leading `/`, or `..` could corrupt the TSV table or inject a second row.
     - `--add-gen` omits `--role` (or a fixed default of `royalty`), and hex fields don't specify lowercase `[0-9a-f]` (risking case mismatches in B1 step 5).
     - Date/status invariants aren't stated: `status=active` must require `ended=-`; `status=ended` must require a real calendar date `>= appointed`; `--add-gen` must refuse if an `active` row for that role still exists; `--end-gen` must refuse if the row is missing or already ended.
     - Snapshot creation doesn't specify skipping on initial file creation, atomic `O_CREAT|O_EXCL` (and a lockfile) to make "refuses to overwrite" race-free, `/etc/gstories/` + `appointments.d/` modes (`0755`), parent-dir `fsync` after `rename`, or `--check` verifying `root:root` ownership and `0644` (non-writable by `osmon`).
   - **Fix:** Add a one-paragraph spec block covering `PATH` regex (`^[A-Za-z0-9._/-]+$` with no `..`, no leading `/`, no colon), lowercase hex, status/date invariants, refuse-on-existing-active, lockfile + `O_CREAT|O_EXCL` snapshot (skipped on first creation), dir `fsync`, and `--check` ownership/mode checks. Also note whether the owner runs `gs-appoint` over SSH as `osmonadmin` (since seed section 6 says the local console cannot paste 168 hex characters).

3. **Should-fix — Leftover omissions from Round 1 #8 in [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L389) and [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md#L4).**
   - **What is wrong:** (a) Seed section 4 ("The weekly update", line 389) still lists `the authorized_keys of root, the admin and gsmon` — omitting `gsstew` despite section 2d adding it. (b) E8 H2 "Heat guard" (line 264) still says `(its own small service, not the 5-minute timer)` right below the updated 15-minute status file. (c) E8's header (line 4) still reads `DRAFT rev 0.14, 2026-12-30` despite 2027-01-01 edits.
   - **Fix:** Add `gsstew` to seed section 4 line 389; change "5-minute timer" to "15-minute timer" in E8 line 264; bump E8's header to `rev 0.15, 2027-01-01` (recording the banner, 15-min fix, and `gsstew` note).

### Notes

4. **Note — Minor stale pointers in [nobility/README.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/README.md#L8), [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L161), and [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L268).**
   - **What is wrong:** (a) `nobility/README.md` still says `Both chats read this file first` (line 8; three cells now), `rev 0.12` for E8 (line 91), and `Seed 0.8` (line 93). (b) Plan D's top banner ([05_plan_D_dev_only_aiserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/05_plan_D_dev_only_aiserver.md#L8-L9)) points to `AGENTS.md` and seed section 2c for step 3's account details, but neither mentions that `osmon` is no longer in `input` (only seed section 11 does). (c) Seed 2f step 4 (line 268) still lists `.claude/ settings, agents and briefs` without `docs/reviewers/` (unlike section 2).
   - **Fix:** Update `nobility/README.md` lines 8, 91, 93; add `osmon is not in wheel or input (checked 2027-01-01)` to seed section 2c ("Accounts"); add `docs/reviewers/` to seed 2f step 4.

5. **Note — Minor succession/decision naming in [STATE_OF_THE_REALM.md](file:///home/osmon/Desktop/Experiments/gstories/royalty/STATE_OF_THE_REALM.md#L104) and [section 8](file:///home/osmon/Desktop/Experiments/gstories/royalty/STATE_OF_THE_REALM.md#L126-L127).**
   - **What is wrong:** (a) Section 6 line 104 calls `11_plan_E_rev_admin_seat.md` "plan E revision 11" instead of "plan E revision 0.5", which could mislead Gen 2 into looking for a newer revision. (b) Section 8 item 4 references "the owner's manifest, B1" without naming [APPOINTMENTS.md](file:///home/osmon/Desktop/Experiments/gstories/royalty/APPOINTMENTS.md) as the concrete pre-Gen-2 deliverable.
   - **Fix:** Change "plan E revision 11" to "plan E revision 0.5 (`11_plan_E_rev_admin_seat.md`)"; mention `royalty/APPOINTMENTS.md` in section 8 item 4.

6. **Note — Seed section 6 generation table at hand-over ([nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L456)).**
   - **What is wrong:** The Gen 1 row currently ends at 0.8 (expected while 0.9 is uncommitted).
   - **Fix:** Record seed 0.9's commit and the passing whole-geneline review report in Gen 1's row at hand-over.

## Direct answers to Questions 2–4

- **Q2 (New contradictions / go-rule consistency):** No new authority-by-text paths were introduced. The new go rule is consistent across `AGENTS.md`, `nobility_seed.md` (sections 3, 5, 6), `STATE_OF_THE_REALM.md` (section 1), and `nobility/README.md` (defers to `AGENTS.md`). The only new contradiction is inside `royalty/APPOINTMENTS.md` itself (finding #1).
- **Q3 (Is `royalty/APPOINTMENTS.md` sound enough to build?):** Nearly — the overall architecture (root-owned TSV state table, CLI flags, `/dev/tty` confirmation, atomic write, immutable snapshots, Proving Ground rehearsal, explicit non-enforcement boundary) is sound. Fix findings #1 and #2 in the design first so the builder and `claude-goldfish` review work from an unambiguous spec.
- **Q4 (Anything else blocking Generation 2):** Nothing blocking. Once findings #3–#6 are tidied up and committed (and `gs-appoint` is built/rehearsed if the owner wants `/etc/gstories/appointments` live before hand-over), a fresh Generation 2 can start safely from these files.
