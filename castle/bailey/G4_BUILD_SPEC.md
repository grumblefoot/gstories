# Bailey Step G4 Build Spec: Moving the Household and Closing Port 8000

DRAFT 0.2, 2026-12-30. Text-only build specification refining `docs/plans/drafts/15_plan_E7b_G4_move_and_close.md` (draft 0.1) against `castle/bailey/BUILD_SPEC.md` (draft 0.6), `castle/bailey/G3_BUILD_SPEC.md` (draft 0.2), `castle/bailey/b0_st_1.20.2_audit.md`, `amdserver/e7/p4_sillytavern_stfront.sh`, `docs/specs/S11_data_privacy.md`, and `docs/specs/S12_model_scheduler.md` (v0.2). Addresses all Round 1 Hermes findings (`docs/audits/g3_g4_spec_r1_hermes.md`). No scripts built yet; awaits Round 2 Hermes LGTM, Royal inspection, and owner answers to Q10–Q12.

---

## 1. Goal & Preconditions

Move every household member from the v0.1 shared stack (port `8000`, passwordless SillyTavern accounts, shared `spm` account) onto their own Bailey instance behind Gatehouse, then close port `8000` and retire the shared v0.1 stack so **the gate can no longer be bypassed**.

### Preconditions (all MUST hold before starting)
1. **G1 (Gatehouse), G2 (Bailey privileged instances), and G3 (SPM keys / 8445)** are live and verified on AMDServer.
2. **Each household member** is on `/etc/gatehouse/whitelist.json` with their assigned services (`sillytavern`, `keyed_api`, or both) and has confirmed 2FA + passkey enrollment.
3. **WG (Watcher + Gatehouse alerts)** is live so alerts reach the owner.
4. **Forebuilding F1** (S12 fair scheduler) is live so multiple household instances share the single GPU slot fairly.
5. **Owner-chosen quiet window** with the household notified in advance.
6. **Owner decisions settled** for Q10 (household token/import caps), Q11 (v0.1 SPM DB retention), and Q12 (F2 inner gatehouse order vs. 8000 close).

---

## 2. Per-User Migration Procedure & Blind Copy Tool (Settles G4 §6 Item 1)

Users migrate **one at a time**, starting with the **owner's account first** to validate the copy, content locks, and SPM memory rebuild before touching any other household account.

### 2.1 Strict E-D4 Blind Copy Tool (`castle/bailey/g4/g4_migrate_user.py`)

Runs on AMDServer as `root` (installed at `/usr/local/sbin/g4-migrate-user`, `root:root 0755`, `#!/usr/bin/python3 -I`). Written strictly to **E-D4** and **S11** so it can never leak user content into terminal output, logs, or an agent session:

- **Proof of zero content reading (E-D4):**
  - Never parses JSON, UTF-8 text, PNG metadata, or filenames for display.
  - Streams raw bytes through `hashlib.sha256()` only.
  - Prints **only numbers and hashes** to stdout (and `/var/log/bailey/g4_migrate.jsonl`, `root:root 0600`):
    - `file_count`, `dir_count`, `total_bytes`,
    - `source_manifest_sha256` and `target_manifest_sha256`: the SHA-256 of sorted lines `<sha256(relpath_utf8)> <size_bytes> <sha256(file_bytes)>\n`.
  - Hashing `relpath_utf8` as well as file bytes guarantees that even character or chat names embedded in SillyTavern filenames never appear in stdout, stderr, or logs.
  - **Exception sanitization (mandatory):** both `g4_migrate_user.py` and `g4_disable_v01_account.py` MUST wrap `main()` in a catch-all exception handler that suppresses Python tracebacks and raw `OSError` messages (which embed full host paths and filenames such as `/var/lib/st/data/<handle>/chats/<name>.jsonl`), emitting **only** a fixed error code, numeric `errno` (if applicable), and aggregate counts to stderr and the JSONL log.

