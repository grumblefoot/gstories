W1.4 review (Hermes, round 1) — security-architect lens, verified against the files listed in the brief.

## Verdict: LGTM with minor notes

No blocking findings. All five brief items verified in-file; notes below are non-blocking.

## 1. cgroup2 mapping & symlink/size safety — PASS

Verified in `nobility/watcher/w1/gsmon-status`:

- `_read_cgroup_populated` (567–585): rejects symlinked unit dir (573–574), delegates the file read to `read_regular_bytes` (241–265) which opens `O_NOFOLLOW` (242), enforces `S_ISREG` (246–247), enforces the 512 B cap both via `fstat` size and a hard read-loop bound `min(65536, max_bytes - total + 1)` (253–258) — correct even for real cgroup2 files whose `st_size` is 0. Strict ASCII decode + anchored `^populated ([01])\Z` regex (56, 580–585); missing field raises `ValueError`.
- Every ANSWERS row implemented (588–629): populated 1 → `active`/`running` (617–618); populated 0 → `inactive`/`dead` (619–620); unit absent while `user@<uid>.service` populated 1 → `inactive`/`dead` (624–626); `spm` user absent → `not-found`/`dead` (604–605); anything else — permission error, symlink, oversize, malformed, manager absent or populated 0 — fails closed to `failed`/`unknown` (627–629). `restarts: 0` on every path, with the rationale documented (598–599), answering ANSWERS' "say what it reports" ask.

Note (non-blocking): the symlink check guards only the final directory component plus `O_NOFOLLOW` on the file; intermediate components (`user.slice`, `user@<uid>.service`) rely on `/sys/fs/cgroup` being a root-owned kernel mount. That is a sound assumption — anyone who can relabel/rename there is already root.

## 2. No user D-Bus / no `spm` subprocess — PASS

`query_spm_postgres` takes `_runner` but never uses it (589); the only call site is `collect_units` → `query_spm_postgres(cgroup_root=...)` (708), pure file reads. Grep over `gsmon-status` for `--user`, `runuser`, `setuid`, `sudo` finds only the explanatory comment (596) and unrelated field names (114, 121). `gsmon-status.service` runs `User=root` with `NoNewPrivileges=yes` unchanged (`w1/gsmon-status.service:7,21`) — no unit, SELinux, or NNP changes in this increment. Belief (not verified here): a root `unconfined_service_t` service reading cgroup2 files needs no new policy; any surprise AVC will surface in the rehearsal window's 0-AVCs check.

## 3. `w1_build.sh check` — PASS

- Gating: `do_check` runs the `--require-spm-active` validation only when `getent passwd spm` and `/var/lib/systemd/linger/spm` both hold (w1_build.sh:399–405), calling `err` when `spm-postgres.active != "active"` — exactly the ANSWERS ask (item 3), and it closes the W1 rollback gap inside `check` itself.
- Robustness: `d["units"].get("spm-postgres", {}).get("active")` (line 135) handles missing/None/non-dict values by failing — via `AttributeError`/`KeyError` traceback → non-zero exit → `err`. Fail-closed, so safe; the raw traceback instead of a clean assert message is cosmetic only.

## 4. Tests — PASS

`tests/test_w1.py` covers all requested cases: every mapping row (310–356), `spm` absent → `not-found` (358–367), malformed (369–377), symlinked `cgroup.events` (379–389), oversize (391–399), EACCES (401–415), a live-kernel smoke test (417–420), `Access denied` exit 1 → `failed` (423–431), `collect_units` asserts exactly 3 runner calls and `assert not any("--user" in c ...)` (707–710), and `validate_status_json --require-spm-active` pass/fail across `active`/`failed`/`inactive`/`not-found` plus stale/egress negatives (1137–1175).

Minor gaps (non-blocking): no test for "unit dir exists but `cgroup.events` missing" (falls through to the manager check → `inactive`/`dead` when manager populated); no test for `--require-spm-active` against a document missing the `units` key entirely (behavior is fail-closed traceback).

## 5. SPEC.md §9 — PASS

SPEC.md:934–941 records `2746` bytes, `openssh-server 10.6p1`, `time_sync` 2 ms, `check` 30/30, 0 AVCs, the rollback cause, the W1.4 cgroup2 fix with the exact path and the `restarts=0` rationale, and explicitly defers GPU/CPU sensor labels to the next window. Numbers only — no secrets or IPs. Matches the ANSWERS addendum (ANSWERS.md:44–45).

## Notes for the rehearsal window (carry-forward, not blockers)

1. `app.slice` is hardcoded (gsmon-status:613); ANSWERS said "likely app.slice, confirm." If Quadlet lands the unit in another slice, a running unit reads `inactive/dead` — a wrong-direction misreport — but the new `--require-spm-active` check will fail loudly, so it is caught, not silent. Confirm on AMDServer/Proving Ground.
2. Using manager `populated == 1` as the proxy for "user@ is active" is a deliberate, conservative reading of the mapping (manager absent/populated-0 → `failed`, tests 340–356). Consistent with "anything odd → failed."
3. `not-found` vs `failed` distinction now rests solely on `pwd.getpwnam` (604–607); if NSS itself errors, it correctly lands in `failed`.
