# SPM plan C changes: code audit, round 2

2026-12-02. Subject: SPM repository, `git diff b1d61cb a5c8e4e` (the round 1 fixes, items 14 to 29
and nits), against the fix list and plan C rev 8. Same three areas as round 1, fresh
`security-architect` agents, read-only; none read logs, `.env`, data, chat or card files. All read
the writable copies of the instruction files (sprint 1 has not landed).

**Result: A passes with changes; B and C fail, one blocking finding each.** Far fewer findings
than round 1.

Test suite: runs without a password workaround now. 2601 pass, one 5 ms timing test failed under
load in the full run and passes when rerun.

## Audit A: request surface. PASS WITH CHANGES

Items 14 (clamp), 15 (fixed error text), 20 (fixed 422/404/405 bodies) and the CORS and limiter
nits are fixed and verified in-process. Item 19 (tester profile) refuses every wrong value tried
before serving, and leaves only `/`, `/health` and the two chat routes; item 27 partly fixed.

Should: the card-intake limiter skips only the wait, not the seed and rule-extraction model calls,
and defaults to unlimited; an unknown or misspelt `SPM_PROFILE` silently runs household defaults
and the check runs only in the lifespan; the profile test builds its own app instead of importing
`proxy.main`. Nits: `/` shows hardware tier in the tester profile; SPM's `/v1/models` lists backend
names; trailing-slash redirect; no upper bound on the cap; invalid CORS values ignored, not refused;
the intake stream still sends exception detail; the "LRU" evicts arbitrary members.

## Audit B: containment. FAIL

Blocking:
1. **The compose gives the database superuser the SPM role's password by default.**
   `POSTGRES_ADMIN_PASSWORD` falls back to `POSTGRES_PASSWORD` and is documented nowhere; network
   auth is scram, not reject; `env_file` copies `.env`, admin password included, into the SPM
   container. A compromised SPM logs in as superuser: round 1's finding again. Fix: separate admin
   secret, no fallback, to the Postgres container only; superuser local only; init refuses equal
   users; a test that the SPM role cannot run `COPY ... TO PROGRAM`.

Should: layout socket directory owned by root, which SPM cannot use and its own check refuses;
podman secrets default to 0444, which the tester profile refuses, and the two Postgres passwords are
not distinguished; `EMBEDDING_API_KEY_FILE` missing from the layout, so embeddings silently fall
back; no superuser check at startup for old volumes; the profile does not check that SPM actually
bound through its own socket code (bare uvicorn bypasses it); the engine has no profile gate;
private SELinux labels on shared directories and a uid map that leaves out the Postgres uid, so the
stack would not start; the init script puts the SPM password on psql's command line. Nits: layout
names differ from the plan's; silent skip of the socket chmod; secret reader follows symlinks; the
shadow check fails open; "append-only" event log needs `chattr +a`; a test reads a git-ignored doc.

Items 18, 21, 26 and 29 fixed; 17, 19 (socket part), 22 and 28 partly. Hash-pinned lock verified
complete, but it pins newer fastapi and uvicorn than the venv the tests run in.

## Audit C: logging and data. FAIL

Blocking:
1. **Not every request ends with exactly one `turn_finished`.** No event on client disconnect
   mid-stream (SillyTavern's Stop and swipe), non-stream queue-full, any 500, quiet and impersonate,
   and the blackout return; a huge `X-SPM-User-Turns` value makes the event fail validation; the
   streaming event is written after `[DONE]`. The digest's per-key cross-check would still raise
   daily false alarms. Fix: one `try/finally` per request with a finish-reason flag (default
   `error`, `cancelled` added), turn clamped not dropped, a test asserting exactly one event per
   path.

Should: the world engine's console switch does not hold (its first log call installs a stderr
handler); handler failures and thread exceptions still print to stderr; content-bearing log lines
remain (card-rule text, goal text, erosion evidence, backend error text, the player's introduced
name) and the docs' fragment list is wrong; the event writer lets `OverflowError`, `TypeError` and
`AttributeError` escape, its error count is shown nowhere, and the tester profile does not require
the event log path, no-create mode or a fixed hash salt. Nits: floats and `True` accepted in integer
fields; `.out` tail printing reads the wrong environment; uvicorn lines logged twice; goal and
memory-check events carry no tester id.

Items 23, 24 partly fixed; 25 mostly; the level-typo nit fixed.

## Resolution

- SPM: fix list appended to the SPM requirements file as items 30 to 41 plus nits, blocking first.
- Plan C rev 8, same revision: SPM runs as `python -m proxy.main`, not bare uvicorn or the launcher;
  separate admin and SPM Postgres secrets, each mounted only where needed, mode 0400; names follow
  the plan.
- Next: round 3 code audit after the SPM fixes. If B and C come back clean, the SPM side meets the
  gate; the plan side still needs its own round on rev 8.
