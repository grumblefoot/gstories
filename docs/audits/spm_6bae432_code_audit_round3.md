# SPM plan C changes: code audit, round 3

2026-12-03. Subject: SPM repository, `git diff a5c8e4e 6bae432` (round 2 fixes, items 30 to 40 and
nits), against the round 2 fix list and plan C rev 8. Same three areas, fresh `security-architect`
agents, read-only; none read logs, `.env`, data, chat or card files. All read the writable copies
of the instruction files (sprint 1 has not landed).

**Result: A and C pass with changes; B fails on one blocking finding, a missing test.** Both round 2
blocking items are fixed in code. Full suite: 2606 passed, none failed.

## Audit A: request surface. PASS WITH CHANGES

Fixed: unknown profile refused at import; profile validated at import and in the lifespan; `/` and
backend model names gone in the profile; trailing-slash redirect off; cap bounded; invalid CORS
refused; intake stream fixed text; `X-SPM-User-Turns` parsing; clamp verified through validation.

Should: the card-pass limiter is still checked only where it skips the wait, so seed and rule
extraction still run on every new chat (item 32 not fixed); the route checks in the profile and
its test cannot see included routers, so an admin router added later would pass both; the
socket-bound flag is never required (also found by B). Nits: profile parses the shadow and
no-create flags differently from the code that uses them; a non-numeric card-pass limit passes;
the profile test subprocess reads the owner's repo `.env`; the "LRU" is still not one.

## Audit B: containment. FAIL

Blocking:
1. **No test that the SPM role cannot run `COPY ... TO PROGRAM` or `ALTER SYSTEM`** (item 30). The
   control is in place: no admin password fallback, `env_file` removed, the admin password never
   reaches the SPM container, `NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT`, network login by the
   admin rejected, `\getenv`. Without the test a later edit to the init script passes the suite.

Should: socket-bound flag dead code, and an environment variable anyone writing the unit can set;
init script cannot read the SPM password from a file and the admin password reaches Postgres as an
environment variable; the layout doc is git-ignored, names its units differently from the plan,
adds an engine container with nothing specified, and keeps both secrets mounted in the running
Postgres unit; a one-id uid map cannot hold the images' root-owned files; relabelling an
append-only event log fails; the privilege check fails silently on the retry path and the engine
has none; item 41 not done (tests run on older fastapi, starlette and uvicorn than the image).
Nits: the secret reader hangs on a FIFO and can double-close a descriptor; relative paths resolve
symlinks; a missing `pg_hba.conf` skips the reject line silently; the compose Postgres does not pin
`log_min_error_statement`; the image's default command still runs the launcher.

## Audit C: logging and data. PASS WITH CHANGES

Fixed, reproduced on 41 paths: exactly one `turn_finished` per request, before `[DONE]`, turn
clamped, intake event on both paths, token counts where known. Engine logging holds with console
off; excepthooks, `raiseExceptions`, refusal when the file handler cannot attach and uvicorn
propagation all hold; event writer catches everything and counts it.

Should: a disconnect while a write is blocked is recorded as `error`, not `cancelled`; the event
test covers 4 of the paths; the tester profile does not require console off or content logging at
WARNING; content still logged at INFO and above in the main logger (goal text, a secret's text and
evidence, thread and scene text, card rule text, 160 characters of the system message, the
player's introduced name) and the docs' fragment lists are unchanged. Partly fixed: the `.out`
tail check still reads the launcher's environment; goal, memory-check, repeat-guard and
player-voice events carry no tester id. Nits: a 422 writes no `turn_finished` (the digest must
exclude it, or the handler writes one); quiet and impersonate always report `stop`; backend
overflow text at ERROR; raw `X-SPM-Gen-Type` at INFO; a test writes its marker into the household
`logs/` directory.

## Resolution

- SPM: fix list appended to the SPM requirements file as items 42 to 52, blocking first.
- Plan C rev 8, same revision: the container shape names the engine container and an init
  one-shot; the long-running Postgres unit mounts no secret; a 65536-id map; the event log is
  labelled before `chattr +a`.
- Next: round 4. B passing would put all three areas at pass or pass with changes, which meets the
  gate for the SPM code; the open "should" items stay on the list for sprint 4.
