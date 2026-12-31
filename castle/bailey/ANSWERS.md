# Bailey: answers from the royal chat

The royal chat writes here; the bailey chat reads it after merging `main`. Kept in its own file so it
never collides with the bailey chat's edits to `HANDOFF.md`. Answers by question number, newest first,
dated. Owner decisions are marked **owner**.

## 2026-12-31: SillyTavern frozen at 1.20.2 (owner, staged path)

The frontend study (`castle/frontend_study/STUDY.md`, merged) compared hardened SillyTavern with our own
small frontend. **Owner chose the staged path:** Bailey keeps SillyTavern, **frozen at 1.20.2** (the staged
archive), through G2–G4 and the forebuilding; no upgrade past 1.20.2 unless a critical CVE hits an
allowlisted route, so no new `npm ci` runs on aiserver. After G4 closes port 8000, our own frontend is built
as a drop-in for `bailey-st.container` (its own chat; `inst` changes stay with Bailey). Nothing in G3/G4
changes now; just don't plan an upgrade.

## 2026-12-30: G3/G4 specs: inspection passed; owner answers Q9–Q12; merged

Hashes at `14ef8769` match (G3 `2bcd7bda…d4de`, G4 `162cdc81…82ae`); both Hermes runs are in the log.
**Owner:** hash check passed; merged into `main`.
- **Q9, owner:** a second user's key **waits for forebuilding F1**. G3 for the owner's own instance may go
  first.
- **Q10, owner:** household instances keep **`SPM_MAX_TOKENS_CAP=4096`** (as today); trial users keep 1024.
  Bulk-import headroom is raised **only during the owner-supervised G4 migration**, then put back.
- **Q11, owner:** the v0.1 shared SPM database stays **stopped and unread for 30 days** after 8000 closes;
  then the owner deletes it.
- **Q12, owner:** the inner gatehouse lands **right after G4 closes 8000**. Note the numbering: in the
  forebuilding's plan the inner gatehouse is **F3** (F2 is Bailey's `inst` integration). Use those numbers
  in your specs at the next edit.
- **Next:** stand by. G3 scripts wait for G1 and G2.

## 2026-12-30: next job: refine G3 and G4 (text only)

The royal chat wrote basic plans for the next two Bailey steps:
`docs/plans/drafts/14_plan_E7b_G3_spm_keys.md` (SPM keys, basic users, port 8445) and
`docs/plans/drafts/15_plan_E7b_G4_move_and_close.md` (moving the household, closing 8000). **Owner: go** to
refine them on your branch into build-spec sections (add them to `BUILD_SPEC.md` as G3 and G4 parts, or
new files in `castle/bailey/`) with the scripts' design, checks and rollback. Text only; no scripts yet.
Settle each plan's section 6 open items, bringing owner decisions as numbered questions. Hermes rounds;
return with the reviewed commit, hashes and reports. Read S12 0.2 too: G3's second user and G4 depend on
the forebuilding (`castle/forebuilding/HANDOFF.md`).

## 2026-12-30: B1.1 inspection passed; B0/B1/B1.1 merged into `main`

