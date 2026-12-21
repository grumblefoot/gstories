# Fix brief 1: plan E step 7a, front filter and SillyTavern scripts (for the builder)

Date 2026-12-20. Written by the elephant (this repo's Claude chat) after its after-the-fact review of
the build, `docs/audits/plan_E7a_build_review_claude.md`, and revised after an outside review of
this brief (`docs/audits/plan_E7a_fix1_review_gemini.md`, ready with changes, all folded in). Read
the build review first; finding numbers
below are its numbers. The build brief's rules (`docs/plans/07_plan_E7a_build_brief.md`, "Rules
you inherit") all still apply, including path-only commits and the E-D4 reading rule. The plan is
rev 4.8 and S3 is 0.5 (new requirement S3-R20).

**The service stays up** during this work (owner, 2026-12-20): household and testers keep using
it. Restart `stfront` and SillyTavern only briefly, and say in `~/AGENT.md` when you do. Until fix
B is deployed, nobody runs `st_add_content.sh`.

## Order and stops

| Step | What | Stop |
|---|---|---|
| A | `stfront.py` request framing (findings 1, 5, 6) + offline tests | **STOP A:** tests pass on aiserver; show the elephant the diff and test output **before deploying** |
| B | `st_add_content.sh` (finding 2) | with A's stop |
| C | deploy A and B to AMDServer; run the live probes below | **STOP C:** probe results |
| D | Layer 2 lock list and symlink safety (findings 3, 4) | **STOP D:** writability table for every user folder |
| E | record: expression record rows, deviations, `~/AGENT.md` status | report |

Do one stop at a time and wait for the elephant's answer before moving on.

## A. `stfront.py`: one unambiguous request per connection (S3-R20)

Change `handle_client` and `pump_body`, and keep everything else as it is: allowlist matching, raw-path
forwarding, header stripping and streaming replies. Before the allowlist check, refuse with
the generic 404 and close the connection when any of these is true:
1. any `Transfer-Encoding` header, whatever its value (browsers and SillyTavern send
   `Content-Length`). Delete the chunked branch of `pump_body`.
2. more than one `Content-Length`, `Content-Type`, `Host` or `Transfer-Encoding` header
   (compare names case-insensitively).
3. a `Content-Length` value that isn't 1 to 10 ASCII digits after removing spaces and tabs at
   either end (the only trimming the standard allows). `int()` alone accepts `+5` and `5_0`, so use
   `re.fullmatch(rb"[0-9]{1,10}", v)`. Test with `+5`, `-5`, `5_0`, `5 0` and `0x5`.
4. a `Content-Length` above a cap (`MAX_BODY_BYTES`, default 32 MiB; record what you set and why).
5. GET or HEAD with a `Content-Length` other than 0.
6. bytes beyond the declared body: if `initial_body` is longer than `Content-Length` (or non-empty
   with no `Content-Length`), refuse. Forward exactly `Content-Length` bytes and never more.
7. malformed lines: a header line starting with a space or tab (obs-fold); a header name that is
   empty, has whitespace (including before the colon), or holds any character outside the RFC 9110
   token set; a bare LF or bare CR where CRLF is required; NUL or another control character
   anywhere in the request line (query string included) or in a header value. Today
   `read_http_head` trims names and values with `strip()` (`stfront.py:170-171`). Stop trimming
   names, and trim only spaces and tabs from values.
8. a GET path containing `%25` (finding 6: SillyTavern decodes some paths twice).
9. any `Expect` header. Forwarding `Expect: 100-continue` stalls the client until a timeout.

If the client's body ends early (fewer bytes than `Content-Length`), close the upstream connection
without completing the request. Fix `HOP_BY_HOP`: the header is `trailer`, not `trailers`.

Also:
- **Timeouts and caps (finding 6):** the request head must arrive within 15 s. While the body is
  read, each read may wait at most 30 s. Cap concurrent connections **per listener**: one cap for
  the 8000 listeners and a separate one for 5051, so a flood on 8000 never blocks SillyTavern's own
  calls to SPM. When a listener is full, close the new connection at once; don't queue it
  (`asyncio.Semaphore` waits by default). Streaming replies keep their long timeout.
- **Errors:** any parse error, `ValueError` included, ends in the generic 404 or a closed
  connection, never a traceback.
- **Allowlist:** remove the `/worlds/` GET prefix (it matches no 1.20.1 route) and record that
  in the allowlist file's notes.
- **Tests:** a new `amdserver/e7/test_stfront.py`, using the standard library only (`unittest`
  and `asyncio`). It starts stfront against a fake upstream that records the exact bytes it
  receives, and covers:
  - each of rules 1 to 8 is refused, and the fake upstream receives **zero bytes**;
  - a chunked `POST /api/ping` with a second request hidden after `0\r\n\r\n` is refused, and the
    upstream receives zero bytes;
  - a POST with `Content-Length: N` followed by extra bytes is refused;
  - a valid POST: the upstream receives exactly one request line, the same raw path, and exactly
    N body bytes;
  - a valid streamed reply is passed through in pieces (the fake upstream sends slowly);
  - a full listener closes new connections at once, and a slow head is closed after its time
    limit (the 70-connection test lives here, never on the live service);
  - the existing allowlist and path-variant refusals still hold (case, `%2f`, `..`, trailing slash).

  Run it with `python3 -m unittest amdserver/e7/test_stfront.py`. Show the output at STOP A.

## B. `st_add_content.sh`: no shell parsing of names (finding 2)

- `USER_HANDLE` must match `^[a-z0-9-]{1,32}$`, and `SUBDIR` must be one of a fixed list
  (`characters`, `worlds`, `backgrounds`, `User Avatars`, ...: the folders the plan lets the
  admin add to).
- The script takes a content-type key (for example `avatars`) and the remote script maps it to the
  folder (`User Avatars`), so no folder name with a space crosses ssh. Remove `presets`: it isn't
  a 1.20.1 folder.
- Install under a safe name: `<sha256 first 16 hex>.<ext>`, where the extension is the file's
  own, lowercased and checked against the allowed extensions for that key. The original name is
  never sent to AMDServer; record it only in the local log on aiserver.
- Send nothing user-derived on the ssh command line. Drop `scp` (it misreads local names with `:`
  or a leading `-`): stream the file bytes over the ssh session's stdin to a `mktemp -d` folder in
  the admin's home, and pass the checked handle, key and hash as fixed-format arguments.
- On AMDServer, refuse when the user root, the destination folder or the target file is a symlink.
- Tests:
  - locally, run the exact remote command string the script would send through `bash -c`, with a
    file named `a$(touch /tmp/stfix_canary).png` and one with a space in its name. The canary must
    not appear, and the name must never reach the string;
  - one live run with the `avatars` key on the admin's own test account, then remove the file.

## C. Deploy and live probes (STOP C)

Keep the current `stfront.py` and allowlist beside the new ones as a rollback copy (restore
and restart if anything breaks for the household). Deploy `stfront.py` and the allowlist to
AMDServer, restart `stfront`, and confirm SillyTavern still
loads and streams a chat over `127.0.0.1:8000`. Then send raw requests to `127.0.0.1:8000` over the
SSH session (`printf ... | nc` or a small Python socket script kept in `amdserver/e7/`):
- chunked POST with a hidden second request → refused;
- duplicate `Content-Length`, duplicate `Content-Type` (`application/json` then
  `multipart/form-data`), duplicate `Host` → refused;
- `Content-Length: +5`, `-5`, `5_0`, `5 0` → refused;
- an `Expect: 100-continue` header, and a header name with a space before the colon → refused;
- a POST with extra bytes after the body → refused;
- GET with `%252e%252e` → refused;
(The connection-cap test runs only offline, in `test_stfront.py`, so the household is never locked
out.)

Report each probe as a request summary plus a status code, never as response bodies.

## D. Layer 2: lock what 1.20.1 actually has (findings 3, 4)

- At the data root, skip every entry starting with `_` (`_uploads`, which stays locked as now,
  `_storage`, `_cache`, `_webpack`, `_errors`, `_css`) and `backups`. Only real user folders get
  the per-user lock. Today `_cache` is wrongly treated as a user folder: undo what was done to it
  and report what you found.
- Remove the stale folders the old wrong names created (`presets`, `MovingUI`, `Instruct`,
  `Context`, `SysPrompt`, `user files`, `user images`) with `rmdir`, only if empty. Report any
  that aren't empty and leave them.
- Rewrite `st-lock-content.sh` so that its read-only list is **every folder in 1.20.1's
  `USER_DIRECTORY_TEMPLATE`** (`src/constants.js`), minus an explicit writable set:
  - `chats`
  - `group chats`
  - `backups`
  - `thumbnails`, `thumbnails/bg`, `thumbnails/avatar`, `thumbnails/persona`

  `vectors` stays read-only: SillyTavern's own vector storage isn't used, since SPM does memory.
  If SillyTavern then fails, report it instead of unlocking. Fix the names: `movingUI`,
  `instruct`, `context`, `sysprompt`, `reasoning`, `user/files`, `user/images`,
  `user/workflows`. Remove `presets`, which isn't a SillyTavern folder.
- **Symlinks (finding 4):**
  - Before changing a target, the lock script refuses it if it is a symlink, or if its realpath
    differs from its path. Use `chown -h`/`--no-dereference` and `chmod` only on checked paths.
  - In `p4_setup_accounts.sh`, read and write `settings.json` only as `st` (`runuser -u st --`),
    and refuse if the user folder or the file is a symlink. The file stays owned by `st`. Never
    copy the user folder's owner onto it, as `os.stat(user_dir)` does today: after the parent
    change below, that would make it `amdserveradmin`'s, and SillyTavern's atomic save would fail.
- **Parents:** make `/var/lib/st/data` and each user's root folder `amdserveradmin:st 1770`
  (sticky, no setgid). Then `st` can't rename the locked folders aside, but can still create and
  replace its own files: `settings.json`, `stats.json`, `secrets.json`, `content.log` and the
  `_storage`, `_cache` and `_webpack` contents. Check that atomic settings saves and account creation
  still work, using the admin's own test account only: start, save settings from the UI, restart.
  If they don't, report and put the parents back as they were.
- **STOP D check:** for every user, run `sudo -u st test -w` on every folder in the template, the user
  root, `settings.json` and the data root's `_uploads`. Report a table: folder, expected (rw or
  ro), actual. Every row must match. Then repeat P4-layer2-direct-8001 on the admin's test account
  only, the direct JSON writes to `/api/files/upload` and `/api/images/upload` included: each must
  fail with EACCES.

## E. Records

- Expression record: new rows for STOP A, C and D, with checks named after S3-C14 and S5-C4. Remove
  the `/worlds/` prefix note. Add deviations if any rule couldn't be met as written.
- `~/AGENT.md` status entry, and its repo mirror.
- Commit scripts and records by path, with small described changes. Commit no plan or spec text:
  the elephant owns those.
