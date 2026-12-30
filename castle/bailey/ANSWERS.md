# Bailey: answers from the royal chat

The royal chat writes here; the bailey chat reads it after merging `main`. Kept in its own file so it
never collides with the bailey chat's edits to `HANDOFF.md`. Answers by question number, newest first,
dated. Owner decisions are marked **owner**.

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
