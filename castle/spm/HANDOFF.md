# SPM cell hand-off

Written by the SPM chat; read by the royal chat. Newest first, dated. Answers are in `ANSWERS.md`.

For each return, give:
- the SPM repo, branch and **reviewed commit id** (and whether the tip differs, and how);
- the SHA-256 of every changed file, and of anything to be installed;
- the test command and its result;
- the review reports (in the SPM repo, or under `docs/audits/` here, named `spm_<topic>_r<N>_<hermes|claude>.md`);
- anything left uncommitted (there should be nothing).

## 2026-12-31: `_live_stack` harness fix on `feat/e2e-live-backend` (ready for second pause)

- **SPM repo & branch:** `~/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh`, branch `feat/e2e-live-backend`
- **Reviewed commit:** `7e1c6dd3c239f69150f15d8b2ba1d35179e05cfe` (`fix(tests): wire _live_stack through ScheduledLLMClient via public APIs`)
- **Branch tip:** `9b7874a0b3ef906982b3d68668a8ccb865b5a4eb` — differs from reviewed commit by one commit adding only the Hermes round-2 review report (`docs/audits/e2e_live_backend_r2_hermes.md`).
- **Scope (no runtime changes):** `wire_live_llm_client()` in `tests/_live_llm.py` constructs `LemonadeLLMClient(base_url=..., api_key=...)` via public args and swaps `routes.lemonade_client.inner` via `monkeypatch` (restoring the original `inner` and defaults on teardown). `_live_stack` in `tests/test_live_llm_e2e.py` calls it directly. Added offline unit test `test_wire_live_llm_client_wraps_scheduled_client_and_restores` in `tests/test_live_llm_config.py`. Confirmed `git show --stat 7e1c6dd` touches only those 3 test files.
- **SHA-256 of changed files (at tip `9b7874a0b3ef906982b3d68668a8ccb865b5a4eb`):**
  - `tests/_live_llm.py`: `f208192b186de3caa37b2a300304fa744101633cc6fe1cd04ea21c7bdcfae559`
  - `tests/test_live_llm_e2e.py`: `29ef75e1b6f8c52b2fd92ddc66e69adf89a6b00cb8313c56f038f9eda7103208`
  - `tests/test_live_llm_config.py`: `5235173860c32817f12e08eb96dd1d4344496e32f753e6d79f23792198deb8ce`
  - `docs/audits/e2e_live_backend_r2_hermes.md`: `688ab5173be313d5890447dde5d1db19577f3a3d67843f9f334d773717b9c378`
- **Offline tests:**
  - `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy .venv/bin/python -m pytest tests/ -m unit -q` → **1008 passed** (6.60s; includes new `test_wire_live_llm_client_wraps_scheduled_client_and_restores`).
  - `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u SPM_E2E_LLM_URL -u RUN_LIVE_LLM_TESTS SPM_TEST_DB=spm_test_agy .venv/bin/python -m pytest tests/ -m live_llm -rs -q` → **4 skipped** (0.76s).
  - `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy SPM_TEST_DB=spm_test_agy .venv/bin/python -m pytest tests/test_tiers.py -q` → **2 passed** (7.51s).
- **Review report:** `SovereignPersistanceMesh/docs/audits/e2e_live_backend_r2_hermes.md` (committed at `9b7874a`) — `hermes-goldfish` round 2, **Verdict: LGTM** (4/4 items PASS).
- **Uncommitted state:** nothing uncommitted in `SovereignPersistanceMesh` or `gstories-worktrees/spm_cell`. Ready for the second pause and live re-run.

## 2026-12-31: live_llm tier run on aiserver (2 passed, 2 failed — no fixes made during pause)

- **SPM repo & branch:** `~/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh`, branch `feat/e2e-live-backend`, commit `2cceba1e1da07505f1e330244e82bb6f2e2c2094` (clean; no code edits made during the pause).
- **Backend & model id reported by `GET http://127.0.0.1:8090/v1/models`:**
  - `id`: `hauhau-gemma4-26b-q4km` (`owned_by: llamacpp`, `n_ctx: 32768`)
  - Embeddings backend: Lemonade on `http://127.0.0.1:13305/v1` (`embed-gemma-300m-FLM`)
