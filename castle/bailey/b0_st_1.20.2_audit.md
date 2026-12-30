# B0 Re-Audit: SillyTavern 1.20.2 Routes and `USER_DIRECTORY_TEMPLATE`

Date: 2026-12-30  
Scope: Plan E7b step G2 (`13_plan_E7b_G2_bailey.md`, §2 and B0) — verify whether SillyTavern `1.20.2`
introduces any new routes, changes any route semantics, or changes `USER_DIRECTORY_TEMPLATE` /
`_uploads` / `extensions/` relative to `1.20.1` (audited in Plan E7a P4 + fix1).

## 1. Audited Artifacts (on `aiserver`)

| Version | Staged archive | SHA-256 |
|---|---|---|
| `1.20.1` (E7a P0) | `~/staging/amdserver-e7a/SillyTavern-1.20.1-built-node26.tar.gz` | `a32d30dca175bb45bf15a4fd2df6e085b8f293e45dfb36f8cb521dd0f8afd3df` |
| `1.20.2` (E8 app update, tag `ee4bd4fd7bcafc58e35bbad0df2af8b8498859e4`) | `~/staging/amdserver-st-1.20.2/SillyTavern-1.20.2-built-node26.tar.gz` | `b0dbb9594e549987bd5fbdb8f4b78dc36a0f150a20770f77f657e727f5ded3c0` |

## 2. Source Tree Diff (`src/`, `package.json`, `default/config.yaml`, `public/scripts/user.js`)

- **Added files:** none (`0`).
- **Removed files:** none (`0`).
- **Changed files (`4`):**
  1. `package.json` — version bump `1.20.1` → `1.20.2` only (`package-lock.json` and `node_modules/`
     previously verified identical to `1.20.1` by `amdserver/e8/apps/st_stage.sh`).
  2. `src/endpoints/chats.js` — three hardening fixes:
     - chat integrity check compares `mtimeNs` instead of `ctimeNs` (avoids false positives on metadata
       changes);
     - chat export checks `fs.statSync(filename).isFile()` in addition to `existsSync`;
     - attaches `rl.on('error', ...)` listener during chat export so stream errors return 500 instead
       of crashing Node.
     - **Route impact:** none (export route is not on the 8444 allowlist).
  3. `src/endpoints/stable-diffusion.js` — `downloadCustomImage()` follows redirects manually (max 5)
     and applies `getUntrustedRequestAgent()` on cross-host redirects (SSRF fix).
     - **Route impact:** none (stable-diffusion routes are not on the 8444 allowlist).
  4. `src/middleware/corsProxy.js` — factors `removePrivateHeaders()` and strips additional reverse-proxy
     headers (`remote-user`, `remote-groups`, `remote-name`, `remote-email`, `x-authentik-*`,
     `Authorization: Basic ...`).
     - **Route impact:** none (CORS proxy is disabled in config and not on the 8444 allowlist).

**Route audit conclusion:** SillyTavern `1.20.2` has **zero** route additions, removals, or path changes
compared to `1.20.1`.

## 3. Port 8444 Allowlist Changes (`allowlist_8444.json`)

Starting from `amdserver/e7/stfront_allowlist.json` (`sillytavern` section), per Plan E7b §3.3 and G2 §2:

- **Removed (5 SillyTavern account routes, because `enableUserAccounts: false` and Gatehouse `front`
  owns authentication):**
  - `POST /api/users/list`
  - `POST /api/users/login`
  - `POST /api/users/logout`
  - `GET /login`
  - `GET /login.html`
- **Retained deliberately:**
  - `GET /api/users/me` — verified in `public/scripts/user.js`: SillyTavern's frontend unconditionally
    fetches `/api/users/me` on startup even when `enableUserAccounts: false`. Removing it would cause
    every page load to hit `front`'s 404 counted refusal path (30-in-5-min limiter).
