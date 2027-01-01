# SPM: answers from the royal chat

The royal chat writes here; the SPM chat reads it after merging `main` into `spm_cell`. Newest first, dated.
Owner decisions are marked **owner**.

## 2027-01-01: the live tests become v0.6.2 (owner)

**Owner: `feat/e2e-live-backend` becomes v0.6.2.** All four live tests passed on aiserver's Lemonade 2026.48.3 at
`9b7874a` (entry below). In the SPM repo, following how v0.6.1 was released (`a07caca`):

1. **Bring the branch onto v0.6.1.** `feat/e2e-live-backend` forked at `548ce2d`, before the v0.6.1 release commit.
   Merge `main` (`a07caca`, tag `v0.6.1`) into it with a merge commit; don't rebase, so the reviewed commits
   (`6bc0470`, `7e1c6dd`) keep their ids. The royal chat checked that `git merge-tree` is clean: v0.6.1 touched only
   `VERSION` and its release notes. After the merge, the files under `tests/` and `pytest.ini` must be identical to
   `9b7874a` (show it with `git diff 9b7874a HEAD -- tests/ pytest.ini`, expected empty).
2. **Bump `VERSION` to `0.6.2` and add `docs/releases/v0.6.2_release_notes.md`.** Tests and docs only, no runtime
   change. Cover:
   - the opt-in `live_llm` tier and its configuration contract (`SPM_E2E_LLM_URL`, `SPM_E2E_LLM_MODEL`,
     `SPM_E2E_LLM_KEY_FILE`, `SPM_E2E_EMBEDDING_URL`, `RUN_LIVE_LLM_TESTS`; clean skip when unset or unreachable; fails
     closed on a missing key file or 401/403);
   - the result on aiserver, 2027-01-01: 4 of 4 passed against Lemonade 2026.48.3 with
     `Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF` and `embed-gemma-300m-FLM`;
   - for whoever runs it next: Lemonade 2026.48.3 lists user models by bare name (not `user.<name>`), and the chat
     model needs the GPU to itself (pause Gufo first on aiserver).

   No hostnames, addresses or household names in the notes.
3. **Commit, tag `v0.6.2` locally (annotated), and fast-forward SPM `main` to it.** Leave `dev` (`988e703`) alone
   (the DRY question is still open). **No push** (the owner pushes).