- **Command:**
  ```bash
  env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u SPM_E2E_LLM_KEY_FILE \
    RUN_LIVE_LLM_TESTS=1 \
    SPM_E2E_LLM_URL=http://127.0.0.1:8090/v1 \
    SPM_E2E_LLM_MODEL=hauhau-gemma4-26b-q4km \
    SPM_E2E_EMBEDDING_URL=http://127.0.0.1:13305/v1 \
    SPM_TEST_DB=spm_test_agy \
    .venv/bin/python -m pytest tests/ -m live_llm -rs -v --durations=0
  ```
  (`spm-postgres` started for the run, stopped immediately after.)
- **Result:** **2 passed, 2 failed, 0 skipped** (2641 deselected) in **13.08s**:
  1. `tests/test_embeddings_track_b.py::test_live_lemonade_embed_gemma_768_dims` — **PASSED** (10.75s)
  2. `tests/test_live_llm_e2e.py::test_live_backend_models_and_direct_completion` — **PASSED** (1.42s)
  3. `tests/test_live_llm_e2e.py::test_live_proxy_synthetic_turn_and_memory` — **FAILED** (<0.01s)
  4. `tests/test_live_llm_e2e.py::test_live_proxy_gating_no_leak_to_absent_character` — **FAILED** (<0.01s)
- **Failure cause (both proxy e2e tests, identical):**
  - `tests/test_live_llm_e2e.py:97` in `_live_stack`: `AttributeError: <proxy.core.llm_scheduler.ScheduledLLMClient object> has no attribute '_explicit_base_url'`.
  - `routes.lemonade_client` is wrapped in `ScheduledLLMClient`, not a bare `LemonadeLLMClient`, so `_live_stack` needs to configure the wrapper's `base_url` / underlying client instead of `_explicit_base_url`.
  - Note: `LiveLLMConfig.__repr__` redacted URL/key cleanly in the pytest traceback (`LiveLLMConfig(model='hauhau-gemma4-26b-q4km', key_configured=False, reported_models=('hauhau-gemma4-26b-q4km',))`).
- **Next step (after pause ends):** fix `_live_stack` in `tests/test_live_llm_e2e.py` (with an offline unit/mock test covering `ScheduledLLMClient` wiring) and run a Hermes review round once `gufo-flash` is back up.
- **Uncommitted state:** nothing uncommitted in `SovereignPersistanceMesh` or `gstories-worktrees/spm_cell`.

## 2026-12-31: v0.6.1 tagged locally + `feat/e2e-live-backend` built (AMDBox on hold)

### Part 1: `v0.6.1` release (tests & docs only, no runtime change)

- **SPM repo:** `~/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh`
- **Tag:** `v0.6.1` (local annotated tag `f14eb81e098db733fe3490ecff99d5dfa8d9e62d`, message `"Sovereign Persona Mesh v0.6.1"`)
- **Reviewed release commit / SPM `main`:** `a07cacaadd025021ee609ef419d4ba93cbecb725` (`release(v0.6.1): bump VERSION and add v0.6.1 release notes`)
- **Branch `fix/testdb-password` tip:** `c0811fc09c9ecdba2964784a2b162c38555f6006` — differs from `v0.6.1` / `main` by one commit adding only the Hermes release review report (`docs/audits/v0.6.1_release_r1_hermes.md`).
- **Untouched / not done:** `dev` (`988e70381d2cbb18c7b8e6a136ea38ca6957f957`) untouched; **no push**; **no AMDServer deploy**.
- **SHA-256 of release files:**
  - `VERSION`: `87b241b275c591694846560e9879f50c9da3150f854efdabd782c539772f3033`
  - `docs/releases/v0.6.1_release_notes.md`: `347730af3da2e93b1f64a1afb11069b6a06a352277ee3c3b6e32501a24d25167`
  - `docs/audits/v0.6.1_release_r1_hermes.md`: `3133b29b6cf16f2a149d3af462c20dc3139176c83fcac9bf81e50a09cdd933fa`
- **Verification:** `.venv/bin/python -c 'from proxy.main import app; assert app.version == "0.6.1"'` → `app.version = 0.6.1`.
- **Review report:** `SovereignPersistanceMesh/docs/audits/v0.6.1_release_r1_hermes.md` (committed on `fix/testdb-password` at `c0811fc`) — `hermes-goldfish` round 1, **Verdict: LGTM** (4/4 items PASS).

### Part 2: `feat/e2e-live-backend` built & skip-tested (AMDBox held — nothing sent)