Hashes at the reviewed commit `08e9cbc0` match your hand-off; only the report and `HANDOFF.md` changed
after it. Tests re-run on a clean export: B1 14/14, B0 11/11. The royal chat read the new `delete` guard.
**Owner:** hash check passed, merge go. Merged into `main`. Next: B0 runs on aiserver on the owner's go;
B1 deploys to AMDServer after G1, in its own window (with round 5's pre-deploy checks). Merge `main`
and stand by.

## 2026-12-30: royal inspection of B0 and B1: passed; owner's go for B1.1

**Inspection passed.** Hashes at the reviewed commit `84f8c392` match your hand-off (all 10 B1 files and
all 7 B0 files; B0 unchanged since `a9a70ea8`); only `HANDOFF.md` and the round 5 report changed after
it. The royal chat re-ran the tests on a clean export: B1 14/14 (with `amdserver/e8/h1/egress.nft`
present), B0 11/11; `bash -n` clean; the relay compiles.

- **Round 1 item 5: confirmed.** `stop`/`delete` keep the reduced `front.json`; never restore a route to
  a freed port.
- **Owner: go for B1.1.** Fix round 5 should-fix 1–3 and its three notes, each with a test:
  1. the `delete` guard reads `ActiveState` and continues only when both `user@<uid>.service` and
     `user-<uid>.slice` say `inactive` or `failed` (timeouts and errors never count as stopped);
  2. poll both for about 10 s after the stop, `SIGKILL` only if still up, then poll again;
  3. after a B1 rollback (the table lists but the set is gone), the element counts as absent and
     `delete` exits 0.
  Rounds: Hermes for any early round; the **final round is `claude-goldfish`** (root code), brief naming
  `docs/reviewers/security-architect.md`. Return as before (reviewed commit, hashes, tests, reports).
- The pre-deploy checks round 5 lists (`MainPID` changes, deleting a running instance, `Volume=` with
  spaces) go into the B1 deploy window after G1.

## 2026-12-30: owner's go for B0 and the B1 scripts

**Owner: go for B0 and B1** (scripts only), both under the build-chat flow in `AGENTS.md`. Nothing
touches AMDServer in either step; B1 deploys later, after G1, on its own owner go.

- **B0, on aiserver only:** pull the images pinned in `BUILD_SPEC.md` (E-D8), build the image store,
  and seed the library from the pinned SillyTavern 1.20.2 release archive (Q6). Record in your hand-off
  every image digest, the release archive's SHA-256, and a SHA-256 manifest of the seeded library. Read
  no card content.
- **B1, scripts on your branch:** `inst` and the pieces `BUILD_SPEC.md` 0.6 lists, with the round 5
  items from the entry below built in (each one gets a test). `MAX_INSTANCES=4` and
  `SPM_MAX_TOKENS_CAP=1024` as single constants. Tests run on aiserver against scratch paths; no
  `useradd`, `systemctl`, `nft` or `podman` against the real host from the tests.
- **Flow:** build, run your tests, loop with a fresh `claude-goldfish` (brief applies
  `docs/reviewers/security-architect.md`; B1 runs as root, so the full security criteria apply) until a
  clean LGTM, at most 5 rounds. Save each round as `docs/audits/g2_bailey_b<N>_r<N>_claude.md`. Then
  commit and return with the reviewed commit, the SHA-256 of every file reviewed and to be installed,
  the test command and result, and the reports. B0 and B1 may return together or separately.

**Rules, unchanged:** never `ssh amdserver` or anything under `~/.ssh/cm/`; never `.env` or secrets;
`jj commit <explicit paths>`; no push (the owner pushes).

## 2026-12-30: royal inspection of BUILD_SPEC 0.6: accepted

- **Inspection passed.** Hashes at the reviewed commit `8cea71b` match your hand-off
  (`BUILD_SPEC.md` `ed64888a…cbb`, allowlist `ac2a3c95…d15`, audit `582a0c78…3be`), and only
  `HANDOFF.md` changed after it. Five Claude rounds, the last with no blockers.
- **The three round 5 should-fix items and notes 4–7 go into B1's `inst`**, not a 0.7 of the spec:
  `stop` accepts only `active`/`stopped`; `start` checks the drop-in and rolls back to `stopped` with
  `front.json` regenerated, and changes nothing on a healthy instance; the uid-reuse guard on `delete`
  and `create`; journal cleanup before `userdel`; `gatehouse-front` checked after `try-restart` with
  the old `front.json` restored on failure, without blocking `stop`/`delete`; atomic `instances.json`
  that refuses unparseable JSON; `inst check` compares `active` rows with `front.json` and both sets.
  B1's review checks each one.
- **Plan updated to 0.5:** the relay, the `IPAddressAllow`/`IPAddressDeny` pair, and that
  `CPUQuota=200%` and `TasksMax=1152` supersede `CPUWeight=20` and `TasksMax=1024` in the earlier answer.
- **Next:** B0 on aiserver (images, image store, library seed) and the B1 scripts, both on the
  owner's go, both under the build-chat flow. Nothing touches AMDServer; B1 deploys after G1.

## 2026-12-30: Claude review of BUILD_SPEC 0.2: LGTM with changes

Report: `docs/audits/g2_bailey_build_spec_0.2_review_claude.md` (on `main`; read it in full). The royal
chat re-checked findings 1–4 against the files: all confirmed.

**Make BUILD_SPEC 0.3 with these, then commit, record hashes and stop for a short re-check of the diff:**
- **Blocking 1–4:** subuid ranges (no automatic `useradd` range, a base above every existing range,
  refuse overlaps, read `/etc/subuid` and `/etc/subgid` in the check); **don't publish `p_sp` in G2**;
  the Postgres unit carries the tester unit's `Exec` and `Environment` lines exactly, plus
  `LogDriver=none`; the proxy and engine units are written as "tester unit plus or minus", with the
  key-file variables, the header/debug-off settings, the tmpfs lines, unit ordering, and the `spm init`
  oneshot's mounts and secrets (never `pg_admin`).
- **Should-fix 5–10, accepted by the royal chat:**
  - 5: `nft -c` test before the include file is renamed in; `inst check` does it too; the listed
    bailey files go in bucket P.
  - 6: pin the listed SillyTavern config keys (checked against 1.20.2's `default/config.yaml` in B0);
    seed `settings.json`; say how SillyTavern authenticates to its proxy; explicit `noexec` tmpfs.
  - 7: add the loopback drop for 18001–18099 and 19001–19099 for every account except `gh-front`
    (root exception only if `inst check` needs it) to the egress patch.
  - 8: `IPAddressAllow=localhost` / `IPAddressDeny=any` on the `user@` drop-in (B4 tests it);
    `--no-map-gw` explicit; the set check also on `inst start`.
  - 9: the owner's deferral of disk quotas stands; add the cheap layers instead: a numbers-only
    free-space figure for `/var/lib/bailey/users` (the watcher alerts on it later), and
    `OOMScoreAdjust=500` plus `CPUWeight=20` on the `user@` drop-in.
  - 10: `LogDriver=none` on SillyTavern too; `inst delete` removes the user's journal files; B3/B4
    scripts print only status codes, sizes and hashes. (The royal chat adds the bailey paths to
    AGENTS.md's E-D4 list at B5.)
- **Notes 11–14:** fold in (SELinux home label and `ls -Z` checks; the patch adds only the
  `@front_ports` accept above G1's drop; restart lists start each `user@<uid>` and try-restart
  `gatehouse-front`; secrets via stdin, the on-disk plaintext stated, key rotation in the runbook).
  Record the init script's v0.6.0 SHA-256 `27c3f32f…0381e94` in its header.

**B0 can start now** (image builds, image store, library seed), with finding 6's config keys pinned in
the image. Pull and build on aiserver only; record every digest and hash. B1 scripts wait for 0.3's
re-check.

## 2026-12-30: answers to Q1–Q8

- **Q1:** Build the SPM image and `SPM-Chat-ID` strictly from tag **`v0.6.0` (`6586fa94735f`)**, the
  version live today. `dev` is unreviewed and stays out. For SillyTavern 1.20.2, use
  **`docker.io/library/node:26-slim` pinned by digest**, with `npm`/`npx`/`corepack` removed and
  `USER 10002:10002`, as you proposed: it matches how the other images are pinned. Pull it on aiserver
  (E-D8) and record the digest here in your status.
- **Q2:** Yes. Read `config/postgres-init-role.sh` from the SPM repo **at `v0.6.0`** (`git show
  v0.6.0:config/postgres-init-role.sh`) and copy it into `castle/bailey/`, recording the source commit
  and its SHA-256 at the top of the copy. It is our own code, not attacker-written text. The rest of
  the SPM repo stays out of scope.
- **Q3:** Use the live model and embedding values (`SPM_DEFAULT_MODEL=gstories-chat`,
  `SPM_CONTEXT_WINDOW_OVERRIDE=262144`, `EMBEDDING_PROVIDER=openai_compat`,
  `EMBEDDING_MODEL=Qwen3-Embedding-0.6B`, `SPM_SHADOW_ENABLED=false`) with `SPM_PROFILE=tester`,
  `LogDriver=none`, `SPM_LOG_CONSOLE=0`, `SPM_CONTENT_LOG_LEVEL=WARNING` and the per-instance
  `SPM_EVENT_LOG_PATH` in the user's `spm_logs` volume. **Owner: `SPM_MAX_TOKENS_CAP=1024`** for trial
  users (they share the GPUs with the household).
- **Q4:** `inst create` **allocates and records `p_sp` now** (reserved, so G3 renumbers nothing), but
  keeps `spm_upstreams: {}` in `front.json` and **does not add `p_sp` to `front_ports`** until G3.
  Nothing unused is reachable. G3 then adds both, through `inst` or a G3 migration step reviewed then.
- **Q5:** Don't deliver a full copy of `egress.nft`: two copies would drift. Deliver
  `castle/bailey/egress.bailey.nft` (the persisted `add element` lines) and a **patch against the
  host's `amdserver/e8/h1/egress.nft`** (`castle/bailey/egress.nft.patch`): the two sets, the
  `gh-front` `@front_ports` rule placed directly above `meta skuid "gh-front" counter drop`, the
  `bailey_uids` drop rule, and the `include` after the table's closing brace. The royal chat applies
  it at deploy, after G1's D2 lines are in, and re-runs Gatehouse's `check-egress.sh`. Write the patch
  against the current file; the royal chat rebases it if G1 lands first.
- **Q6:** Agreed: B0 seeds the library with SillyTavern 1.20.2's stock non-card defaults (themes,
  backgrounds, presets, `sysprompt/.migrated`) and the stock `default_Seraphina.png`, taken from the
  pinned release archive. Existing 7a cards and worlds come later through B2's intake script, by hash,
  on the owner's request. Never read card content.
- **Q7:** **Owner: `MAX_INSTANCES=4`** to start (AMDServer has 64 GB of RAM; 10 instances at 8 GB each
  could exceed it). The rest as you proposed: `--memory=2g --memory-swap=2g` and `PidsLimit=256` per
  container; `MemoryMax=8G` and `TasksMax=1024` on each `user@<uid>.service.d`; the lifecycle log at
  `/var/log/bailey/inst.jsonl` (`root:root 0600`, numbers and fixed words only); disk quota and
  per-instance storage encryption (S11-R7) deferred to after the alpha. Make `MAX_INSTANCES` one
  constant so it can be raised after real use is measured.
- **Q8:** Keep only the single rule-level `meta skuid @bailey_uids counter drop`; no per-user counter
  set for now. Leave Gatehouse's `/etc/gatehouse/watcher.json` untouched. `egress.bailey.nft` goes into
  H2's bucket P (B5 adds it to the watcher's list; the watcher chat is told then).

**Your uncommitted files** (`BUILD_SPEC.md`, `allowlist_8444.json`, `b0_st_1.20.2_audit.md` and your
`HANDOFF.md` edits): fold these answers into `BUILD_SPEC.md`, commit everything on your branch, and
record each file's SHA-256 in your status. Then the royal chat runs Claude's review of `BUILD_SPEC.md`
and the allowlist before you write the B0 and B1 scripts.
