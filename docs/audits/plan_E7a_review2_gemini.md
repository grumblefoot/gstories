# Plan E step 7a, rev 4.1: D6 review 2 (Gemini, outside reviewer, 2026-12-19)

**Reviewer:** Gemini (fresh "goldfish" session). **Reviewed:** `docs/plans/07_plan_E7a_stack_v0.1.md` (rev 4.1).

## 1. Verdict

**LGTM with changes.**

No **BLOCKING** findings under D6: every path from an attacker position to a core asset (aiserver, owner accounts, household devices, tailnet, post-9a rebuild integrity, secrets) has at least two layers in rev 4.1. Seven **SHOULD-FIX** items resolve build failures, false-passing checks, and single-layer gaps inside P1 and P4.

## 2. Findings

1. **SHOULD-FIX. Embeddings fail with HTTP 401 while P3's check passes falsely; key-file ownership stops SPM starting.**
   - *Failure:* P2 runs chat and CPU embeddings on two ports, both requiring a key. SPM sends `BACKEND_API_KEY` to `EMBEDDING_URL` only when both share scheme, host and port (`same_origin`); otherwise it needs `EMBEDDING_API_KEY` or `EMBEDDING_API_KEY_FILE`, which SPM's `README.md` omits and `spm init` ignores. On 401, `EmbeddingService` swallows the error and writes Postgres rows with `NULL` vectors — so P3's check (*"Memory is written to Postgres"*) passes while embeddings are dead. Also, `read_secret_file()` rejects files not owned by `root` or `spm` (a file owned by `llm` stops startup), and command-line `--api-key` leaks in `/proc` (S1-C11).
   - *Fix:* Use `root`-owned key files (or `LoadCredential=`, ideally separate chat/embedding keys per S2-R6), pass `--api-key-file` to `llama-server`, set `EMBEDDING_API_KEY_FILE` in P3 (logging the doc/`spm init` gap), and verify a non-null embedding vector in Postgres.
   - *Basis:* **Verified** in `proxy/embeddings/service.py:3-6,475-486`, `proxy/core/secret_files.py:51-53`, `spm/setup.py:160-189`, and SPM `README.md` (`--api-key-file` **belief**).

2. **SHOULD-FIX. P4's Layer 2 misses JSON/base64 file writes, leaving `stfront` as a single upload-blocking layer.**
   - *Failure:* A non-writable upload staging folder blocks `multipart/form-data` temp files, but SillyTavern also writes files from JSON/base64 bodies without touching it (`/api/worldinfo/edit`, `/api/images/upload`, `/api/presets/save`, file-less `/api/characters/create` or `/edit`). Express also matches paths case-insensitively, decodes `%xx`, and ignores trailing slashes, bypassing literal URI filters. (`st` egress rules and E-D4 still protect core assets.)
   - *Fix:* Make non-chat folders (`characters/`, `worlds/`, `backgrounds/`, `User Avatars/`, `assets/`, `sprites/`, `extensions/`, `public/scripts/extensions/`) owned by `amdserveradmin:st` and read-only to `st`, keeping only `chats/`, `thumbnails/`, and `settings.json` writable (verify at build). In `stfront`, decode `%xx`, normalize paths, match `(METHOD, lowercased_path)` strictly, and disable SSE buffering. Test JSON writes in P4's direct `127.0.0.1:8001` check.
   - *Basis:* **Belief** (SillyTavern checkout is off-limits per `AGENTS.md`).

3. **SHOULD-FIX. Port 5050 exposes SPM's `/admin/*` and unauthenticated `/v1/memories/*` and `/v1/imports*` routes to `st`.**
   - *Failure:* Rev 4.1 says SPM never shows the frontend its admin routes (S1-R3). Without `SPM_PROFILE=tester` and with P3's admin page on, port `5050` serves `/admin` and `/admin/api/v1/*` (`/factory_reset`, `/shutdown`, `/config`, `/logs`, `/report` — gated only by `SPM_ADMIN_PASSWORD`, since `OriginGuardMiddleware` permits requests without `Origin`) plus unauthenticated `/v1/memories/*`, `/v1/imports*`, `/docs`, and `/openapi.json`, reachable from `st` (or a `custom_url` ending in `?`).
   - *Fix:* Add a local `stfront` listener (`127.0.0.1:5051`) forwarding only `POST /v1/chat/completions` and `GET /v1/models` to `127.0.0.1:5050`. Point SillyTavern and P1's `st` rule at `5051`; keep `amdserveradmin`'s SSH `-L` on `5050`.
   - *Basis:* **Verified** in `proxy/main.py:83-135`, `proxy/api/routes.py:3799-3880,7259-7287`, `proxy/api/admin_routes.py`, and `proxy/api/origin_guard.py:138-148` (`custom_url` `?` **belief**).

