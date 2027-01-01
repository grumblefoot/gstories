Verdict: Changes required — 3 blocking, 7 non-blocking.

Reviewed: HANDOFF.md "Job 4 Plan" (§1–5), ANSWERS.md top 100 lines (the two newest owner entries), `amdserver/e7/p3_spm.sh`, `amdserver/e7/p4_sillytavern_stfront.sh`, `amdserver/e8/apps/st_stage.sh`, plus `docs/reviewers/security-architect.md` as the lens. Cross-checks were read-only against `p1_host_prep.sh`, `p4_setup_accounts.sh`, `probe_stfront_live.py`, `h1_build.sh`/`egress.nft`, the `proving-ground` tool, `staged_hashes.txt`, `expression_record.md`, `AGENT.md`.

Blocking

B1 — Python deps: the plan re-resolves instead of reusing AMDServer's pinned lock (HANDOFF §1 row 2). `uv pip compile --generate-hashes` run today resolves whatever is current on PyPI, not the set AMDServer runs. AMDServer's exact set is already in the repo: `amdserver/e7/staged_hashes.txt:11` pins `requirements-py314.lock` = SHA-256 `6e91c553…` (24 wheels, each file's SHA-256 listed at lines 19–42). Silent divergence is exactly what the owner's rule forbids ("every place they need a change is a finding to record, not a silent edit"). Minimal fix: stage the wheels from the existing lock (`pip download --require-hashes` against the pinned names/versions/hashes, verify against `staged_hashes.txt`); if regeneration is wanted, diff the new lock against `6e91c553…` and record the diff as a finding.

B2 — Synthetic ST handle `pgadmin` breaks check 2 (§3/§5). `probe_stfront_live.py --check-stream` hardcodes login handles `("admin", "default-user")` (`amdserver/e7/probe_stfront_live.py:155`), and `p4_setup_accounts.sh` disables `default-user` and changes its password (`amdserver/e7/p4_setup_accounts.sh:91,106`). With `--admin pgadmin`, the probe's `admin_login` fails and check 2 can never pass. Minimal fix: keep the admin handle as `admin` (AMDServer's own default is `admin`, `p4_setup_accounts.sh:18` — synthetic-ness lives in the password; this also improves parity). Any probe edit instead becomes a recorded finding.

B3 — Review gate incomplete (§5). Only `stage_stack.sh` gets a named gate. The net-new guest artifacts — the P1 mirror script, `llm_stub.py`, `llm-chat@hauhau`/`llm-embed` unit files (root-owned units that enforce Bearer tokens) and guest egress changes — have no review round, while the HANDOFF rule says "Claude goldfish for the final round of root or network work." Minimal fix: name the round covering those artifacts (goldfish on the stub units + guest egress before run; a Hermes round at minimum, with the root-inside-guest rationale stated).

Non-blocking

N1 — Sequence gap: `st-lock-content.sh` must be re-run after `p4_setup_accounts.sh` creates accounts ("Re-run after creating any new SillyTavern user account", `p4_sillytavern_stfront.sh:101`). §3/§5 don't say it; add the step or new user dirs ride unlocked into `castle`.

N2 — `stage_stack.sh` cannot reuse `st_stage.sh` as-is: it requires `OLD_BUILD` 1.20.1 archive (`st_stage.sh:33-35`), the local dev checkout `SPM_REPO` (`st_stage.sh:26,36,100` — the dev copy the owner excluded as a source) and `AMDSERVER_HOST`. Plan should enumerate which checks it replicates — tarball SHA `f4d373a5…`, git-archive-vs-commit `diff -r`, `package.json` version, `npm ci --omit=dev`, S8-R6 symlink check — and state that the 1.20.1 lockfile/`node_modules` equality checks (an update-provenance check, not a fresh-build one) are dropped, and that `SPM-Chat-ID` comes from `git archive 6586fa94 st_extension/SPM-Chat-ID` of the GitHub clone.

N3 — H1 verification must be explicitly ephemeral. `egress.nft:67-68` default-drops every account including `rehearsal` outbound; if that persists enabled, the next `proving-ground start` fails its fence check (`nobility/proving_ground/proving-ground:190` curls `fedoraproject.org` from inside the guest). The castle-keeps-P1-egress resolution is sound; add: load H1's table only transiently via `nft -f` for the syntax/behavior observation, and record the recovery path (`proving-ground reset` to castle) if a session crashes with H1 rules live.

N4 — "Built from clean (with W1.3 + S1 layered on top)" deviates from the owner's middle way (rehearse new steps on top of the existing `castle`). A full from-clean sequence is defensible as a 9a mini-rehearsal, but the plan should say why, and confirm `save-castle` only on full pass so the current castle survives a failed run.

N5 — "p3 unchanged" needs `sudo` present in the guest (`p3_spm.sh:30` uses `sudo -u spm -H`); add it to the pre-egress package list.

N6 — §4 limits list is good and 1024-dim correctly matches the real Qwen3-Embedding-0.6B (keeps pgvector dimensionality faithful). Add plainly: stubs also don't prove real SSE chunk timing/framing under load, stop-token/tool-call semantics, embedding similarity quality (a fixed unit vector exercises plumbing, not SPM's retrieval behavior), or real key-rotation/rejection paths.

N7 — Name drift worth a line in the plan: GitHub repo is `SovereignPersonaMesh` while the aiserver dev path is `SovereignPersistanceMesh` (`st_stage.sh:26`); and the git-archive SPM tarball will not hash-match E7a's archive (`5008fedc…`, `expression_record.md:12`) — the commit hash is the invariant, per the owner's own instruction. Saying so now prevents a future review chasing archive hashes.

Compliance summary (focus areas)

1. Provenance: compliant with both ANSWERS entries — GitHub pins for SPM (`6586fa94`/`v0.6.0`, compare-vs-aiserver as finding), ST `1.20.2`@`ee4bd4f…` matching `st_stage.sh:19`, extension from the same commit, `SillyTavern-SPM.git` cloned only for the hash comparison, pgvector digest+image-ID+OCI archive matching `p3_spm.sh:20`, no copies from `../SillyTavern/`, `logs/`/`qa-logs/`/`backups/` or AMDServer. Sole gap: B1 (wheel lock).
2. Parity: faithful — `spm` lingering + subuid 200000-265535 (mirrors `p1_host_prep.sh:56-62`), Quadlet user unit `Pull=never` + Podman secret (mirrors `p3_spm.sh:90-123`), same accounts/ports, `egress-rules.service` + `user@<spm_uid>.service.d/egress.conf` (mirrors `p1_host_prep.sh:161-188`). This gives W1.4 the exact topology (spm user manager holding a Quadlet user unit) that produced the AMDServer misread.
3. Deltas: all three verified accurate against the scripts (P1: `p1_host_prep.sh:28-29,69,117`; P4: `p4_sillytavern_stfront.sh:18-19`; H1: `h1_build.sh:52-54,75-78`). Castle-keeps-P1-egress vs fence_check is sound modulo N3.
4. Stubs: realistic for the probe's path (ST→5051→spm-proxy→engine→8081, model `gstories-chat` per `spm.env`, `llm-chat@hauhau` referenced by `p3_spm.sh:254`); plan correctly notes creating `llm_chat.key`/`llm_embed.key` before P3, which P3 itself never creates; limits stated, extend per N6.
5. Gates: synthetic-only boundaries and offline guest install are well specified; the gate set is incomplete (B3).

Suggested save path if the build chat wants the report on disk (I did not write it — read-only): `docs/audits/proving_ground_stack_plan_r1_hermes.md`.
