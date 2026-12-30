# Review brief: SillyTavern 1.20.1 -> 1.20.2 update on AMDServer, and a gs-update fix

You are an independent reviewer (plan D, D6). Read-only. Do not read `logs/`, `qa-logs/`, any `.env`,
credentials, or SillyTavern data.

## Read

1. `amdserver/e8/apps/st_stage.sh` (runs on aiserver: download, build, verify, copy).
2. `amdserver/e8/apps/st_update.sh` (runs on AMDServer as root: back up data, swap code, start, check, roll back).
3. `amdserver/e8/h1/gs-update` (one change: `--setopt=install_weak_deps=False` in `REPO`).
4. For reference: `amdserver/e7/p0_stage.sh` (step 5) and `amdserver/e7/p4_sillytavern_stfront.sh`
   (how 1.20.1 was built and installed, the `st-lock-content.sh` lock, the units), and
   `amdserver/e7/stfront_allowlist.json` (the front proxy's allowlist).

## Facts checked by the author (2026-12-29)

- 1.20.2 (tag commit ee4bd4f) is a patch release: 20 commits; three Moderate advisories fixed
  (chat-export crash by a non-admin user, SSRF in custom image endpoints, CORS-proxy header leak;
  the CORS proxy is off on AMDServer). Changed files outside tests/CI: `package.json` and
  `package-lock.json` (version string only), `public/script.js`, `public/scripts/backgrounds.js`,
  `public/scripts/extensions/tts/index.js`, `public/scripts/variables.js`, `public/locales/es-es.json`,
  `server.js`, `src/endpoints/chats.js`, `src/endpoints/stable-diffusion.js`,
  `src/middleware/corsProxy.js`. `src/constants.js` (the lock's folder template) is unchanged.
- The installed `/opt/sillytavern` equals the 1.20.1 build archive file for file, plus P4's `config.yaml`.
- `/opt/sillytavern` is `root:root 0755`, label `usr_t`; data is in `/var/lib/st/data` (`st`).
- The Fedora update earlier today would have reinstalled `cockpit-packagekit` (removed by H1) as a weak
  dependency of cockpit; it was installed by hand with weak deps off. The `gs-update` change makes that
  permanent.

## Questions

1. Is the update safe and complete? Data loss, a half-swapped state, labels, ownership, the
   content lock, the order of stop/backup/swap/start, and whether the automatic rollback is reliable
   (including `set -e` behaviour inside functions and `if`).
2. Is the supply-chain check enough for a release with no signature: the archive's embedded commit id
   equal to the tag commit, and `node_modules` identical by hash to the running 1.20.1 build?
3. Could anything in the changed files need a change to `stfront_allowlist.json` (a new or renamed
   endpoint, a new required header) or to `st-lock-content.sh`?
4. Is the `gs-update` change correct for dnf5 for both the download and the offline install, and does
   it have side effects (e.g. a needed weak dependency no longer installed)?

## Output

Findings, each: severity (blocker / should fix / nit), file and line, what is wrong, the fix. Then one
verdict line: `LGTM`, `LGTM with nits`, or `Not ready`.

## Round 2

Round 1 is `docs/audits/st_1.20.2_update_review_gemini.md` (Not ready, 8 findings). Check each finding
is fixed in the current `st_stage.sh` and `st_update.sh` (finding 8, the unit's Description, is left as
is on purpose: cosmetic), say which is not, and look for anything the fixes broke.

Facts added since round 1:
- No new routes or headers in 1.20.2: in `server.js` and `src/`, the only changed lines touching headers
  or routes are inside `src/middleware/corsProxy.js` (the CORS proxy is off on AMDServer).
- `st_stage.sh --no-copy` was run on aiserver and passed every step: archive hash, content equal to the
  pinned commit, lockfile equal bar the version, `npm ci`, node_modules equal (the only difference was
  npm's hidden `node_modules/.package-lock.json` version line, now compared apart), symlink check.