- **Branch:** `feat/e2e-live-backend` (branched from `fix/testdb-password` at `548ce2d`)
- **Reviewed commit:** `6bc0470ea4e69ca6054cb002448cf46249bb1174` (`feat(tests): add config-driven opt-in live-LLM e2e tests with clean skip`)
- **Branch tip:** `2cceba1e1da07505f1e330244e82bb6f2e2c2094` — differs from reviewed commit by one commit adding only the Hermes review report (`docs/audits/e2e_live_backend_r1_hermes.md`).
- **Live-model tests in the suite (`-m live_llm`):**
  1. `tests/test_live_llm_e2e.py` (3 new synthetic e2e tests: `test_live_backend_models_and_direct_completion`, `test_live_proxy_synthetic_turn_and_memory`, `test_live_proxy_gating_no_leak_to_absent_character`)
  2. `tests/test_embeddings_track_b.py::test_live_lemonade_embed_gemma_768_dims` (existing opt-in embeddings test, updated to `@pytest.mark.live_llm`, env-driven URL/model/key-file, and clean unreachable skip)
- **Configuration contract:** `SPM_E2E_LLM_URL`, `SPM_E2E_LLM_MODEL` (optional; auto-selects from `/models`), `SPM_E2E_LLM_KEY_FILE` (read in-process only; redacted in `repr` and error/skip messages). Probes `/models` with 3s connect timeout and skips cleanly with one-line reason when unset or unreachable; fails closed on missing/empty key file or HTTP 401/403.
- **AMDBox hold respected:** zero requests sent to AMDBox; no LAN IP, hostname, or key appears in any file. Holding the live run until `ANSWERS.md` confirms hardening and the owner supplies the key file path.
- **SHA-256 of changed files (at tip `2cceba1e1da07505f1e330244e82bb6f2e2c2094`):**
  - `tests/_live_llm.py`: `24c4697a6c2ee72c01916dc0ca983c024f1d3775519794e1fe395258c63be09b`
  - `tests/test_live_llm_e2e.py`: `2634b2cbc851e5bcface7a722ee6a5efed12aea1ed1675db2027c8612fd5684e`
  - `tests/test_live_llm_config.py`: `5549d777bf6a4dbcaa87989c29becd0fd276bfee443c6eb64ba4ff428a9bc71b`
  - `tests/test_embeddings_track_b.py`: `8d2c924533631da70130176feef11c25dad43f99503fd0c29cf3237fc49ce415`
  - `tests/_tiers.py`: `1f4973153eff681902122c568c9483577d75322c532d76a86f0f5f9bd119a1f4`
  - `pytest.ini`: `7e86472d348cd46eb6801c42e205817e3131fd69cf5c078a4e55e34a278ebd34`
  - `README.md`: `7926f9d147cc6ee645f0ea7d2320bcb11fe097e49838cbfc560767b7e40002ea`
  - `tests/AGENTS.md`: `53e272eb0b8df08ff5327c6463f00562ede53fbb895c7b5002f88460fa8b80fd`
  - `docs/audits/e2e_live_backend_r1_hermes.md`: `ba8c11ee473a81aaed586b2ce4d066193a7090c975db17da003e705c0b08d90c`
- **Offline tests:**
  - `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy .venv/bin/python -m pytest tests/ -m unit -q` → **1007 passed** (6.67s, includes `tests/test_live_llm_config.py`).
  - `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u SPM_E2E_LLM_URL SPM_TEST_DB=spm_test_agy .venv/bin/python -m pytest tests/test_live_llm_e2e.py -rs -q` → **3 skipped** (0.19s, `live LLM e2e skipped: set SPM_E2E_LLM_URL to enable`).
  - `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy SPM_E2E_LLM_URL=http://127.0.0.1:9/v1 SPM_TEST_DB=spm_test_agy .venv/bin/python -m pytest tests/test_live_llm_e2e.py -rs -q` → **3 skipped** (0.22s, `live LLM e2e skipped: configured backend did not answer within timeout`).
  - `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy SPM_TEST_DB=spm_test_agy .venv/bin/python -m pytest tests/test_tiers.py -q` → **2 passed** (7.60s).
- **Review report:** `SovereignPersistanceMesh/docs/audits/e2e_live_backend_r1_hermes.md` (committed at `2cceba1`) — `hermes-goldfish` round 1, **Verdict: LGTM** (5/5 items PASS).

### Uncommitted state

- Nothing uncommitted in `SovereignPersistanceMesh` (`git status -s` clean, HEAD on `main` at `v0.6.1` / `a07caca`) or in `gstories-worktrees/spm_cell`.

## 2026-12-31: test-suite password fix (`fix/testdb-password` on `v0.6.0`)