- **Exact source and target paths:**
  - **Source:** `/var/lib/st/data/<v0.1-handle>/` (validated `realpath` strictly under `/var/lib/st/data`; refuses any symlink anywhere inside the copied subtrees, matching `st-lock-content.sh` in `amdserver/e7/p4_sillytavern_stfront.sh`).
  - **Copied writable subdirectories ONLY (7 paths from SillyTavern 1.20.1/1.20.2 `USER_DIRECTORY_TEMPLATE`, audited in `castle/bailey/b0_st_1.20.2_audit.md`):**
    1. `chats`
    2. `group chats`
    3. `backups`
    4. `thumbnails`
    5. `thumbnails/bg`
    6. `thumbnails/avatar`
    7. `thumbnails/persona`
  - **Explicitly NOT copied:**
    - None of the 20 read-only curated library folders (`characters`, `worlds`, `backgrounds`, `User Avatars`, `themes`, `groups`, `extensions`, `user`, `NovelAI Settings`, `KoboldAI Settings`, `OpenAI Settings`, `TextGen Settings`, `movingUI`, `instruct`, `context`, `QuickReplies`, `assets`, `vectors`, `sysprompt`, `reasoning`) and never `_uploads`. Those are bind-mounted read-only from `/var/lib/bailey/library` (S11 content lock). Any household card, avatar, or world not yet in `/var/lib/bailey/library` is added beforehand via B2's hash-verified `st_add_content.sh` on the owner's request.
    - Never copies `settings.json`: the target instance keeps B1's seeded `default-user/settings.json` (`http://127.0.0.1:5050/v1`, `gstories-chat`).
  - **Target:** the destination Bailey instance's rootless named Podman volume `bailey_st_data`, mounted at `/var/lib/st/data` **inside the oneshot container**, writing into subdirectory `default-user/` inside that volume (never writing into the host's `/var/lib/st/data`).

- **Ownership and SELinux labels (zero root-owned leftovers in user namespace):**
  1. Target instance `<u_id>` MUST be `stopped` (`inst stop <u_id>`) before copy begins; `g4-migrate-user` refuses if `user@<uid>.service` is active or `instances.json` state is not `stopped` (or if `mode != "privileged"`).
  2. `g4-migrate-user` computes `source_manifest_sha256` and streams an uncompressed PAX `tar` archive of the 7 writable subtrees (preserving regular files and directories only; refusing symlinks, FIFOs, devices, setuid/setgid bits, and `..` paths) over stdin into a rootless oneshot container run via `systemd-run --user --machine=bu-<8>@ --wait --pipe`:
     - `podman run --rm -i --pull=never --network=none --user=10002:10002 --read-only --read-only-tmpfs=false --cap-drop=ALL --security-opt=no-new-privileges --log-driver=none --pids-limit=64 --memory=256m --memory-swap=256m -v bailey_st_data:/var/lib/st/data:Z localhost/bailey-st:1.20.2 ...`
     - Extracting as container UID `10002:10002` inside the user's namespace automatically maps every file to the instance's subuid (`1000000000 + (slot-1)*65536 + 10002`, matching `bailey-st.container`) and applies the volume's exact per-instance MCS SELinux label (`container_file_t:s0:cX,cY` via `:Z`).
  3. **Post-copy blind verification:** runs a second read-only `--network=none --user=10002:10002` oneshot over `bailey_st_data:/var/lib/st/data:ro,Z` that computes `file_count`, `dir_count`, `total_bytes`, and `target_manifest_sha256` over the exact same 7 subdirectories and verifies bit-for-bit equality with the source. Any mismatch exits non-zero.
  4. **Idempotency / `--force-overwrite` semantics:** refuses to extract if any of the 7 target writable subdirectories inside `bailey_st_data/default-user/` is non-empty unless `--force-overwrite` is explicitly passed. When `--force-overwrite` is passed, the extraction oneshot **clears those 7 writable subdirectories first** (leaving `default-user/settings.json`, `_errors`, and `_css` untouched) before extracting the tar stream, so the post-copy full-manifest equality check always verifies an exact 1-to-1 match without leftover merged files.

### 2.2 Disabling (Not Deleting) the v0.1 Account (`castle/bailey/g4/g4_disable_v01_account.py`)

