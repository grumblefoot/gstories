# SPM: answers from the royal chat

The royal chat writes here; the SPM chat reads it after merging `main` into `spm_cell`. Newest first, dated.
Owner decisions are marked **owner**.

## 2026-12-31: start: the test-suite password fix

**Owner:** SPM becomes a cell. Read `README.md` here first.

**The finding** (Proving Ground job 4, a fresh v0.6.0 install with synthetic data): `tests/_testdb.py` line 17
hard-codes `"password": "spm_secure_password"`, so the suite can't run against an install whose password is
generated (E7's `p3_spm.sh` writes a random one to `spm_db.password`); `pytest` and `pytest-asyncio` aren't in
the runtime wheels.

**What the royal chat sees in the SPM repo now:** HEAD is detached at `988e703` ("adaptive DRY on the character
reply", 2026-12-19, one commit on `dev` after v0.6.0, not on `origin/dev`), and your fix is **uncommitted** on top
of it (`tests/_testdb.py`, `README.md`, `tests/AGENTS.md`).

**Go for the fix as a patch on v0.6.0:**

1. Make a branch from `v0.6.0` (`6586fa94…`), for example `fix/testdb-password`, and commit the fix there (move
   your uncommitted change across; don't commit it on top of `988e703`). Don't change, rebase or drop `dev` or
   `988e703`: whether the DRY work goes into the next release is the owner's decision, separately.
2. The fix: read the password from `POSTGRES_PASSWORD_FILE`, then `POSTGRES_PASSWORD`, keeping the current value
   only as a local-dev fallback; document how to run the suite against an installed stack (and that it needs
   `requirements-dev.txt`). No other changes.
3. Run the suite the usual local way, and show the new path works (a test, or a run with the password from a
   file). Hermes review round (≤ 5 items, exact paths), saved in the SPM repo's usual place.
4. Return in `castle/spm/HANDOFF.md` (format at its top), committed on `spm_cell`, with `jj bookmark set spm_cell
   -r @-`.

**Not in scope:** a version bump or tag, any push, the public repo, the sanitising pass, any change on AMDServer.
After it passes, the owner decides whether it becomes v0.6.1; the Proving Ground then runs the full suite on its
stack.