- **Admin-check note (`DEFAULT_USER.admin = true`):** When `enableUserAccounts: false`, SillyTavern
  serves requests as `default-user` (`admin: true` in `src/constants.js`). Verified that none of the
  routes retained in `allowlist_8444.json` gate privileged admin actions (server config, extension
  install, user management, file/image/character/world upload or edit are all absent from the allowlist).
- **`spm_api` section:** omitted from `allowlist_8444.json` (Gatehouse `front`'s `ProxiedAllowlist.from_json`
  reads only the `sillytavern` section; port 8445 API routes are built into `front` itself).

## 4. `USER_DIRECTORY_TEMPLATE` & `_uploads` Audit (`src/constants.js`)

Verified identical to `1.20.1` (`src/constants.js` lines 16–48 and 224).

### Data Root (`<DATA_ROOT>` = `/var/lib/st/data`, writable named volume)

| Entry | Mode in Bailey | Notes |
|---|---|---|
| `_uploads` (`UPLOADS_DIRECTORY`) | **Read-only bind mount** (`/var/lib/bailey/library/_uploads:ro`) | Multer staging dir; kernel-enforced `EROFS` blocks all multipart uploads |
| `_storage`, `_cache`, `_webpack`, `_errors`, `_css`, `access.log`, `cookie-secret` | Writable (user volume) | Pre-seed `_errors/` and `_css/` in image/volume init so `migratePublicOverrides()` does not try to `unlinkSync` from read-only `/app/public/error/` |

### User Directory (`<DATA_ROOT>/default-user/`, 30 subdirs in `USER_DIRECTORY_TEMPLATE`)

**7 writable subdirs (user's own data, stay on user's writable Podman volume):**
1. `chats`
2. `group chats`
3. `backups`
4. `thumbnails`
5. `thumbnails/bg`
6. `thumbnails/avatar`
7. `thumbnails/persona`

*(Plus writable user-root files: `settings.json`, `stats.json`, `content.log`.)*

**23 read-only subdirs (curated library, kernel-enforced `:ro` bind mounts from `/var/lib/bailey/library/`):**

| Top-level mount under `default-user/` | Covers `USER_DIRECTORY_TEMPLATE` entries |
|---|---|
| `characters` | `characters` |
| `worlds` | `worlds` |
| `backgrounds` | `backgrounds` |
| `User Avatars` | `User Avatars` |
| `themes` | `themes` |
| `groups` | `groups` |
| `extensions` | `extensions` (confirmed read-only; blocks per-user extension install) |
| `user` | `user`, `user/images`, `user/workflows`, `user/files` (4 entries under one `:ro` mount) |
| `NovelAI Settings` | `NovelAI Settings` |
| `KoboldAI Settings` | `KoboldAI Settings` |
| `OpenAI Settings` | `OpenAI Settings` |
| `TextGen Settings` | `TextGen Settings` |
| `movingUI` | `movingUI` |
| `instruct` | `instruct` |
| `context` | `context` |
| `QuickReplies` | `QuickReplies` |
| `assets` | `assets` |
| `vectors` | `vectors` |
| `sysprompt` | `sysprompt` (includes `.migrated` sentinel) |
| `reasoning` | `reasoning` |

Total: **20 top-level `:ro` directory mounts under `default-user/` covering all 23 RO template entries**,
plus **1 `:ro` mount for `_uploads`** at `/var/lib/st/data/_uploads`.

## 5. Verification Status

- `allowlist_8444.json` diffed programmatically against `amdserver/e7/stfront_allowlist.json`
  (confirmed valid JSON, matching `ProxiedAllowlist.from_json` schema, with exactly the 5 ST account
  routes removed: 53→50 `non_get_exact`, 18→16 `get_exact`, 13→13 `get_prefixes`, 0 added).
- Container-level `EROFS` checks for `_uploads`, `extensions/`, `characters/`, `worlds/`, and
  `user/images` will be executed in B1/B4.