Only **after** the user signs in on `8444`, opens their chats, and confirms everything is intact:
- Takes a root-only `0600` backup of `/var/lib/st/data/users.json` (if not already backed up) and atomically sets `"enabled": false` on that single `<v0.1-handle>` entry (with `--re-enable` mode for rollback).
- Never deletes `/var/lib/st/data/<v0.1-handle>` or any v0.1 Postgres data.
- Prints only `{"action": "disabled", "handle_sha256": "...", "ok": true}` (no account handles or content in logs).

---

## 3. SPM Memory Rebuild (Settles G4 §6 Item 2 -> Q10, Q11)

Per `15_plan_E7b_G4_move_and_close.md` §3 item 3 and S11 (strict per-user isolation, no cross-user DB export):
- **Mechanism:** SPM memories remain in the old shared v0.1 Postgres database and are **not** exported into Bailey instances. When a user opens a migrated chat in their new Bailey instance and sends a turn, SPM `v0.6.0` detects a chat history with no prior rows in the per-user Postgres and triggers bulk import (`_check_bulk_import`), rebuilding memories and embeddings from the chat history.
- **What the user sees:**
  - All migrated chat messages appear immediately in SillyTavern (read directly from `bailey_st_data/default-user/chats/`).
  - On the first turn of an imported chat, SPM runs bulk import (rate-limited by `SPM_BULK_IMPORT_MAX_PER_HOUR=3` and `SPM_CARD_PASS_MAX_PER_HOUR=6` in `bailey-proxy.container`); with Forebuilding F1 live, background memory extraction queues behind interactive user turns so other users are not blocked.
  - Trade-off compared to old memories: any manually edited or older pre-compaction memory artifact that is no longer implied by the visible chat transcript is not carried over; all facts present in the chat transcript are rebuilt.
- **Owner-first benchmark protocol (recorded before migrating other household members):**
  - Run on the owner's migrated account first.
  - Record numbers-only metrics in the G4 expression record (zero content): chat count, message count per tested chat, wall-clock rebuild seconds, token counts from Forebuilding counters, and Postgres memory row count.
  - Owner confirms whether the rebuilt memories and response latency are acceptable before proceeding to the next household member.
- **Owner questions:**
  - **Q10:** Keep `SPM_MAX_TOKENS_CAP=1024` and `SPM_BULK_IMPORT_MAX_PER_HOUR=3` for household instances, or allow a separate household token cap / temporary bulk-import headroom during the owner-supervised migration window?
  - **Q11:** Keep the stopped v0.1 shared SPM Postgres database unread on disk as a cold rollback archive (exporting nothing into Bailey, per S11) until the owner deletes it after a named soak period (recommended: 14–30 days), or keep it read-only?

---

## 4. Closing Port 8000 & Retiring the v0.1 Stack (`castle/bailey/g4/g4_close_8000.sh`)

Run as `root` on AMDServer by the Royal chat **only after the last household member has migrated and confirmed**, on a separate owner go. Supports `apply | check | rollback`:

### `apply`
1. **Snapshot state:** record active v0.1 units and current `firewalld` `tailnet` zone ports under `/root/g4-backup/` (`0700`).
2. **Stop and disable v0.1 units:**
   - `systemctl disable --now stfront.service sillytavern.service spm-proxy.service spm-engine.service`
   - As `spm` user: `sudo -u spm XDG_RUNTIME_DIR="/run/user/$(id -u spm)" systemctl --user disable --now spm-postgres.service` and `loginctl disable-linger spm`.