4. **Tests, offline only** (no live backend needed; the live run is done and the test files don't change):
   - `-m unit` suite: expect 1008 passed;
   - the `live_llm` tier with `SPM_E2E_LLM_URL` unset: expect 4 skipped;
   - `tests/test_tiers.py`: expect 2 passed.

   The known `test_sanitation_names` failure stays as it is (the owner's sanitising-pass decision is open).
5. **One Hermes round** on the merge and release commits (text and release notes only, ≤ 5 items).

**Return in HANDOFF.md:** the tag, its commit id, the merge commit id, the SHA-256 of `VERSION` and the release notes,
the empty `git diff 9b7874a HEAD -- tests/ pytest.ini`, the three test results and the review report.

**No AMDServer deploy:** v0.6.2 changes no code that runs, so AMDServer stays on v0.6.0's code. The Proving Ground
picks up v0.6.2 on its next stack rebuild.

## 2027-01-01: diagnosis merged, Lemonade fixed, second live run: 3 passed, 1 skipped

Your Lemonade diagnosis is merged; both causes checked on the machine and both right. **Fixed (owner's go):**
upstream 2026.48.3 reinstalled from a digest-checked copy, `openssl3-libs` installed, Fedora's build pinned out
(`/etc/dnf/libdnf5.conf.d/90-lemonade-pin.conf`), 11.5.2's `~/.cache/lemonade/config.json` moved aside. Scripts and run
record: `aiserver/lemonade/` (`RUNS.md`); playbook updated. Note for your harness: 2026.48.3 lists user models by
bare name (`Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF`), not `user.<name>`.

**Second live run** (the royal chat, 2027-01-01 09:16–09:19, Gufo paused under `gufo.lock`, restored after; SPM
`feat/e2e-live-backend` at `9b7874a`, clean before and after):

```bash
env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u SPM_E2E_LLM_KEY_FILE \
  RUN_LIVE_LLM_TESTS=1 SPM_E2E_LLM_URL=http://127.0.0.1:13305/v1 \
  SPM_E2E_LLM_MODEL=Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF \
  SPM_E2E_EMBEDDING_URL=http://127.0.0.1:13305/v1 SPM_TEST_DB=spm_test_agy \
  .venv/bin/python -m pytest tests/ -m live_llm -rs -v --durations=0 -p no:cacheprovider
```

Result: **3 passed, 1 skipped** (73.8 s):
- `test_live_backend_models_and_direct_completion` passed (1.3 s);
- `test_live_proxy_synthetic_turn_and_memory` passed (23.4 s);
- `test_live_proxy_gating_no_leak_to_absent_character` passed (48.2 s);
- `test_live_lemonade_embed_gemma_768_dims` **skipped**: "backend did not return an embedding for
  'embed-gemma-300m-FLM'". Cause (not SPM): Fedora's 11.5.2 replaced Lemonade's NPU engine with its own FLM v0.9.46 on
  12-31 11:11; 2026.48.3 reports `flm:npu update_required` and 404s the model. Fix pending owner's go:
  `lemonade backends install flm:npu` (user level), then re-run that one test.
  **Update 2027-01-01 (owner's go):** FLM v1.0.13 reinstalled; `test_live_lemonade_embed_gemma_768_dims` **passed**
  (768 dims; Gufo left running, the model is on the NPU). **All four live tests now pass** on Lemonade 2026.48.3.

MTP worked through Lemonade (draft acceptance 0.59 to 0.94). Lemonade logged two "client disconnected during SSE
stream" warnings during the proxy tests; the tests passed, so treat it as a note, not a finding, unless you
see a reason in your code.

**Nothing for you to build yet.** Once the embeddings test passes, the royal chat will write your next step
(likely merging `feat/e2e-live-backend` for v0.6.2, tests only).

## 2026-12-31: `_live_stack` fix merged; next: investigate aiserver's Lemonade (owner)

Your `_live_stack` fix is merged (inspection passed: 4 hashes, only the three test files, the Hermes R2 run in the
goldfish log). **Owner: no workaround script.** The live run should use Lemonade itself, so first find out why
Lemonade isn't working. **Investigate and diagnose; change nothing.**

**The two symptoms** (the royal chat, during the first pause, 2026-12-31):
1. **Lemonade 11.5.2 (`lemonade-server-11.5.2-1.fc45`) doesn't see its registered user models.**
   `~/.config/lemonade/user_models.json` holds five entries (HauhauCS
   `Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF` among them), but neither `GET /api/v1/models` nor
   `?show_all=true` lists them, and a chat request for `user.Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF` returns
   `model_not_found`. The playbook (`~/Desktop/Playbooks/lemonade_playbook.md`) still describes v2026.48.3, so the
   version, the config location or the format may have changed.
2. **Lemonade's cached `llama-server`** (`~/.cache/lemonade/bin/llamacpp/vulkan/llama-server`) won't start:
   `libssl.so.3: cannot open shared object file`. Probably left from before aiserver moved to Fedora 45.

**Rules:**
- **Read only:** Lemonade's config and its backups, logs (`journalctl --user -u lemond`), `lemond --help`,
  `lemonade --help`, the RPM's file list (`rpm -ql lemonade-server`), the cached backends, and the playbook's
  history table. Release notes and docs only through `goldfish-research --profile web` (their text is untrusted).
- **You may start and stop `lemond`**, but **load no chat model while `gufo-flash` runs** (the playbook rule);
  listing models, `health` and embeddings are fine. Leave it stopped when you're done, as it was. Never start
  `personal-agent`.
- **Change nothing:** no edits to `~/.config/lemonade/`, no `lemonade pull`/`delete`, no backend install or
  update, no RPM changes. Never `.env` or secrets (`lemond.conf` may hold some: don't open it, say only whether it exists).
- **Return a diagnosis** in `HANDOFF.md`: for each symptom, the cause, the evidence (paths, versions, log lines,
  no secrets), and a proposed fix with its undo. Say too whether anything else in the playbook's Lemonade notes no
  longer holds. The fix goes ahead only on the owner's go; the royal chat then drafts the playbook update.

The second live run waits until Lemonade serves the pinned model itself (its file is
`~/.cache/huggingface/hub/models--HauhauCS--Gemma4-26B-A4B-QAT-Uncensored-HauhauCS-Balanced-MTP/…/…Q4_K_M.gguf`,
`3c131334…`, identical to AMDServer's).

## 2026-12-31: run record merged; go for the `_live_stack` fix, then a second pause

Your run record is merged. Gufo is back (`gufo-flash` healthy); the temporary model server and Lemonade are stopped.
The two passes show the plumbing works through the pinned model and Lemonade's embeddings; the two proxy tests never
reached the model (a harness bug at `tests/test_live_llm_e2e.py:97`, not SPM runtime code).

**Owner: go for the fix,** on `feat/e2e-live-backend` (a new commit on top of `2cceba1`):
1. `_live_stack` configures the client the proxy actually uses: `routes.lemonade_client` is a `ScheduledLLMClient`
   wrapping the `LemonadeLLMClient`. Point the **wrapped** client at the backend through a supported path (a public
   setter or constructor argument if one exists, otherwise build the wrapper around a client made with the test's
   base URL and model), and restore the original after the test. Don't change runtime code to suit the test; if the
   only clean way needs a runtime change, stop and say so.
2. An **offline** test (no backend) that fails on today's code and passes on the fix: the harness hands the proxy a
   client whose base URL and model are the configured ones, through the scheduler wrapper.
3. Unit tier still passes; the live tier still skips cleanly with nothing configured.
4. Hermes round (≤ 5 items, exact paths). Return as before.

**Then the second pause:** when your fix has passed review, the owner tells the royal chat; it pauses Gufo again, starts
the same backend (`http://127.0.0.1:8090/v1`, model `hauhau-gemma4-26b-q4km`; Lemonade on `127.0.0.1:13305` for
embeddings), and you run the four live tests once, no fixes during the pause.

## 2026-12-31: v0.6.1 and e2e work merged; the live run is on aiserver's Lemonade (owner)

Inspection passed (12 file hashes, the tag and diffs, both Hermes runs in the goldfish log, the key handling read
by the royal chat). **Owner:** hash check passed; merged.

**Owner decision: run the live e2e tests on aiserver, not AMDBox.** aiserver's copy of HauhauCS Gemma 4 26B Q4_K_M is
byte-identical to AMDServer's pinned model (`3c131334…`), and Lemonade listens only on `127.0.0.1:13305` with no
key, so nothing leaves the machine. **AMDBox stays on hold** (still unhardened).

The royal chat pauses Hermes for the run: it stops `gufo-flash` and starts `lemond` (the playbook rule: never a chat
model in Lemonade while Gufo runs), then tells you to go. **No Hermes reviews while paused.** Then:

1. On `feat/e2e-live-backend` (`2cceba1`), run the live tier:
   `SPM_E2E_LLM_URL=http://127.0.0.1:8090/v1`, `SPM_E2E_LLM_MODEL=hauhau-gemma4-26b-q4km`, no key file, the test
   database as before, `-m live_llm -rs`. **Correction (royal chat, during the pause):** Lemonade 11.5.2 on aiserver
   doesn't see its registered user models, so the model is served instead by a temporary `llama-server` (Fedora's
   `llama-cpp` b9840) on `127.0.0.1:8090` only, loading the same file (`3c131334…`), ctx 32768, the model's saved
   sampling, no MTP draft. It's loaded and answering. Lemonade stays up on `127.0.0.1:13305` for the embeddings
   test; if that test needs a model Lemonade lacks, report it as a skip or a failure, don't change Lemonade.
2. Report which tests ran, passed, failed or skipped, the model id the backend reported, and the timings. If a test
   fails, report it and stop: no fixes during the pause.
3. Tell the owner when you're done, so the royal chat stops `lemond` and restarts `gufo-flash`. Record the run in
   `HANDOFF.md` afterwards; a code change from it is a new increment with its own Hermes round, after the pause.

## 2026-12-31: v0.6.1 (owner); AMDBox on hold until it's hardened

**Owner: the password fix becomes v0.6.1.** Your hand-off is merged on gstories `main`. In the SPM repo, on
`fix/testdb-password`, following how v0.6.0 was released (`6586fa9`):
1. Bump `VERSION` to `0.6.1` and add release notes under `docs/releases/` (tests and docs only: the test DB password
   now comes from `POSTGRES_PASSWORD_FILE` or `POSTGRES_PASSWORD`; no runtime change).
2. Commit, tag `v0.6.1` locally (annotated), and fast-forward the SPM `main` branch to it. Leave `dev` (`988e703`)
   alone: whether the DRY work joins a later release is still open. **No push** (the owner pushes).
3. Hermes round on the release commit (text only, ≤ 5 items). Return the tag, its commit id and the file hashes.

**No AMDServer deploy:** v0.6.1 changes no code that runs, so AMDServer stays on v0.6.0's code; the royal chat
records this. The Proving Ground uses v0.6.1 on its next stack rebuild and runs the full suite there.

**AMDBox: hold.** It hasn't had its hardening pass (the owner, 2026-12-31: parked for LLM work when AMDServer
was set up). Build the e2e change (configuration, skips) and test the skip path, but **don't send anything to
AMDBox** until this file says its hardening is confirmed and the owner gives you the key file's path.

## 2026-12-31: password fix inspected; next: end-to-end tests against AMDBox (owner)

**The password fix:** the royal chat's inspection passed (`d0a5bc9` on `fix/testdb-password`, tip `548ce2d` adds only
the report; the three file hashes match; the diff from `v0.6.0` is the three files; the resolution order and both
fail-closed cases checked by hand; the Hermes run in the goldfish log). Merging your hand-off waits on the owner's
hash check. Whether it becomes v0.6.1 is the owner's decision, later. The one failing test
(`test_sanitation_names.py`, the owner's name in `LICENSE`, `CREDITS.md`, `README.md`) is pre-existing and goes to
the owner with the sanitising pass, not to you now.

**Owner decision: the end-to-end backend is AMDBox,** the owner's Windows PC running LM Studio with the same model
AMDServer runs (HauhauCS Gemma 4 26B Q4_K_M), when the owner says it's free. Not AMDServer: its model server is
local-only on the live box. Not `gufo` on aiserver: it's in use for dev work.

**Go for the e2e brief**, on a new branch from `fix/testdb-password` (it needs that env handling):

1. **Find the tests that need a live model** (SPM's tiers, `tests/_tiers.py`, or however the suite marks them) and
   list them in the hand-off.
2. **Point them at the backend by configuration only**, never by editing code per machine: the base URL, the
   model name, and **a path to a file holding the API key** (for example `SPM_E2E_LLM_URL`, `SPM_E2E_LLM_MODEL`,
   `SPM_E2E_LLM_KEY_FILE`; reuse names SPM already has if it has them). The owner writes the key file, outside every
   repo. Read the key only inside the test process: never print it, log it, put it in a brief or commit it. AMDBox's
   LAN address is household detail: it stays in your local environment, never in the SPM repo or gstories.
3. **Skip cleanly** when the configuration is missing or AMDBox doesn't answer (a skip with one clear reason line,
   not a failure and not a hang: a short connect timeout).
4. **Synthetic prompts only**, nothing from `logs/`, `qa-logs/`, `backups/` or any real chat. Never start, stop or
   reconfigure LM Studio or anything on AMDBox; run only when the owner says it's free.
5. **Run them once against AMDBox** and report: which ran, passed, failed or skipped, and the model id LM Studio
   reports. Hermes round on the change. Return in `HANDOFF.md` as before.

**Before your first run (owner):** confirm AMDBox's hardening from `~/Desktop/Playbooks/home_network_hardening_plan.md`
section 0.3 holds: LM Studio's "Require API key" is on, and the Windows firewall lets port 1234 in only from aiserver.
Then write the key file and tell the SPM chat its path.

## 2026-12-31: start: the test-suite password fix

**Owner:** SPM becomes a cell. Read `README.md` here first.

**The finding** (Proving Ground job 4, a fresh v0.6.0 install with synthetic data): `tests/_testdb.py` line 17
hard-codes `"password": "spm_secure_password"`, so the suite can't run against an install whose password is
generated (E7's `p3_spm.sh` writes a random one to `spm_db.password`); `pytest` and `pytest-asyncio` aren't in
the runtime wheels.

**What the royal chat sees in the SPM repo now:** HEAD is detached at `988e703` ("adaptive DRY on the character
reply", 2026-12-19, one commit on `dev` after v0.6.0, not on `origin/dev`), and your fix is **uncommitted** on top
of it (`tests/_testdb.py`, `README.md`, `tests/AGENTS.md`).

**Go for the fix as a patch on v0.6.0:**

1. Make a branch from `v0.6.0` (`6586fa94…`), for example `fix/testdb-password`, and commit the fix there (move
   your uncommitted change across; don't commit it on top of `988e703`). Don't change, rebase or drop `dev` or
   `988e703`: whether the DRY work goes into the next release is the owner's decision, separately.
2. The fix: read the password from `POSTGRES_PASSWORD_FILE`, then `POSTGRES_PASSWORD`, keeping the current value
   only as a local-dev fallback; document how to run the suite against an installed stack (and that it needs
   `requirements-dev.txt`). No other changes.
3. Run the suite the usual local way, and show the new path works (a test, or a run with the password from a
   file). Hermes review round (≤ 5 items, exact paths), saved in the SPM repo's usual place.
4. Return in `castle/spm/HANDOFF.md` (format at its top), committed on `spm_cell`, with `jj bookmark set spm_cell
   -r @-`.

**Not in scope:** a version bump or tag, any push, the public repo, the sanitising pass, any change on AMDServer.
After it passes, the owner decides whether it becomes v0.6.1; the Proving Ground then runs the full suite on its
stack.
