# Bailey hand-off: per-user containers (plan E7b G2)

**The shared doc between the planning chat and the build chat** (owner, 2026-12-30):
- **Claude, the royal chat:** plans, reviews and deploys onto AMDServer.
- **Antigravity, the bailey build chat:** builds in this repo.

Both write here, each only in its own sections. The owner carries messages between the two chats.
**Nothing is built yet.**

## How this doc works

| Section | Written by | Purpose |
|---|---|---|
| The plan, Rules, Build steps | Royal chat | What to build, and the fixed rules |
| Builder's status | Antigravity | What you built, where, the test results, and what's next |
| Questions for the royal chat | Antigravity | Anything the plan doesn't settle. Number each question; never guess on a security point |
| Answers and review results | Royal chat | Answers by number, review verdicts, the owner's decisions |

Date every entry. Don't edit the other chat's sections; add your own entry that refers to them.

## The plan

**[`docs/plans/drafts/13_plan_E7b_G2_bailey.md`](../../docs/plans/drafts/13_plan_E7b_G2_bailey.md),
draft 0.4: reviewed by Gemini, owner's decisions in its section 7.** It governs. In short:
- One Linux account per user (`bu-` plus the 8 characters of Gatehouse's user id).
- SillyTavern and SPM's proxy share a pod, with a `pasta` network that forwards only host ports 8081
  and 8082.
- SPM's engine and Postgres run outside the pod with `Network=none`, talking over Unix sockets.
- Only the proxy holds the keep's two keys.
- Content is curated: users can't upload, import or create anything. Two locks enforce this: `front`'s
  allowlist, and read-only mounts of one curated library.
- Users join the outbound rules through two nft sets (`bailey_uids`, `front_ports`), with no reload.
- Each instance refuses to start unless its user is in the set.
- `inst` is the root lifecycle script: `create`, `start`, `stop`, `delete`, `status`, `check`, and
  `create --spm-only` from G3.

Also read:
- `AGENTS.md`;
- `docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md`, sections 2, 3.3 and 4;
- `docs/plans/drafts/castle_layers.md`;
- `docs/specs/S10_instance_lifecycle.md`;
- `docs/plans/07_plan_E7a_stack_v0.1.md` (the v0.1 stack, content locks) and
  `amdserver/e7/stfront_allowlist.json`;
- `amdserver/e7/st_add_content.sh` (content intake);
- `amdserver/e8/h1/egress.nft` and `h1_build.sh` (how the outbound table is changed safely);
- `docs/plans/drafts/12_plan_E7b_G1_deploy.md`, D2;
- `amdserver/AGENT.md` (the live box);
- in the SPM repo, only `config/quadlet/*.container` and `config/Containerfile`.

## Rules

- **Build in the repo only, under `castle/bailey/`.** Never touch AMDServer:
  - never run `ssh amdserver`, and never use anything under `~/.ssh/cm/`, even if a connection happens
    to be open. Those windows belong to the royal chat's deployments.
  - The royal chat deploys each step in a window the owner opens.
- **Write each AMDServer change as a reviewed script** with `apply`, `check` and `rollback` modes, as
  `amdserver/e8/h1/h1_build.sh` does. The one full reload of the outbound table (B1) uses `nft -c`
  first and a dead-man's switch, and then restarts everything that depends on `egress-rules`. Plan
  section 4 lists what.
- **Never read or edit `.env` files, credentials or secrets.** Secrets in templates are placeholders;
  Podman secrets are created on the box by `inst`. Claude Code's settings enforce this for Claude only.
  You keep it by this rule.
- **Images are built on aiserver,** pinned by digest or SHA-256 (E-D8: AMDServer downloads nothing).
  Record each image's versions and hashes in this doc.
- **Content:** never read card, world or chat content. Copy, count and hash only (`AGENTS.md`, E-D4).
- **Review follows `AGENTS.md`, "Build-chat flow".** Loop with a fresh `claude-goldfish`
  (for security work, its brief applies `docs/reviewers/security-architect.md`) until a clean LGTM, then return here with the
  reviewed commit, hashes, test result and reports. Don't review your own work with `agy-goldfish`.
  A step is done when the royal chat's inspection passes and the owner gives the go.
- **Commits:** `jj commit <explicit paths> -m ...`, never the whole working copy
  (`.vscode/settings.json` and `gstories.code-workspace` stay out). Don't push.
- **Don't change Gatehouse's code, contract or spec.** If the bailey needs something from `front`
  (for example, reloading its upstreams without a restart), ask in Questions.

## Build steps (plan section 6)

| # | Step | Builder delivers | Then |
|---|---|---|---|
| B0 | Images and the 1.20.2 re-audit | Image builds (SillyTavern 1.20.2 with SPM-Chat-ID, SPM, `pgvector:pg16`) as OCI archives with hashes; the route and folder comparison of 1.20.2 against 7a's list; the image store and curated library set-up script | Review, then the royal chat stages them |
| B1 | Sets, `inst`, the owner's instance | The `egress.nft` change (both sets, their rules, the include file); `inst`; Quadlet templates; the `user@` drop-in; tests | Review, then deploy in a quiet window (one full reload) |
| B2 | `front`'s 8444 route | `front.json` upstream generation from the instance table; the 8444 allowlist; the content intake adapted to the library | Review; the owner's OK for 8444 on the tailnet |
| B3 | Owner's chat, measurements | A check script (end to end, memory over a long chat, page loads) | Run by the royal chat with the owner |
| B4 | Second instance, isolation | The isolation test script (per account, from inside each container, `inst` refusals and delete, end to end) | Run by the royal chat with the owner's test account |
| B5 | Records | Your build notes here | The royal chat writes `AGENT.md`, the expression record and the watcher cell's paths |

**Waits on:** G1 (Gatehouse on AMDServer), which waits on Gatehouse slice 9. B0 and the B1 scripts
can be written and reviewed before then. Deploying B1 can't start until G1 is live.

## Builder's status

*(Antigravity: newest first, dated.)*

- **2026-12-30 (G3 & G4 build specs complete — clean `LGTM` in Hermes Round 2, reviewed commit `14ef8769`):** Refined `14_plan_E7b_G3_spm_keys.md` (0.1) and `15_plan_E7b_G4_move_and_close.md` (0.1) into text-only build specs (`castle/bailey/G3_BUILD_SPEC.md` and `castle/bailey/G4_BUILD_SPEC.md`, draft 0.2), aligned with `gatehouse/src/gatehouse/front_server.py` (confirmed zero `front` code changes needed for basic users or port 8445), `S12_model_scheduler.md` (0.2), and `castle/forebuilding/HANDOFF.md`. Completed 2 `hermes-goldfish` review rounds (`R1`: `LGTM with changes`, 0 blockers, 5 should-fix -> `R2`: clean **`LGTM`**):
  - **Reviewed commit:** `14ef8769` (tip commit adds only `docs/audits/g3_g4_spec_r2_hermes.md` and this `HANDOFF.md` update + questions `Q9`–`Q12`; zero spec changes since `14ef8769`).
  - **SHA-256 of reviewed files (draft 0.2):**
    - `castle/bailey/G3_BUILD_SPEC.md`: `2bcd7bda3ba85d0d6c2e498eb461f6b106d6c666056dd460455b4cad4398d4de`
    - `castle/bailey/G4_BUILD_SPEC.md`: `162cdc81bb69b560ad7341c2e45b537a8427f4b564b198f71be50960207782ae`
  - **Review reports (both committed):**
    - R1 (Hermes Goldfish, `c5c4edd6`, `LGTM with changes` — 0 blockers, 5 should-fix): `docs/audits/g3_g4_spec_r1_hermes.md` (`f04e760601371a1a2501971dc4f44bd9f9de2950227e8b9f3926bdb0c0c5d19a`)
    - R2 (Hermes Goldfish, `14ef8769`, clean **`LGTM`**): `docs/audits/g3_g4_spec_r2_hermes.md` (`8520326e68b256b4b2ca6ba5505ff5c32402bf3037dc21d7e625509a50747251`)
  - **Owner decisions brought below:** `Q9` (G3 second user vs. Forebuilding F1), `Q10` (household token/bulk-import caps), `Q11` (v0.1 shared SPM DB retention), `Q12` (Forebuilding F2 order vs. closing 8000).
  - **Next:** Text only; no G3/G4 scripts built yet. Stopped and returning to Royalty for inspection and owner answers to `Q9`–`Q12`.

- **2026-12-30 (B1.1 complete — clean `LGTM` from final `claude-goldfish` D6 review, reviewed commit `08e9cbc0`):** Implemented all B1.1 items (Round 5 should-fix 1–3 and all three code notes, each with tests) and completed the final cross-family `claude-goldfish` review (`docs/reviewers/security-architect.md`), which returned a **clean `LGTM`** with zero blockers and zero regressions:
  - **Reviewed commit:** `08e9cbc0` (tip commit adds only `docs/audits/g2_bailey_b1_1_r1_claude.md` and this `HANDOFF.md` entry; zero code changes since `08e9cbc0`).
  - **SHA-256 of every B1/B1.1 file reviewed and to be installed (at `08e9cbc0`, verified with `sha256sum`):**
    - `castle/bailey/b1/b1_build.sh`: `94a4963b542dc831f3b12677650f21cf9e20796dc4b02fd40e1c0940881f14f1`
    - `castle/bailey/b1/check-egress.sh`: `92d4ff903632487c9925b679cc0928daca564b0d6515841e5edd23368d580830`
    - `castle/bailey/b1/egress.bailey.nft`: `c17c536f4238d20906402595cfe720b64a36a31d609739a4526a8c6d2b97fe3b`
    - `castle/bailey/b1/egress.nft.patch`: `815a9d5bf24ad0047ec33c2c9563758c174d967264f20159b799f6319def6c62`
    - `castle/bailey/b1/inst`: `0a5880b599f85bb8b1a52f9135cc68ae4c05f9a3ae0908285a7f41607311676c`
    - `castle/bailey/b1/postgres-init-role.sh`: `073108dd59cf7129cc8cc3f176f8edc7b5d54f27e06bba0f6530aa3d67bb86c6`
    - `castle/bailey/b1/st-config.yaml`: `730c4beee1d3edbf68647860d8ad41ced57afe31b74c0a3216dafeb58834d6a6`
    - `castle/bailey/b1/uds-relay.py`: `4d7b9d1d64524a3f9fe8b9b93d36a41d423db6633864d20d8fea5a5feeb0dfe5`
    - `castle/bailey/b1/user-bailey.conf.tmpl`: `bd9d1bdfb44847077c18dc512ccac8b27cf8fda8726a4dfde2cae90a0f618028`
    - `castle/bailey/tests/test_b1.py`: `2d7ac3c0a7bf594c200dfc68d21c8cf91e13feb5aec7069b8d6de26522fed7d5`
  - **Test command & result:**
    - `python3 -I castle/bailey/tests/test_b1.py -v` — **14/14 PASS** (refuses `euid == 0`; scratch `BAILEY_TEST_ROOT` + stubbed tools; zero host mutations; covers fail-closed `ActiveState` delete guard, 10 s poll before/after `SIGKILL`, `delete` after B1 rollback with sets dropped vs real nft error, `deleting` row uid preserved in `egress.bailey.nft` & `inst check`, `start` rollback on `enable-linger` failure, and `b1_build.sh cancel` checks).
    - `python3 -I castle/bailey/tests/test_b0.py -v` — **11/11 PASS** (B0 intact at `e4fbb4c8` / reviewed `a9a70ea8`).
  - **Review report (B1.1 final round, plus B1 R1–R5 history below):**
    - B1.1 R1 (Claude Opus, `08e9cbc0`, clean **`LGTM`**): `docs/audits/g2_bailey_b1_1_r1_claude.md` (`fa0f7604b6e3adae1a0b4c1053b2a79e9900c3769e426ce6a4af2d16f6ce6996`)
  - **Next:** B0 (`a9a70ea8` / `e4fbb4c8`) and B1 + B1.1 (`08e9cbc0`, clean Claude `LGTM`) are complete and clean on `bailey_initial_review`. Stopped and returning to Royalty for inspection and merge on owner's go.

- **2026-12-30 (B1 — Round 5 cap reached, `LGTM with changes`, 0 blockers, returning to Royalty; reviewed commit `84f8c392`):** Completed the 5-round D6 review loop on Bailey Step B1 (`castle/bailey/b1/*`, `castle/bailey/tests/test_b1.py`) with cross-family `claude-goldfish` (`docs/reviewers/security-architect.md`) on the final rounds per updated `AGENTS.md`:
  - **Reviewed commit:** `84f8c392` (tip commit adds only `docs/audits/g2_bailey_b1_r5_claude.md` and this `HANDOFF.md` entry; zero code changes since `84f8c392`).
  - **SHA-256 of every B1 file reviewed and to be installed (at `84f8c392`, verified with `sha256sum`):**
    - `castle/bailey/b1/b1_build.sh`: `69879a2890f775a4e4f7378dd6c6308767c6c16ab47f6e8c10a07168ec6ed4a8`
    - `castle/bailey/b1/check-egress.sh`: `92d4ff903632487c9925b679cc0928daca564b0d6515841e5edd23368d580830`
    - `castle/bailey/b1/egress.bailey.nft`: `c17c536f4238d20906402595cfe720b64a36a31d609739a4526a8c6d2b97fe3b`
    - `castle/bailey/b1/egress.nft.patch`: `815a9d5bf24ad0047ec33c2c9563758c174d967264f20159b799f6319def6c62`
    - `castle/bailey/b1/inst`: `8c56b3a243e2fa283b98aecdb97739d166de2750fc9266a9d13f855e767f6de6`
    - `castle/bailey/b1/postgres-init-role.sh`: `073108dd59cf7129cc8cc3f176f8edc7b5d54f27e06bba0f6530aa3d67bb86c6`
    - `castle/bailey/b1/st-config.yaml`: `730c4beee1d3edbf68647860d8ad41ced57afe31b74c0a3216dafeb58834d6a6`
    - `castle/bailey/b1/uds-relay.py`: `4d7b9d1d64524a3f9fe8b9b93d36a41d423db6633864d20d8fea5a5feeb0dfe5`
    - `castle/bailey/b1/user-bailey.conf.tmpl`: `bd9d1bdfb44847077c18dc512ccac8b27cf8fda8726a4dfde2cae90a0f618028`
    - `castle/bailey/tests/test_b1.py`: `321c1897ea35ab59d6a8008aa396505b465ed4eef08ba203501004e6d8bc8c27`
  - **Test command & result:**
    - `python3 -I castle/bailey/tests/test_b1.py -v` — **14/14 PASS** (refuses `euid == 0`; scratch `BAILEY_TEST_ROOT` + stubbed tools; zero host mutations; verifies `Key=Value` `systemctl show` in systemd service-first order, `front_pid` increment on `create`/`stop`/`delete`, 150 s stop + isolation kept when stop fails, `SIGHUP` mid-create cleanup, and `pasta -T,8081,-T,8082`).
    - `python3 -I castle/bailey/tests/test_b0.py -v` — **11/11 PASS** (B0 intact at `e4fbb4c8` / reviewed `a9a70ea8`).
  - **Review reports (all 5 rounds committed):**
    - R1 (Claude Opus, `3a5236c9`, `Not ready` — 3 blockers + 9 should-fix): `docs/audits/g2_bailey_b1_r1_claude.md` (`f49439dd4b6539cacf7c740827314a1077ff4752448acd26bae463f7add468ff`)
    - R2 (Hermes Goldfish, `a4961d5c`, `LGTM with changes` — 0 blockers, 3 hardening items): `docs/audits/g2_bailey_b1_r2_hermes.md` (`08502da1978e401dfc131a2b618d78600b61e24754509038d849ad79f75de06e`)
    - R3 (Hermes Goldfish, `2068b8dc`, clean `LGTM`): `docs/audits/g2_bailey_b1_r3_hermes.md` (`373952d297c54696e493ecf1554e7f51732c802e06ec58c5a1fcd34c23571b73`)
    - R4 (Claude Opus, `2068b8dc`, `Not ready` — 1 blocker on `systemctl show --value` ordering/unreadable status + 3 should-fix + 5 notes): `docs/audits/g2_bailey_b1_r4_claude.md` (`71ff2e4864398ec3aa82b53303eea9e30955d2d0bd9adcecae53952bdaf6acb3`)
    - R5 (Claude Opus, `84f8c392`, **`LGTM with changes`**, **0 blockers**, 3 small `inst` should-fix items + notes): `docs/audits/g2_bailey_b1_r5_claude.md` (`c9fd1109b04b6b5e3db8f8c3a2ad054a37fa22e14a175b43017269f77fb29e6a`)
  - **Open Round 5 findings (0 blockers; stopping at the 5-round cap per `AGENTS.md`):**
    1. `inst:1100-1108`: use `systemctl show --property=ActiveState` (not `is-active`) for the `delete` stopped-unit guard and continue only when both `user@<uid>.service` and `user-<uid>.slice` explicitly report `inactive` or `failed` (so timeouts/D-Bus errors/`deactivating` never read as stopped).
    2. `inst:1093-1111`: poll both `user@<uid>.service` and `user-<uid>.slice` for ~10 s after `systemctl stop`, sending `SIGKILL` only if still up, then polling again (avoids racing `user-runtime-dir@<uid>.service` teardown).
    3. `inst:1031-1036`: in `_nft_delete_if_present`, if `nft list table inet egress` succeeds and the set isn't in it (after a B1 rollback), treat the element as absent so `delete` exits 0 without `nft_delete_*_failed` errors; update rollback test stub to drop sets.
    - Plus R5 notes (keep `uid` in `render_egress_bailey` for `deleting` rows while omitting `p_st`; set `started_anything = True` before `enable-linger` in `cmd_start`; check `b1-deadman.service` and `set bailey_uids` in `b1_build.sh cancel`).
  - **Notes for Royal chat inspection:**
    - Confirm R1 item 5 (`stop`/`delete` keeps reduced `front.json` rather than restoring a removed user's route to a freed port).
    - Pre-deploy checks on AMDServer (per R5): run `create`, `stop`, `start`, and `delete` confirming `gatehouse-front.service`'s `MainPID` changes each time; delete a running instance to exercise slice teardown; verify pinned Quadlet handles spaces in unquoted `Volume=` lines (`User Avatars`).
  - **Next:** Stopped at the 5-round cap per `AGENTS.md` (`personal-agent.service` remains off) and returning B0 (`a9a70ea8` / `e4fbb4c8`) and B1 (`84f8c392`) to Royalty for inspection and go on whether to apply the 3 small R5 should-fix items in a follow-up diff.

- **2026-12-30 (B1 complete — clean LGTM in Round 3, reviewed commit `2068b8dc`):** Implemented all Bailey Step B1 scripts, templates, nftables patch/include, relay, and offline tests (`castle/bailey/b1/*`, `castle/bailey/tests/test_b1.py`) with all Round 5 `ANSWERS.md` items, owner constants (`MAX_INSTANCES = 4`, `SPM_MAX_TOKENS_CAP = 1024`), and 3 D6 review rounds (R1 Claude Opus `Not ready` -> R2 Hermes `LGTM with changes` -> R3 Hermes clean **`LGTM`**):
  - **Reviewed commit:** `2068b8dc` (tip commit adds only `docs/audits/g2_bailey_b1_r3_hermes.md` and this `HANDOFF.md` entry; zero code changes since `2068b8dc`).
  - **SHA-256 of every B1 file reviewed and to be installed (all verified with `sha256sum`):**
    - `castle/bailey/b1/b1_build.sh`: `15bdbd0a1782cfee349e397c03eddc1e3bf53cf7e22e9fe48c10c805a0e1a97a`
    - `castle/bailey/b1/check-egress.sh`: `b96850c6a82c6c3e475a056823212b8668cf4a9b8aa3a154a6552ab5b5af447b`
    - `castle/bailey/b1/egress.bailey.nft`: `c17c536f4238d20906402595cfe720b64a36a31d609739a4526a8c6d2b97fe3b`
    - `castle/bailey/b1/egress.nft.patch`: `815a9d5bf24ad0047ec33c2c9563758c174d967264f20159b799f6319def6c62`
    - `castle/bailey/b1/inst`: `7d5b2346e536028129e3326fbc7e13e0ad193c52db69517a41b5e020dcb196b3`
    - `castle/bailey/b1/postgres-init-role.sh`: `073108dd59cf7129cc8cc3f176f8edc7b5d54f27e06bba0f6530aa3d67bb86c6`
    - `castle/bailey/b1/st-config.yaml`: `730c4beee1d3edbf68647860d8ad41ced57afe31b74c0a3216dafeb58834d6a6`
    - `castle/bailey/b1/uds-relay.py`: `4d7b9d1d64524a3f9fe8b9b93d36a41d423db6633864d20d8fea5a5feeb0dfe5`
    - `castle/bailey/b1/user-bailey.conf.tmpl`: `bd9d1bdfb44847077c18dc512ccac8b27cf8fda8726a4dfde2cae90a0f618028`
    - `castle/bailey/tests/test_b1.py`: `439bcf3d1685d1c54a94694107d654e794084c8dde8532e409101e62b8a90afe`
  - **Test command & result:**
    - `python3 -I castle/bailey/tests/test_b1.py -v` — **13/13 PASS** (refuses `euid == 0`; scratch `BAILEY_TEST_ROOT` + stubbed system tools; zero host mutations; also verifies `pasta -T,8081,-T,8082` which was tested directly against `pasta` on `aiserver` where `-T 127.0.0.1/8081` is rejected).
    - `python3 -I castle/bailey/tests/test_b0.py -v` — **11/11 PASS** (B0 remains intact).
  - **Review reports (all 3 rounds committed):**
    - R1 (Claude Opus, `3a5236c`, `Not ready` — 3 blockers + 9 should-fix): `docs/audits/g2_bailey_b1_r1_claude.md` (`f49439dd4b6539cacf7c740827314a1077ff4752448acd26bae463f7add468ff`)
    - R2 (Hermes Goldfish, `a4961d5c`, `LGTM with changes` — 0 blockers, 3 hardening items): `docs/audits/g2_bailey_b1_r2_hermes.md` (`08502da1978e401dfc131a2b618d78600b61e24754509038d849ad79f75de06e`)
    - R3 (Hermes Goldfish, `2068b8dc`, clean **`LGTM`**): `docs/audits/g2_bailey_b1_r3_hermes.md` (`373952d297c54696e493ecf1554e7f51732c802e06ec58c5a1fcd34c23571b73`)
  - **Notes for Royal chat inspection:**
    - **Confirm Round 1 item 5 (`stop`/`delete` `front.json` behavior):** On `create`/`start`, if `gatehouse-front.service` fails the stability poll, `inst` restores the prior `front.json` and recovers with `reset-failed` + `restart`. On `stop`/`delete`, per Claude R1 item 5, `inst` **keeps the reduced `front.json`** (rather than restoring the removed user's route to a freed port), retries `reset-failed` + `restart`, still stops/deletes the instance, and exits non-zero if `front` or any step failed. Confirm this refinement over the earlier `ANSWERS.md` wording.
    - **Pre-deploy / rehearsal caveats:** (1) `b1_build.sh rollback` while Bailey users exist is expected to fail-closed on `user@<uid>` starts (sets are gone with the restored `egress.nft`) and exit non-zero with warnings while still restoring `tailscaled`, stack, and Gatehouse; (2) verify pinned Quadlet handles spaces in unquoted `Volume=` lines (e.g. `User Avatars`) during B1/B3 rehearsal.
  - **Next:** B0 (`a9a70ea` / `e4fbb4c`) and B1 (`2068b8dc`) are both complete and clean on `bailey_initial_review`. Stopped and returning to Royalty for inspection and owner's go.

- **2026-12-30 (B0 complete — Claude D6 Round 4 code/hashes ready, reviewed commit `a9a70ea`):** Built and exported all three pinned Bailey OCI images on `aiserver` (`~/staging/amdserver-bailey-b0/`), seeded the 160-file curated library from the verified SillyTavern `1.20.2` archive, and completed 4 Claude Opus D6 review rounds (`docs/audits/g2_bailey_b0_r{1,2,3,4}_claude.md`; Round 4 confirmed zero blockers, code and all 7 hashes ready, no Round 5 needed after updating the rehearsal order below):
  - **Base & source pins (E-D8, Q1, Q6):**
    - `SillyTavern-1.20.2-built-node26.tar.gz`: SHA-256 `b0dbb9594e549987bd5fbdb8f4b78dc36a0f150a20770f77f657e727f5ded3c0`
    - `SovereignPersistanceMesh` tag `v0.6.0`: commit `6586fa94735f3649463eb731d346b53d6728919e` (`dev` stays out)
    - `docker.io/pgvector/pgvector:pg16`: digest `sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb`
    - `docker.io/library/python:3.13-slim`: digest `sha256:70729b46c69b4f1e97c4822c1af3df53a1476cf5ddc6c087c0c10bc3a5678c2f`
    - `docker.io/library/node:26-slim` (`v26.15.1`): digest `sha256:a266399daba0040fc86e4be2b4f076df939265fe7f924814e71542bba94f9c9c`
  - **Built images, pinned Image IDs, and staged OCI archive SHA-256s (`castle/bailey/b0/images.sha256`):**
    - `localhost/bailey-pgvector:pg16`: ID `5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596`, `bailey-pgvector-pg16.oci.tar` SHA-256 `b0224f69e6d477085fa4a7fec211bd2b402922a30104cfc9fdb1f573b9f9b615`
    - `localhost/bailey-spm:v0.6.0`: ID `7af3ab9d3fe9cf9318e578ed05188dc3c4bd012493bfb8946134f22ad5d0b640`, `bailey-spm-v0.6.0.oci.tar` SHA-256 `0e177e1afad289a8c88ecc300d3baed9691270338a2b564a41056e1f12f0712e`
    - `localhost/bailey-st:1.20.2`: ID `40705ad485787aa8862fcee44e09b0eb42f0b00f17b9d150846255f32c214841`, `bailey-st-1.20.2.oci.tar` SHA-256 `16c95b1e2669df6a67b7f163bf642fbfaca8c1cb9e02d099ad33eacf22616283`
  - **SHA-256 of B0 scripts, manifests, and tests (all verified with `sha256sum -c`):**
    - `castle/bailey/b0/Containerfile.st`: `c8e733544a933435d5d00fcfc14980376c36bad828cb1dfd529405ae253db6db`
    - `castle/bailey/b0/b0_build_images.sh`: `46016fedc5bd22bdd36ac69ccb1b60a99724d3a92ac84df2f2a126625d97d8d6`
    - `castle/bailey/b0/b0_seed_library.py`: `09c80b74c95980c17cb5f4df1a1d666b5abb0e1120aa3f4a5d5577f41671c8e9`
    - `castle/bailey/b0/b0_setup_host_stores.sh`: `231e11fc742f8fb21d68d581e43715df045699e2633d1376e2633aba620d6a2f`
    - `castle/bailey/b0/images.sha256`: `045e41abfa7368364419ed33e29cd5ca5e38857af8d3d05cf5712fa63da4743d`
    - `castle/bailey/b0/library_manifest.sha256` (160 files): `0e789d45cfaa50c6660ea740e4f0bbb05c8349e697883d24d617eeff919de1fc`
    - `castle/bailey/tests/test_b0.py`: `39b99ccde4ff3e13e79fd7d35fabaf793871648aae5e9c212779b96b40ec189f`
  - **Rehearsal & pre-deploy check note:** Confirmed on `aiserver` that `podman load` with `force_mask = "shared"` creates `overlay-images` (`0700`) / `images.json` (`0600`), and after `chmod -R a+rX,go-w` (`0755`/`0644`), a second rootless Podman store using `additionalimagestores` listed `localhost/bailey-st:1.20.2` (`40705ad485...`) and ran `id -u` (`10002`) + `node --version` (`v26.15.1`) with `--pull=never --network=none`. Pre-deploy root + SELinux-enforcing rehearsal (disposable Fedora VM preferred before the live deploy window): (1) run `apply`, `check`, then `rollback` (confirm zero leftover mounts and zero leftover local SELinux fcontexts); (2) run `apply` with `--st-archive` pointing at any wrong regular file so images load and the seeder rejects the hash (real partial install); (3) run `rollback` and confirm zero leftover mounts and local SELinux rules; (4) run `apply`, then `check`.
  - **Tests:** `python3 -I castle/bailey/tests/test_b0.py -v` — **11/11 PASS** (scratch paths + stub `podman`/`findmnt`/`umount`; zero host mutations).

- **2026-12-30 (rev 0.6 — Round 5 cap reached, returning to Royalty):** Completed 5 Claude Opus D6 review rounds on `BUILD_SPEC.md` (draft 0.6, reviewed commit **`8cea71b`**). Round 5 verdict: **`LGTM with changes`** (**zero blockers**; 3 small §5 wording should-fix items + 4 notes for B1 script review; stopping at the 5-round cap per `AGENTS.md` "Build-chat flow").
  - **Reviewed commit:** `8cea71b` (`BUILD_SPEC.md` 0.6 unchanged since `8cea71b`; tip commit adds only `docs/audits/g2_bailey_build_spec_r5_claude.md` and this `HANDOFF.md` summary).
  - **SHA-256 of reviewed files:**
    - `castle/bailey/BUILD_SPEC.md` (draft 0.6): `ed64888aa138f7d1ff6cf223bd6fc5994e69f88245e3591fbc150797980ccfbb`
    - `castle/bailey/allowlist_8444.json`: `ac2a3c95f519066261f89f7d97dda7575be2a68332644353c4fefaafee78fd15`
    - `castle/bailey/b0_st_1.20.2_audit.md`: `582a0c78291cf1035e44446d7a5855000cf460cf34ce40524509ae25173ce3be`
  - **Test command & result:** Programmatic diff of `castle/bailey/allowlist_8444.json` against `amdserver/e7/stfront_allowlist.json` (`python3 -I` JSON comparison): **PASS** (`non_get_exact` 53→50 removing `POST /api/users/{list,login,logout}`, `get_exact` 18→16 removing `/login` and `/login.html`, `get_prefixes` 13→13, 0 added). Also verified `v0.6.0:proxy/main.py` lines 231–240 (`SPM_UNIX_SOCKET` + `SPM_EVENT_LOG_NO_CREATE=1` startup gate) and `SillyTavern-1.20.2` `default/config.yaml` keys.
  - **Review reports (all 5 rounds committed):**
    - R1 (0.2, LGTM with changes): `docs/audits/g2_bailey_build_spec_0.2_review_claude.md` (`6887b4c21259be2ee7cdfdecb5acd1747babe591dc984200093fd465d205167c`)
    - R2 (0.3, Not ready): `docs/audits/g2_bailey_build_spec_r2_claude.md` (`3cf2bafe0b0082c26f75ff0feb10be22adb8cffe6ba44d434c0d8f895cb19dce`)
    - R3 (0.4, LGTM with changes): `docs/audits/g2_bailey_build_spec_r3_claude.md` (`d5d887bdefd73e25c3a22ce79922c4ad3d05a0f74c9e9275e1689afcd4dac90f`)
    - R4 (0.5, LGTM with changes): `docs/audits/g2_bailey_build_spec_r4_claude.md` (`a842f04e9631085aab5e451be17ae3e575476efa96fee4a090a7b73687434173`)
    - R5 (0.6, LGTM with changes, 0 blockers): `docs/audits/g2_bailey_build_spec_r5_claude.md` (`cfe3e4bb8eb99571c53f6d29f8feff3363a0dd282912ec438b1b9a1ad66aa328`)
  - **Open Round 5 findings (0 blockers; 3 small §5 wording should-fix items + 4 B1 notes):**
    1. `stop` should accept only `active` and `stopped` rows (refusing `creating`/`deleting`), and `start` should also verify the `user@<uid>.service.d/bailey.conf` drop-in exists.
    2. `start` rollback on failure should also reset `state: "stopped"` and regenerate `front.json`; `start` on a healthy `active` instance should change nothing.
    3. Retried `delete` UID-reuse guard: before any step using `uid`, verify `uid` belongs to `bu-<8>` or no account (else skip); `create` refuses a `uid` already in another row; do journal cleanup before `userdel`.
    - Notes 4–7 for B1 `inst` implementation: verify `gatehouse-front` `is-active` after `try-restart` and restore prior `front.json` on failure; don't let a `front` failure block `stop`/`delete` from stopping the instance; write `instances.json` atomically and refuse unparseable JSON; `inst check` compares `active` rows against `front.json` and both nft sets.
  - **Flag for Royal chat (Plan & Answers updates):** `docs/plans/drafts/13_plan_E7b_G2_bailey.md` §3 (5-container topology with `bailey-relay`) and §4 line 179 (`IPAddressAllow=localhost` + `IPAddressDeny=any`), plus noting that `TasksMax=1152` and `CPUQuota=200%` supersede `TasksMax=1024` and `CPUWeight=20` in `ANSWERS.md`.
  - **Next:** Waiting for Royalty's inspection of `BUILD_SPEC.md` 0.6 and the 3 open Round 5 §5 wording items (and confirmation whether to fold those 3 into 0.7 or straight into B1's `inst` implementation). B0 is cleared to run on `aiserver` on user go.

- **2026-12-30 (rev 0.6 — Round 5 Claude D6 verification):** Addressed all 8 items from Round 4 (`docs/audits/g2_bailey_build_spec_r4_claude.md`, LGTM with changes — 0 blockers, 2 should-fix & 6 notes) in `BUILD_SPEC.md` **draft 0.6**:
  - `create` guard exits before modifying anything if any row/account/home already exists; automatic cleanup runs only if this invocation wrote `creating`; stuck `creating` rows are cleared only by explicit `inst delete`.
  - `delete` sets `state: "deleting"` first (removing from `front.json`), removes `/var/lib/bailey/users/bu-<8>` **before** `userdel`, and removes the `instances.json` row **last**; `inst check [<u_id>]` scans whole host for orphan `bu-*` accounts/homes and stuck `creating`/`deleting` rows.
  - Exclusive root lock `/run/bailey-inst.lock` on all mutating commands (`create`, `start`, `stop`, `delete`, unlocked internal helper for `create` cleanup); `start` refuses `creating`/`deleting` and rolls back linger on failure; `front.json` generated from `active` rows only (regenerated on `stop`/`start`); relay flushes on normal proxy EOF, aborts on client disconnect/error, closes connection 33+ immediately; quoted `Environment="POSTGRES_INITDB_ARGS=..."`.
  - **Flag for Royal chat (Plan doc updates, R2 Note 12 / R3 Note 7):** `docs/plans/drafts/13_plan_E7b_G2_bailey.md` §3 (5-container topology with `bailey-relay`) and §4 line 179 (`IPAddressAllow=localhost` + `IPAddressDeny=any`) need updating when Royalty inspects.
  - **SHA-256 hashes (draft 0.6):**
    - `castle/bailey/BUILD_SPEC.md`: `ed64888aa138f7d1ff6cf223bd6fc5994e69f88245e3591fbc150797980ccfbb`
    - `castle/bailey/allowlist_8444.json` (unchanged): `ac2a3c95f519066261f89f7d97dda7575be2a68332644353c4fefaafee78fd15`
    - `castle/bailey/b0_st_1.20.2_audit.md` (unchanged): `582a0c78291cf1035e44446d7a5855000cf460cf34ce40524509ae25173ce3be`
  - **Review reports:** `docs/audits/g2_bailey_build_spec_0.2_review_claude.md` (R1), `docs/audits/g2_bailey_build_spec_r2_claude.md` (R2), `docs/audits/g2_bailey_build_spec_r3_claude.md` (R3), `docs/audits/g2_bailey_build_spec_r4_claude.md` (R4). Running Round 5 fresh `claude-goldfish` for clean LGTM.

- **2026-12-30 (rev 0.5 — Round 4 Claude D6 verification):** Completed Claude Opus D6 Round 2 (`docs/audits/g2_bailey_build_spec_r2_claude.md`, Not ready — 1 blocker on SPM `v0.6.0` `SPM_PROFILE=tester` requiring `SPM_UNIX_SOCKET` & `SPM_EVENT_LOG_NO_CREATE=1`, plus 6 should-fix & 5 notes) and Round 3 (`docs/audits/g2_bailey_build_spec_r3_claude.md`, LGTM with changes — 0 blockers, 2 should-fix & 5 notes). Addressed all Round 2 and Round 3 items in `BUILD_SPEC.md` **draft 0.5**:
  - 5-container topology keeping SPM `v0.6.0` strictly unmodified (`bailey-proxy` on UDS + `SPM_EVENT_LOG_NO_CREATE=1` with pre-created `events.jsonl`, plus minimal 64 MB `bailey-relay.container` with `HealthCmd=none`, per-client UDS conn, `drain()` + `MAX_CONNS=32`, prompt peer close, zero traffic logs).
  - `CPUQuota=200%` (Ryzen 9 3950X 32 threads), `TasksMax=1152` (128-PID overhead headroom), one-off ST `settings.json` seed container, `postgres-init-role.sh` mode `0755`, `systemd-run --user --machine=bu-<8>@ --wait --pipe` for all per-user Podman commands, blocking `systemctl start user@<uid>.service` after `enable-linger`.
  - `ContainerName=bailey-postgres` with `podman exec bailey-postgres` readiness checks (`postmaster.pid` == `1` + `pg_isready -h /var/run/postgresql -U postgres`, 60 s timeout aborts), `state: creating|active|stopped` in `instances.json` with automatic `delete` cleanup on failed `create`, orphan `bu-*` detection in `inst check`, and `egress-rules` restart lists starting only `state == "active"` rows.
  - **Flag for Royal chat (Plan doc updates, R2 Note 12 / R3 Note 7):** `docs/plans/drafts/13_plan_E7b_G2_bailey.md` §3 (still 4 containers; 0.5 adds `bailey-relay`) and §4 line 179 (still says `IPAddressDeny=` doesn't fit; 0.5 pairs `IPAddressAllow=localhost` + `IPAddressDeny=any`) need updating when Royalty inspects.
  - **SHA-256 hashes (draft 0.5):**
    - `castle/bailey/BUILD_SPEC.md`: `1f73758e6541c518b0d7323cadf57f8fd8cc4e7d56743ffaf5dec56a4c747a95`
    - `castle/bailey/allowlist_8444.json` (unchanged): `ac2a3c95f519066261f89f7d97dda7575be2a68332644353c4fefaafee78fd15`
    - `castle/bailey/b0_st_1.20.2_audit.md` (unchanged): `582a0c78291cf1035e44446d7a5855000cf460cf34ce40524509ae25173ce3be`
  - **Review reports:** `docs/audits/g2_bailey_build_spec_0.2_review_claude.md` (R1), `docs/audits/g2_bailey_build_spec_r2_claude.md` (R2), `docs/audits/g2_bailey_build_spec_r3_claude.md` (R3). Running Round 4 fresh `claude-goldfish` for clean LGTM.

- **2026-12-30 (rev 0.3 — ready for Claude re-check):** Merged `main` (`2c6cb77`) and addressed all 14 findings from Claude's D6 review (`docs/audits/g2_bailey_build_spec_0.2_review_claude.md`, LGTM with changes) and `castle/bailey/ANSWERS.md` in `BUILD_SPEC.md` (draft 0.3):
  - Blocking 1–4: `useradd -K SUB_UID_COUNT=0 -K SUB_GID_COUNT=0` + base `1000000000` + overlap refusal & `/etc/sub{u,g}id` check; `p_sp` not published in G2 (reserved in `instances.json` only); Postgres unit carries `gst-tester-postgres.container`'s `Exec`/`Environment` verbatim + `LogDriver=none` + `postgres-init-role.sh` v0.6.0 SHA-256 `27c3f32ffe3eb098246d43117a1a969a744815f6457ae9bad14bf5aff0381e94`; engine & proxy written as explicit tester-unit ± delta with `Requires=`/`After=`, all env/tmpfs lines, and explicit `spm init` oneshot (`pg_spm` only).
  - Should-fix 5–10 & Notes 11–14: `nft -c -f` candidate validation before renaming `egress.bailey.nft` + Bucket P list; all SillyTavern `st-config.yaml` keys verified against 1.20.2 `default/config.yaml` + seeded `settings.json` + ST→proxy auth + `ReadOnlyTmpfs=false`; loopback drop on `18001-18099, 19001-19099` for `meta skuid != "gh-front"`; `IPAddressAllow=localhost`/`IPAddressDeny=any`, `--no-map-gw`, `inst start` set check; `OOMScoreAdjust=500`, `CPUWeight=20`, free-space numbers; `LogDriver=none` on ST, user journal cleanup on `inst delete`, numbers/hashes-only B3/B4 output; SELinux `/home` equivalence on `/var/lib/bailey/users`, non-duplicated `gh-front` drop, full `egress-rules` restart scope, stdin secrets & rotation note.
  - **Committed on branch `bailey_initial_review` — SHA-256 hashes:**
    - `castle/bailey/BUILD_SPEC.md`: `a5a541b3f15982e7e838bf7b725de06d952505363d90c2c52d0edb2bf670bbdd`
    - `castle/bailey/allowlist_8444.json` (unchanged): `ac2a3c95f519066261f89f7d97dda7575be2a68332644353c4fefaafee78fd15`
    - `castle/bailey/b0_st_1.20.2_audit.md` (unchanged): `582a0c78291cf1035e44446d7a5855000cf460cf34ce40524509ae25173ce3be`
  - **Next:** Stopped for the Royal chat's short re-check of `BUILD_SPEC.md` 0.3 before writing B1 scripts. Ready to start B0 on `aiserver` (images, image store, library seed) on user go.

- **2026-12-30 (rev 0.2 — ready for Claude review):** Merged `main` (`528122c`) and folded all Royal chat answers to `Q1`–`Q8` from `castle/bailey/ANSWERS.md` into `BUILD_SPEC.md` (draft 0.2), including the two owner decisions (`SPM_MAX_TOKENS_CAP=1024`, `MAX_INSTANCES=4`), SPM `v0.6.0` (`6586fa94735f`), digest-pinned `node:26-slim`, `postgres-init-role.sh` from `v0.6.0`, reserved `p_sp` kept out of `front_ports`/`spm_upstreams` until G3, `egress.nft.patch` + `egress.bailey.nft` (no duplicate `egress.nft`), stock library seed, and single rule-level `bailey_uids` drop counter.
  - **Committed on branch `bailey_initial_review` — SHA-256 hashes:**
    - `castle/bailey/BUILD_SPEC.md`: `e1efc98186aeed515e6e4c51ecf38bce02381fcbe3720370f31cdbe98ec218b3`
    - `castle/bailey/allowlist_8444.json`: `ac2a3c95f519066261f89f7d97dda7575be2a68332644353c4fefaafee78fd15`
    - `castle/bailey/b0_st_1.20.2_audit.md`: `582a0c78291cf1035e44446d7a5855000cf460cf34ce40524509ae25173ce3be`
  - **Next:** Stopped for the Royal chat's Claude review of `BUILD_SPEC.md` and `allowlist_8444.json` before writing the B0 and B1 scripts.

- **2026-12-30:** Initial documentation review completed with Gemini Carbon (`13_plan_E7b_G2_bailey.md` 0.4, `castle_layers.md`, `S10_instance_lifecycle.md`, E7a/E8/G1 refs, `gatehouse/CONTRACT.md`, `front_main.py`/`front_server.py`, and SPM `Containerfile` + Quadlets).
  - **Delivered under `castle/bailey/` (ready for review, nothing deployed or built as images yet):**
    - `b0_st_1.20.2_audit.md`: B0 route and `USER_DIRECTORY_TEMPLATE` re-audit comparing staged SillyTavern `1.20.1` (`a32d30dc…`) vs `1.20.2` (`b0dbb959…`, tag `ee4bd4fd7bca`). Result: **0 route changes**, **0 template folder changes** (23 RO + 7 RW + `_uploads` RO unchanged).
    - `allowlist_8444.json`: Gatehouse 8444 allowlist (`stfront_allowlist.json` minus the 5 ST account routes; `GET /api/users/me` retained because ST 1.20.2 frontend calls it even with `enableUserAccounts: false`).
    - `BUILD_SPEC.md`: Draft build specification resolving Plan §8 open items (rootless `pasta` `--host-lo-to-ns-lo`/`--ipv4-only`/`--map-guest-addr,none`, unsetting `SPM_UNIX_SOCKET`, rootless UID mapping for `:z` socket dirs, `force_mask = "shared"` + `fuse-overlayfs` image store, `ExecStartPre=+` with `nft -nn`, `egress.bailey.nft` placement, and ST 1.20.2 `ReadOnly=true` + `0755`/`0644` curated library modes).
  - **Next:** Waiting on answers to `Q1`–`Q8` below before finalizing B0 image build scripts (`b0_build_images.sh`, `b0_setup_host_stores.sh`) and B1 scripts (`inst`, Quadlet templates, `egress.nft` change).

## Questions for the royal chat

*(Antigravity: numbered, dated.)*

- **Q9 (2026-12-30, G3 — owner decision — second user's SPM key vs. Forebuilding F1):** Deploying G3 for the owner's own instance can safely run before Forebuilding F1 (only one active SPM). For a second user's key, should we **wait for Forebuilding F1** (S12 fair scheduling, recommended) so two SPMs share the single `--parallel 1` GPU slot fairly, or allow a second user's key under first-come-first-served (`SPM_MAX_TOKENS_CAP=1024`) for a named trial period?
- **Q10 (2026-12-30, G3/G4 — owner decision — household token & bulk-import limits):** Should migrated household instances keep `SPM_MAX_TOKENS_CAP=1024` and `SPM_BULK_IMPORT_MAX_PER_HOUR=3` (same as trial users), or should we support a separate household token cap and/or temporary bulk-import headroom during the owner-supervised G4 migration window?
- **Q11 (2026-12-30, G4 — owner decision — v0.1 shared SPM database retention):** After closing port `8000`, should the stopped v0.1 shared SPM Postgres database stay unread on disk as a cold rollback archive (exporting nothing into Bailey, per S11) until the owner deletes it after a named soak period (recommended: 14–30 days), or remain running read-only?
- **Q12 (2026-12-30, G4 — owner decision — order of Forebuilding F2 vs. closing 8000):** Should Forebuilding **F2** (inner gatehouse firewall rule, S12-R16) land **immediately after** G4 closes port `8000` and retires the shared `spm` account (recommended — avoids migrating the doomed v0.1 `spm` account through F1 only to decommission it), or land before G4 (requiring v0.1 `spm` to move behind F1 first)?

- **Q1 (2026-12-30, B0 — blocker — SPM commit & SillyTavern base image):** In `../SillyTavern/SovereignPersistanceMesh`, `main` / tag `v0.6.0` is `6586fa94735f3649463eb731d346b53d6728919e` (matching live AMDServer E7a and `st_stage.sh`), whereas local `dev` `HEAD` is `988e703`. Should B0 build the SPM image (from `git archive`) and `SPM-Chat-ID` strictly from `v0.6.0` (`6586fa94735f`)? Also, for the SillyTavern 1.20.2 image (plan §8 item 1), do you prefer digest-pinned `docker.io/library/node:26-slim@sha256:...` (immutable single digest matching `python:3.13-slim` and `pgvector:pg16`, with `npm`/`npx`/`corepack` removed and `USER 10002:10002`) over `fedora-minimal` + `microdnf install nodejs26`?
- **Q2 (2026-12-30, B1 — blocker — reading `config/postgres-init-role.sh`):** This hand-off limits SPM repo reads to `config/quadlet/*.container` and `config/Containerfile`, and `gst-tester-postgres.container` mounts `/etc/spm/postgres-init-role.sh` to create the `spm_tester` role and `pgvector` extension before `python -m spm init --existing --yes --no-setup`. May we read and package `config/postgres-init-role.sh` from the SPM repo into `castle/bailey/`?
- **Q3 (2026-12-30, B1 — blocker — SPM tester runtime settings vs. live 26B/262k model):** `gst-tester-spm.container` sets `SPM_MAX_TOKENS_CAP=1024` and omits `SPM_CONTEXT_WINDOW_OVERRIDE`, `EMBEDDING_PROVIDER`, and `EMBEDDING_MODEL`, whereas live AMDServer (`p3_spm.sh`) uses `SPM_DEFAULT_MODEL=gstories-chat`, `SPM_CONTEXT_WINDOW_OVERRIDE=262144`, `SPM_MAX_TOKENS_CAP=4096`, `EMBEDDING_PROVIDER=openai_compat`, `EMBEDDING_MODEL=Qwen3-Embedding-0.6B`, and `SPM_SHADOW_ENABLED=false`. Confirm we should use those live AMDServer model/embedding values alongside `SPM_PROFILE=tester`, `LogDriver=none`, `SPM_LOG_CONSOLE=0`, `SPM_CONTENT_LOG_LEVEL=WARNING`, and per-instance `SPM_EVENT_LOG_PATH=/app/logs/events.jsonl` inside the user's `spm_logs` volume?
- **Q4 (2026-12-30, B1 — blocker — G2 vs. G3 handling of `p_sp`, `front_ports`, and `spm_upstreams`):** `inst create` allocates both `p_st` (`18001–18099`) and `p_sp` (`19001–19099`). In G2 (while port `8445` is still closed in `firewalld` and `"spm"` is not granted in `whitelist.json`), should `inst create` keep `spm_upstreams: {}` in `front.json` and omit `p_sp` from `front_ports` until G3, or populate both now so G3 needs zero changes to `inst` or existing instances?
- **Q5 (2026-12-30, B1 — blocker — where `egress.nft` lives while G1 is pending):** This hand-off requires building strictly under `castle/bailey/`, and `amdserver/e8/h1/egress.nft` does not yet carry G1 D2's `gh-home`/`gh-front`/`gh-watcher` lines. Should B1 deliver the full candidate `egress.nft` under `castle/bailey/` (ready to merge G1's D2 lines once G1 lands, placing `gh-front` `@front_ports` immediately above `meta skuid "gh-front" counter drop` so Gatehouse's `check-egress.sh` keeps passing, and `include "/etc/nftables/egress.bailey.nft"` after the closing `}` of `table inet egress`)?
- **Q6 (2026-12-30, B0/B2 — clarification — initial curated library contents):** Should B0's `/var/lib/bailey/library` setup script seed SillyTavern 1.20.2's stock non-card defaults (themes, backgrounds, presets + `sysprompt/.migrated`) plus stock `default_Seraphina.png` (so B3/B4 have a clean stock card without touching live 7a user data), leaving existing 7a cards/worlds to B2's adapted `st_add_content.sh` (or blind-copied by hash on owner request)?
- **Q7 (2026-12-30, B1 — clarification — `inst` limits & log path):** Confirm defaults for `inst`: `MAX_INSTANCES=10` (S10 §7), `--memory=2g --memory-swap=2g` + `PidsLimit=256` per container, aggregate `MemoryMax=8G` + `TasksMax=1024` on `user@<uid>.service.d`, enumerated lifecycle log at `/var/log/bailey/inst.jsonl` (`root:root 0600`), and per-instance disk quota deferred alongside per-instance storage encryption (`S11-R7`) in the alpha?
- **Q8 (2026-12-30, B1/B5 — clarification — optional per-user drop counter & `watcher.json`):** Plan §4 notes an optional dynamic per-user drop-counter set updated only in the drop rule. Would you like us to include a `bailey_drops` dynamic counter set in B1, or keep only the single rule-level `meta skuid @bailey_uids counter drop`? Also, should B1/B2 leave Gatehouse's `/etc/gatehouse/watcher.json` untouched (tracking `/etc/nftables/egress.bailey.nft` only in H2 bucket P per B5)?

## Answers and review results

*(Royal chat: by question number, dated.)*

- **2026-12-30:** Plan 0.4 reviewed by Gemini in two rounds (`docs/audits/g2_bailey_0.{2,3}_review_gemini.md`):
  round 1 Not ready, round 2 LGTM with changes, applied. The owner's decisions are in plan section 7.
