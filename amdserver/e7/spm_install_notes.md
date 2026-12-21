# Plan E step 7a — SPM & SillyTavern install notes (F2 hand-off)

Records every gap in SPM's and the SillyTavern extension's install instructions encountered during
the clean offline build on AMDServer, for hand-off to the SPM repo (plan E7a follow-up F2).

## P0 (Staging on aiserver)

1. **`requirements.lock` targets Python 3.13 (`python:3.13-slim`), not Python 3.14.**
   - *Docs said:* `requirements.txt` notes Python 3.13 and 3.14 are tested, while `requirements.lock`
     is built for `python:3.13-slim`.
   - *What was needed:* On Fedora 45 (`python3.14`, with system `python3` at 3.15.2), generated a
     fresh `requirements-py314.lock` with `uv pip compile --python-version 3.14 --python-platform x86_64-manylinux_2_28 --generate-hashes`
     from `requirements.txt` and downloaded all 24 `cp314` / `cp310-abi3` / `py3-none-any` wheels
     using `python3.14 -m pip download --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 --implementation cp --only-binary=:all: --require-hashes`.
   - *Fix / F2 item:* Provide or document a per-Python-version hashed lock / offline wheel staging
     path for bare-metal installs on newer distros (Python 3.14).

2. **`SPM-Chat-ID` extension offline / multi-user install path.**
   - *Docs said:* `docs/st_extension_setup.md` Method A uses SillyTavern's in-app installer
     (`git clone`, fails offline); Method B copies `st_extension/SPM-Chat-ID/` into each user's
     `<SillyTavern>/data/<user-handle>/extensions/SPM-Chat-ID/`.
   - *What was needed:* Staged `st_extension/SPM-Chat-ID/` into
     `public/scripts/extensions/third-party/SPM-Chat-ID/` inside the read-only SillyTavern tree;
     verified SillyTavern 1.20.1 discovers it via `/api/extensions/discover` (`SPM-Chat-ID` present).
   - *Fix / F2 item:* Document `public/scripts/extensions/third-party/SPM-Chat-ID/` for offline
     multi-user installs.

## P3 (SPM & rootless Postgres)

3. **`EMBEDDING_PROVIDER` value and `EMBEDDING_API_KEY_FILE` documentation gap.**
   - *Docs said:* `README.md` omits `EMBEDDING_API_KEY` / `EMBEDDING_API_KEY_FILE`, and does not
     list the exact `EMBEDDING_PROVIDER` string (`openai_compat`).
   - *What was needed:* Setting `EMBEDDING_PROVIDER=openai` fell back to `none` (skipping embeddings);
     setting `EMBEDDING_PROVIDER=openai_compat` and `EMBEDDING_API_KEY_FILE=llm_embed_key` (with
     systemd `LoadCredential=`) enabled `Qwen3-Embedding-0.6B` (dim=1024) on `127.0.0.1:8082`.
   - *Fix / F2 item:* Document `EMBEDDING_PROVIDER=openai_compat` and `EMBEDDING_API_KEY_FILE` in
     `README.md` and teach `spm init` to handle separate-port embedding keys.

4. **`/health` readiness probe (`proxy/core/readiness.py`) omits Bearer API keys.**
   - *Docs said:* `/health` checks `backend` and `embeddings` readiness.
   - *What was needed:* `check_models_endpoint()` calls `GET /v1/models` without sending
     `BACKEND_API_KEY` / `EMBEDDING_API_KEY`. Against key-protected `llama-server` (`--api-key-file`),
     `/health` reports `"backend": {"state": "fail", "detail": "... HTTPStatusError"}` and
     `"embeddings": {"state": "fail", "detail": "... HTTPStatusError"}` even though real chat
     completions and embeddings authenticate cleanly and succeed.
   - *Fix / F2 item:* Send `Authorization: Bearer` headers in `proxy/core/readiness.py` when
     `BACKEND_API_KEY[_FILE]` / `EMBEDDING_API_KEY[_FILE]` are configured, and add a real
     start-up embedding probe (S1-R19).

5. **`read_secret_file()` mode check (`0440`) vs. systemd `LoadCredential=`.**
   - *Docs said:* `proxy/core/secret_files.py` supports `$CREDENTIALS_DIRECTORY`, and rejects
     `st_mode & 0o044` in `SPM_PROFILE=tester` (warns otherwise).
   - *What was needed:* Systemd `LoadCredential=` creates credential files owned by `root:<service_group>`
     with mode `0440`. In non-tester profile SPM logs a warning (`has group/other read permissions (0o440)`)
     and proceeds; in `SPM_PROFILE=tester` it would fail closed unless `0440` owned by `root:<self_gid>`
     is accepted or `SetCredential` / `0400` owned by `spm` is used.
   - *Fix / F2 item:* Clarify `read_secret_file()`'s permission check for systemd `LoadCredential=`
     (`root:<service_gid> 0440` inside private `$CREDENTIALS_DIRECTORY`) and enforce fail-closed
     secret-file checks in every profile, not only `tester` (S1-R14, S1-C11).

6. **Podman 5 `oci-archive` save/load with digest-pinned multi-arch images.**
   - *What was needed:* `podman save --format oci-archive` on a digest-pinned multi-arch ref
     (`docker.io/pgvector/pgvector:pg16@sha256:...`) failed `podman load` in Podman 5 with
     `Digest of source image's manifest would not match destination reference`. Tagging the
     digest-pulled image locally (`localhost/pgvector-pg16:e7a`) before `podman save` resolved it
     while preserving exact image ID verification (`5fa1d4c7...`) on both hosts.
   - *Fix / F2 item:* Include this note in SPM's offline container docs.

## P4 (SillyTavern)

7. **SillyTavern `_webpack` cache directory under Layer-2 lock (resolved).**
   - *What was needed:* `st-lock-content.sh` initially looped over `/var/lib/st/data/*/` without
     excluding `_webpack`, creating read-only user subdirs inside `_webpack/` and causing a
     non-fatal startup `EACCES` in `pruneWebpackCache()`. Verified in SillyTavern 1.20.1 source
     (`webpack.config.js`, `src/middleware/webpack-serve.js`) and via `goldfish-research --profile web`
     that `_webpack` is a startup-only internal bundle cache with no user-writable routes; excluded
     `_webpack` from `st-lock-content.sh` with owner approval and confirmed zero startup `EACCES`.
