# SPM plan C changes: code audit, round 4

2026-12-03. Subject: SPM repository, `git diff 6bae432 9291eec` (round 3 fixes: blocking item 42,
items 43 to 46, 48, 49, 52 and nits; 47, 50 and 51 not attempted). Same three areas, fresh
`security-architect` agents, read-only, working from `git archive` exports with `.env` loading
patched out; none read logs, `.env`, data, chat or card files. All read the writable copies of the
instruction files (sprint 1 has not landed).

**Result: A and C pass with changes; B fails on one blocking item, the test environment.** Last
round's blocking item (the database privilege test) is fixed and survives a mutation.

Test suite on the venv: 2609 passed, 2 world-info tests failed in the full run and pass alone
(ordering). Run by the coordinating session on the image's locked fastapi 0.165.0, starlette
1.10.0 and uvicorn 0.55.0 in a scratch venv (Python 3.14, the image runs 3.13): 2610 passed, one
health test failed in the full run and passes alone on both version sets. So the version gap hides
no behaviour difference the suite can see.

## Audit A: request surface. PASS WITH CHANGES

Fixed: proxy socket-bound check is a module flag only, refuses bare uvicorn and reload workers;
route allow-list refuses included routers, mounts, hosts and websocket routes and asserts the
count; quiet-logging and limit checks in the profile. Should: the engine's socket check is skipped
when `SPM_WORLD_DB=0` (also found by B); each new chat draws two card passes (also found by C); the
profile parses the shadow flag differently from the shadow code, so `y` or `2` passes the profile
and turns shadow on; the engine's privilege check swallows errors. Nits: allow-list checks paths
not methods; the fallback limit variable is not validated; tests still read the repo `.env` and
`config.local.json` in-process; the card-pass test does not reset its limiter.

## Audit B: containment. FAIL

Blocking:
1. **Item 51 not done.** The venv runs older fastapi, starlette and uvicorn than the image locks,
   and items 43, 45 and 48 depend on exactly those libraries. The coordinating session's run on
   the locked versions (above) passed, which is evidence but not the fix: the SPM repository
   should run its suite on what it ships.

Item 42 fixed: SQL extracted from the init script, `COPY ... TO PROGRAM` and `ALTER SYSTEM` refused,
a `CREATEDB` mutation fails the test; gap: statements other than `\gexec` lines in the heredoc are
not run. Should: the engine imports `proxy.main` for its privilege check, which runs the proxy's
profile check, `.env` loading and file handler in the engine, so a tester engine never connects,
retries forever and leaks pools (C reproduced 4 pools in 8 s), and a superuser pool degrades
instead of exiting; the engine's socket check bypass; the proxy's retry path dies silently on a
superuser pool; the compose still passes both database passwords as environment variables. Item 50
(unit files) may wait for sprint 4 as an entry condition of the sprint 4 audit. Nits: the privilege
test's cleanup widens the fixture's `public` schema and uses a fixed password; the admin can still
log in over the socket with its password.

## Audit C: logging and data. PASS WITH CHANGES

Exactly one `turn_finished` per request re-verified on 107 cases, event before `[DONE]` on every
path; `GeneratorExit` recorded as `cancelled`; 422 on the chat route writes an event; the profile
uses the logging code's own parsers. Not done: item 47 (content in main-logger lines, including
several at WARNING that the household's planned level does not remove; docs' fragment lists);
`tester_id` on goal, memory-check, repeat-guard and player-voice events; quiet and impersonate
finish reason and turn; the per-path test. Should: the engine import above (found here first). A
test bug writes subprocess output into the repo's live household `logs/spm_proxy.log` (17 and 1
lines per run; test markers, not chat text). Nit: the event is written after `aclose()`, so a
cancellation during close loses it.

## Resolution

- SPM: fix list appended to the SPM requirements file as items 53 to 60, blocking first.
- Item 51 can close either by the SPM fix (venv installed from the lock, suite rerun) or by the
  owner accepting the coordinating session's run in writing. The fix is minutes; recommended.
- Item 50 moves to the sprint 4 audit as an entry condition; item 47 must land before sprint 3's
  household log change.
- No plan change this round.