3. **Close port `8000` (owner's OK):**
   - `firewall-cmd --zone=tailnet --remove-port=8000/tcp --permanent && firewall-cmd --reload`
   - Owner removes port `8000` from Tailscale ACL policy (if explicitly listed).
4. **Preserve v0.1 data unread:**
   - `/var/lib/st/data` and `spm`'s Postgres volume stay on disk unread (services stopped) until the owner explicitly removes them after the soak period (Q11).
5. **Watcher & Steward contract update (outside Bailey's repo scope):**
   - Coordinated contract v1.x update (agreed by `nobility/watcher` and `nobility/steward`, routed by the Royal chat) drops the 5 retired v0.1 units (`stfront`, `sillytavern`, `spm-proxy`, `spm-engine`, `spm-postgres`) from the watcher's unit list and steward's restart allowlist so their stopped state does not trigger false alerts or unwanted restarts.
   - **Important ordering:** drop those 5 units from the watcher/steward lists **before** (or atomically with) stopping them in step 2 so Steward never tries to auto-restart retired v0.1 services!

### `check`
1. All 5 v0.1 units (`stfront`, `sillytavern`, `spm-proxy`, `spm-engine`, `spm-postgres`) report `ActiveState=inactive` and `UnitFileState=disabled`.
2. `ss -tln` shows nothing listening on `:8000` (neither tailnet IP nor `127.0.0.1:8000` / `:8001` host-level).
3. `firewall-cmd --zone=tailnet --query-port=8000/tcp` returns non-zero (closed).
4. Probe from another tailnet host to `http://<tailnet-host>:8000` fails (connection refused / filtered).
5. Gatehouse (`443`, `8444`, `8445`, `8446`) and all active Bailey instances pass `inst check`.

---

## 5. Order of Forebuilding F2 (Inner Gatehouse) vs. Closing 8000 (Settles G4 §6 Item 4 -> Q12)

S12-R16 (inner gatehouse, Forebuilding F2) restricts `127.0.0.1:8081` and `127.0.0.1:8082` (and `/etc/gstories/secrets/llm_{chat,embed}.key`) strictly to the forebuilding account.
- **Recommended order:**
  1. Forebuilding **F1** live (scheduler gate running, firewall still permits direct access) + **F3** (Bailey instances routed through F1).
  2. **G4 migration** (move all household members onto Bailey instances, one at a time).
  3. **G4 close 8000** (stop and retire v0.1 `stfront`, `sillytavern`, and shared `spm`).
  4. **Forebuilding F2** (inner gatehouse firewall rule) lands immediately after step 3 (or in the same quiet window).
  - **Why:** landing F2 right after retiring shared `spm` avoids wiring the doomed v0.1 `spm` account through the forebuilding only to decommission it days later, while keeping zero unguarded exposure once all users are on Bailey.
- **Alternative:** land F2 before G4 (requires migrating v0.1 `spm` onto F1 first, per `castle/forebuilding/HANDOFF.md` F1/F2). Brought to the owner as **Q12**.

---

## 6. Verification Checks & Rollback

### Offline tests on `aiserver` (`castle/bailey/tests/test_g4.py`, scratch `BAILEY_TEST_ROOT`, refuses `euid == 0`)
1. `g4_migrate_user.py`: copies only the 7 writable subdirs, skips all 20 RO library folders and `settings.json`, refuses symlinks and path traversal, refuses active target instance, refuses non-empty target without `--force-overwrite`, clears the 7 target subdirs cleanly when `--force-overwrite` is passed, verifies exact manifest SHA-256 match, and proves zero file contents or filenames appear in stdout/stderr/logs — **both on the success path AND on deliberate error paths** (missing source dir, unreadable file `EACCES`, symlink refusal) with canary strings in both file content and filename!
2. `g4_disable_v01_account.py`: atomically disables/re-enables a single handle in `users.json` with backup and zero content/handle leakage.
3. `g4_close_8000.sh apply | check | rollback`: stops/disables all 5 v0.1 units, closes `8000/tcp`, checks stopped state, and cleanly restores on rollback.

### Rollback
- **Before closing 8000 (per-user rollback):** run `g4-disable-v01-account --re-enable <handle>` (restores `"enabled": true` in `/var/lib/st/data/users.json`); user's v0.1 data was never modified or deleted.
- **After closing 8000 (`g4_close_8000.sh rollback`):**
  1. Reopen `8000/tcp` in `firewalld` `tailnet` zone and reload.
  2. Re-enable linger for `spm`, enable and start `spm-postgres.service` (as `spm`), then enable and start `spm-engine`, `spm-proxy`, `sillytavern`, and `stfront`.
  3. Verify v0.1 stack answers on `8000` (all v0.1 SillyTavern folders and Postgres data remain intact on disk).
  4. Note: if Forebuilding F2 (inner gatehouse) has already landed, F2 must also be rolled back (or `spm` wired through F1) before `spm-proxy` can reach `8081`/`8082`.

