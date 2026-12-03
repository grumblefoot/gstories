# SPM plan C changes: code audit, round 1

2026-12-02. Subject: SPM repository, `git diff 0242120 b1d61cb` (commits `4ab93b9`, `b1d61cb`,
28 files), against `plan_C_spm_requirements_2026-12-02.md` items 1 to 13 and plan C rev 7.
Three `security-architect` agents, read-only, split by area. None read logs, `.env`, data, chat or
card files. Each read the writable copies of `~/.claude/CLAUDE.md` and gstories `AGENTS.md`
(sprint 1 has not landed; see section 8).

**Result: all three FAIL.** Five blocking findings, all small fixes. Plan C itself had one
contradiction and several gaps, fixed in rev 8.

Test suite: 59 failures in a plain run, because the test harness relied on the removed default
database password. With the test password supplied, 2593 pass and one fails only in a full run
(`test_bulk_import_never_contains_system_messages`; passes alone), most likely the new bulk-import
limiter keeping state between tests.

## Audit A: request surface

Blocking:
1. **Negative `max_tokens` passes the clamp** (`routes.py` clamp only lowers values above the cap).
   `-1` reaches the model server, which reads it as unlimited. Fix: anything outside 1..cap becomes
   the cap; plan side, a fixed `-n` on the tester's chat server (rev 8, 4.4).
2. **Backend error text reaches the client inside a streamed 200** and on the quiet/impersonate
   path's 409 and 502 bodies (four sites, plus the budget-refusal notice). nginx cannot intercept a
   200. Fix: fixed notice strings; exception to the logger only.

Should: 422 validation bodies echo the input (fixed handler; plan adds 401, 403, 415, 422 to
`error_page`); `/docs`, `/openapi.json`, `/`, `/health` and the memory/import maintenance routes stay
mounted with the admin flag off; socket directory created by SPM with default modes; several knobs
fail open when unset or mistyped (a single tester profile switch); card-intake pre-calls uncapped
per tester and their sets unbounded; the new opt-in CORS is safe by default but accepts `*` and
allows `X-SPM-User` and `Authorization` (irrelevant behind plan C's nginx). Nits: `stop` list size;
limiter keys never expire.

Verified: admin router and UI absent with the flag off; model lock and clamp run before every use;
`n`, `best_of` and other fields dropped; internal pre-calls have fixed caps; debug headers off by
default; the plan's header list is correct.

## Audit B: containment

Blocking:
1. **Container Postgres trusts every socket connection as superuser.** The image's defaults: local
   trust and a superuser bootstrap user, which the compose names `spm_user`. A compromised SPM gets
   `COPY ... TO PROGRAM`. Fix: initialise with password socket auth and network auth rejected, an
   admin bootstrap role, a separate least-privilege `spm` role, extensions created by the admin
   (rev 8, 4.3).
2. **The Quadlet layout puts SPM on `Network=host`**, contradicting rev 7's private loopback, and
   names Lemonade as the tester backend. Rev 7 itself said both. Fix: one named namespace joined by
   the `llm-t` units and SPM (rev 8, 4.3).

Should: admin password file fails open when missing or empty; no strict socket-only mode, so each
unset variable silently falls back to TCP (including the household engine and database ports); the
embedding key cannot come from a file; uvicorn sets sockets `0666` and SPM creates a missing socket
directory with default modes; the world engine still allows passwordless TCP; the layout doc lacks
`Exec=`, the uid map, the socket directory owner, writable volumes and limits; Python dependencies
are not hash-pinned. Nits: loopback rewrite defaults on in the image; secret reader accepts
world-readable files and symlinks; engine ignores the console switch; leftover `EXPOSE`.

Verified: no TCP listener when socket paths are set; TCP without password refused; the weak
default is gone from code, examples and compose; `spm init --existing` needs no superuser;
backend key goes only to the backend origin; no SSRF path from `/v1`; image digests match.

## Audit C: logging and data

Blocking:
1. **Only 3 of 12 event codes are ever emitted.** No `turn_finished` on either path; backend errors
   only on the non-streaming path. The digest's per-key cross-check against the front door would
   flag every request. Fix: emit every code on both reply paths, with a test counting events after
   one streaming and one non-streaming turn.

Should: with the console switch off, records still reach stderr through Python's fallback handler
unless SPM is started as `python -m proxy.main`, and the world engine ignores the switch; the
launcher prints `.out` tails on failed health checks; SPM's docs claim no prose on disk at WARNING,
which is false (475 log calls at INFO and above; card-rule text, claim excerpts, goal text, names
and backend error text among them); event writer schema gaps (trailing newline accepted, NaN and
huge ints, rejected values echoed in exceptions that escape the "fail-open" writer, file created
with umask modes). Nits: a typo in the content log level falls back to INFO; uvicorn tracebacks
logged twice; 409/streamed error text (see A2).

Owner-relevant: the household instance's logging defaults did not change (set
`SPM_CONTENT_LOG_LEVEL=WARNING` in its `.env` in sprint 3); the bulk-import cap of 6 per hour now
applies to the household too; the household SPM now refuses to start without a database password;
`spm_proxy.out` and `spm_engine.out` grow without rotation.

Verified: content loggers replace every former marker; console handler and `basicConfig` gone
under the container entry point; event key and enum allow-lists, type checks and JSON escaping
hold; one line per event; reopen per event permits rotation; main-path error bodies fixed.

## Resolution

- SPM: fix list appended to the SPM requirements file as items 14 to 29, blocking first.
- Plan C rev 8: named namespace for both shapes; container Postgres initialisation and roles;
  `error_page` codes; in-stream errors as an SPM requirement; tester profile switch; `-n` on the
  chat server; quiet/impersonate accepted as plain model access; `.out` files on the wipe list;
  container log driver and `Exec=`; household log stays attacker text; sprint 3 and 4 rows updated.
- Next: SPM team fixes, then a round 2 code audit of the new diff. Rev 8's plan changes ride with
  the next plan audit round.