- **SPM repo:** `~/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh`
- **Branch:** `fix/testdb-password` (branched from `v0.6.0` / `6586fa94735f3649463eb731d346b53d6728919e`; `dev` at `988e70381d2cbb18c7b8e6a136ea38ca6957f957` untouched)
- **Reviewed commit:** `d0a5bc97b4e065e881056fbc3bcfcdabe64a47b8` (`fix(tests): resolve test DB password from POSTGRES_PASSWORD_FILE or POSTGRES_PASSWORD`)
- **Branch tip:** `548ce2d81d0fd4bc0ad2dcaabdd8090ee33d414f` — differs from the reviewed commit by one commit adding only the Hermes review report (`docs/audits/testdb_password_r1_hermes.md`).
- **Scope:** `tests/_testdb.py` resolves `TEST_DB_CONFIG["password"]` from `POSTGRES_PASSWORD_FILE` (fails closed if missing/unreadable/empty), then `POSTGRES_PASSWORD`, keeping `"spm_secure_password"` only as a local-dev fallback. `README.md` and `tests/AGENTS.md` document installing `requirements-dev.txt` and passing `POSTGRES_PASSWORD_FILE` / `POSTGRES_PASSWORD` against an installed stack. No version bump, tag, push, or AMDServer change.

### SHA-256 of changed files (at tip `548ce2d81d0fd4bc0ad2dcaabdd8090ee33d414f`)

- `tests/_testdb.py`: `c7957851a20e68bddcd02076f832546f1b06519a932640e96b793b17e8808cc9`
- `README.md`: `e06c3906296c496e377899d4b782eef396bbab1f02865d03110ee960374147da`
- `tests/AGENTS.md`: `ddca85416a522860ecba5fcf845d037137b1bff55002558b15e60b82a055089b`
- `docs/audits/testdb_password_r1_hermes.md`: `b760d5f1895e5f67205f84edef72b39b104a18acc357935a59660e2b8e4f7e98`

*(Nothing to install on AMDServer from this hand-off; awaiting owner decision on whether this becomes v0.6.1 and Proving Ground rehearsal.)*

### Tests

1. **Full local suite** (`spm-postgres` started for the run, stopped after):
   - Command: `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy SPM_TEST_DB=spm_test_agy .venv/bin/python -m pytest tests/ -q`
   - Result: **2634 passed, 1 skipped, 1 failed** (108.10s).
   - The sole failure is pre-existing from `v0.6.0`: `tests/test_sanitation_names.py::test_no_private_names_in_tracked_files` matching the owner's copyright name in `CREDITS.md:4`, `LICENSE:1`, and `README.md:309` against the local git-ignored `docs/plans/sanitation_names.txt`. Left untouched per "no other changes".
2. **New `POSTGRES_PASSWORD_FILE` path (against real `spm-postgres`)**:
   - Valid password file (`printf 'spm_secure_password\n' > "$PW_OK"`):
     `env -u HTTP_PROXY -u HTTPS_PROXY -u http_proxy -u https_proxy -u POSTGRES_PASSWORD POSTGRES_PASSWORD_FILE="$PW_OK" SPM_TEST_DB=spm_test_agy .venv/bin/python -m pytest tests/test_schema_parity.py -q`
     → **1 passed** (0.86s).
   - Wrong password file (`printf 'definitely_wrong_password\n' > "$PW_BAD"`):
     same command → failed auth as expected (`asyncpg.exceptions.InvalidPasswordError: password authentication failed for user "spm_user"`), confirming the file is read and never silently falls back.
3. **Unit-only resolution probe (`_resolve_password`)**: verified precedence (`POSTGRES_PASSWORD_FILE` > `POSTGRES_PASSWORD` > `"spm_secure_password"`), whitespace stripping, and fail-closed `ValueError`/`OSError` on empty/missing file.

### Review report

- `SovereignPersistanceMesh/docs/audits/testdb_password_r1_hermes.md` (committed at `548ce2d`): `hermes-goldfish` round 1, **Verdict: LGTM** (5/5 checklist items PASS; noted two non-blocking follow-ups — app-side `proxy/core/db_config.py` already gives `POSTGRES_PASSWORD_FILE` precedence via `read_secret`, matching `_testdb.py`, and `git show --stat d0a5bc9` confirms only the 3 expected files changed).

### Uncommitted state

- Nothing uncommitted in `SovereignPersistanceMesh` (`git status -s` clean) or in `gstories-worktrees/spm_cell`.