4. **SHOULD-FIX. P2's `llm` units fail binary/GPU permissions, lack `gpu-tune` ordering and `--no-webui`, and can hide ROCm RAM spill.**
   - *Failure:* E5's `llama-server` sits in `~amdserveradmin/src/llama.cpp/build-rocm/` (`0700` home). Headless `nologin` units lack `logind` ACLs on `/dev/kfd` and `/dev/dri/renderD*`. `amdserver/e6/gpu-tune.service` is uninstalled (`# DRAFT`), `llama-server` v1.1.1 defaults to `--fit on` (spilling to RAM) and enables WebUI without `--no-webui` (S2-R2), and `/props` misses ROCm GTT spill.
   - *Fix:* Install `llama-server` and `.so` files to `/usr/local/`; install/require `gpu-tune.service` and set `SupplementaryGroups=render video` on `llm-chat@` (`PrivateDevices=yes` on CPU embeddings, S2-R9); pass `--fit off -fa on --no-webui`; check `mem_info_gtt_used` per card (`dual_ctx.sh`).
   - *Basis:* **Verified** in `amdserver/dual_ctx.sh`, `amdserver/srv_bench.sh`, and `amdserver/e6/gpu-tune.service` (`uaccess`/`render` and `--no-webui` **belief**).

5. **SHOULD-FIX. LAN SSH stays open to the whole LAN without checking password logins are off.**
   - *Path:* Plan E step 3 listed disabling Cockpit and SSH password logins, yet Cockpit is still open today. P1 restricts Cockpit to aiserver's IP, but leaves port 22 open to the LAN in `FedoraServer` without checking `PasswordAuthentication no`. With passwordless `sudo` (E-D4), a LAN compromise of `amdserveradmin` could feed injected output to aiserver's SSH agent.
   - *Fix:* Restrict `ssh` in `FedoraServer` to aiserver's LAN IP only, and enforce/check `PasswordAuthentication no`, `KbdInteractiveAuthentication no`, and `PermitRootLogin no`.
   - *Basis:* **Verified** in `06_plan_E_amdserver.md:115-116` and `07_plan_E7a_stack_v0.1.md:72,146-154` (Fedora default **belief**).

6. **SHOULD-FIX. Rootless Postgres bypasses fail-closed `egress-rules.service`, P1 lacks a fail-closed test, and P1/P4/P5 order breaks checks and `tailscale0` zone persistence.**
   - *Failure:* Lingering starts `user@<spm_uid>.service` (and Postgres) even if `egress-rules.service` fails without a drop-in on `user@<spm_uid>.service`; P1 lacks a forced-failure check (S5-C5), and Postgres must read `POSTGRES_PASSWORD` from a `0600` `--env-file` or Podman secret, not `-e`. P1 restarts `tailscaled` and P4 tests SillyTavern before P5 installs Tailscale; binding `stfront` only to the tailnet IP breaks P4's SSH-forward check and boot ordering. Also, `systemctl restart tailscaled` recreates unmanaged `tailscale0`, which can drop out of firewalld's `tailnet` zone (P5 checks only after reboot).
   - *Fix:* Add `Requires=`/`After=egress-rules.service` on `user@<spm_uid>.service` and test forced failure in P1; keep DB secrets off command lines; bind `stfront` to `127.0.0.1:8000` and (`IP_FREEBIND`) `<tailnet-ip>:8000`; move `tailscaled` restart checks to P5, re-apply `--zone=tailnet --change-interface=tailscale0` in `tailscaled.service` `ExecStartPost=`, and check the zone after restart.
   - *Basis:* Plan order and `config/docker-compose.db.yml` **verified**; lingering and TUN zone behaviour **belief**.

7. **SHOULD-FIX. P0's Python 3.14 wheel download on Fedora 44 and SillyTavern copy can fail offline verification.**
   - *Failure:* aiserver is Fedora 44 while AMDServer is Fedora 45 (`python3.14`), and SPM uses ABI-specific wheels. `scp -r` also breaks `node_modules/.bin` symlinks and single-file hashing.
   - *Fix:* Pass `--python-version 3.14 --platform manylinux_2_28_x86_64 --only-binary=:all:` on aiserver, and pack the `npm ci`-built SillyTavern folder into one hashed archive.
   - *Basis:* **Verified** in `05_plan_D_dev_only_aiserver.md:111`, `06_plan_E_amdserver.md:142`, and `requirements.lock` (`scp -r` **belief**).

8. **WORDING. Contradictions in P2/P3 and P5.**
   - *Fix:* Align P2 (*"readable by `llm` and `spm` only"*) and P3 (*"readable by `spm` only"*) on `root`-owned secret files / `LoadCredential=`. Update P5's *"where ssh and Cockpit are open"* to match P1. (**Verified** in `07_plan_E7a_stack_v0.1.md:146,211,248,319`.)

## 3. Disagreements with Review 1

Agree with Review 1's verdict and nine findings, with two qualifications:
- **Finding 2:** Blocking port `4005` protects the engine, but port `5050` still exposes `/admin/*`, `/v1/memories/*`, and `/v1/imports*` to `st` (Finding 3).
- **Findings 3, 5 & 8:** `Requires=egress-rules.service` misses lingered Postgres without a drop-in on `user@<uid>.service`, and `systemctl restart tailscaled` belongs in P5 and must re-check `tailscale0`'s zone (Finding 6).
