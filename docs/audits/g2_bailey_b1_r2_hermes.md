# D6 review: Bailey B1, round 2 (`a4961d5c`)

Verdict: **LGTM with changes.** All three Round 1 blockers are fixed cleanly and the Round 1 should-fix list is materially addressed. What remains is one small tolerance gap in `delete`, two malformed-input edges, and a few notes. No blockers.

Note on tooling: my read pipeline masked one string at `inst:1311`. I verified by targeted regex probes (count-mode only, nothing printed) that the line is exactly `"--secret", pg_spm...0400,` — a benign podman secret spec, not an embedded secret. No secret is stored in code anywhere in the reviewed files.

## Item 1 — Round 1 blockers 1–3

- Blocker 1 (wrong key paths): fixed. `inst:1127-1134` reads `/etc/gstories/secrets/llm_chat.key` and `llm_embed.key`, checks `is_file()` and non-empty after strip, before the state row is written and before `useradd` (`inst:1166`). No second copy on disk; bytes go only into podman secrets over stdin (`inst:1223-1231`). Test asserts failure before any `useradd` (`test_b1.py:670-677`).
- Blocker 2 (bad `front.json` takes Gatehouse down unnoticed): fixed. `update_front_upstreams` records prior active state (`inst:531-532`), `_wait_front_stable` polls `ActiveState`/`MainPID`/`NRestarts` over `FRONT_SETTLE_S` with ≥2 checks (`inst:473-496`), and recovery is `reset-failed` + `restart` + re-verification in both the restore path (`inst:569-571`) and the keep-reduced path (`inst:581-583`). The Round 1 stub that revived units on any call is replaced by an accurate stub with `delayed_exit78` and a no-op `try-restart` on failed units (`test_b1.py:448-486`), and the exit-78 scenario is tested end-to-end (`test_b1.py:616-628`).
- Blocker 3 (rollback aborts early): fixed. `restart_active_bailey_and_stack` is tolerant at every step, records `rc` and returns it (`b1_build.sh:79-136`); unparseable `instances.json` warns and sets `rc=1` instead of aborting (`b1_build.sh:129-132`); Gatehouse units active before reload are restarted from the snapshot, with an is-enabled fallback (`b1_build.sh:68-77, 99-111`); rollback exits non-zero if any step failed (`b1_build.sh:311-318`). Tested with egress-rules failing plus corrupt JSON (`test_b1.py:961-972`).

## Item 2 — Lifecycle & failure handling

- `stop` (`inst:1346-1386`): state save, front update and both `loginctl`/`systemctl stop` attempts all tolerate errors into an `errors` list, the unit is confirmed inactive (`inst:1378-1379`), and any error raises non-zero (`inst:1381-1383`). `log_event` swallows `OSError` so a full `/var/log` can't block stop (`inst:244-254`). `delete` has the same tolerance (`inst:1001-1099`) and exits non-zero on any tag (`inst:1703-1707`). Tested: stop with front failing keeps the reduced `front.json` and exits non-zero (`test_b1.py:633-642`).
- Freed ports are never re-exposed: stop/delete pass `restore_on_fail=False` (`inst:580-590`), Round 1 item 5 satisfied; the Round 1 ask to confirm this with the Royal chat still stands.
- `start` checks every expected service when `user@` is up and starts only missing ones (`inst:1415-1446`); true no-op requires state `active` and zero missing services. Tested (`test_b1.py:583-600`).
- `run_cmd` has per-call timeouts including `TimeoutExpired` → rc 124 on `check=False` (`inst:257-275`); `with_lock` has a deadline (`inst:1639-1648`); both tested (`test_b1.py:826-856`). `create` cleans up on `BaseException` (`inst:1337-1343`) and SIGTERM becomes `SystemExit` (`inst:1658-1663`), which that handler catches. Missing `instances.json` is an error (`inst:279-280`). `delete` tolerates the missing include after rollback via `allow_missing_include=True` (`inst:1067-1070`, `380-402`), tested at `test_b1.py:742-751`.

## Item 3 — Host/network safety

- `b1_build.sh` patches to a temp file first (refusing already-patched input), then takes a fresh backup on every apply (`b1_build.sh:214-221`), so a stale-backup rollback is impossible; missing backup on rollback exits 1 loudly (`b1_build.sh:307-310`). `ensure_dir_if_missing` only creates missing dirs and never re-modes existing ones (`b1_build.sh:59-66`). Dead-man's switch is armed before the live `egress.nft` is replaced (`b1_build.sh:272-279`).
- `uds-relay.py`: client EOF/error now cancels the pending pump and `transport.abort()`s the proxy UDS immediately (`uds-relay.py:105-118`); clean proxy EOF still flushes before closing. Verified by the abort test against a real UDS server (`test_b1.py:273-280`).
- Pod line uses bare `-T,8081,-T,8082` (`inst:643`); shebang is `#!/usr/bin/python3 -I` (`inst:1`, asserted at `test_b1.py:49-50`); unknown command is logged as the fixed word `unknown_command` with no user text in the record (`inst:1723`).

## Item 4 — Audit & tests

- `inst check` now flags extra live entries (`inst:1614-1617`), missing entries per row (`inst:1604-1608`), exact `egress.bailey.nft` match (`inst:1535-1541`), `nft -c -f`, subuid overlaps/multiples, orphans, stuck rows, drop-in presence. `delete` reports `nft delete element` failures (`inst:1055-1056, 1064-1065`). `stopped` rows count as expected members, consistent with `render_egress_bailey` (`inst:365-366`). All mismatch cases tested (`test_b1.py:753-786`).
- `test_b1.py` refuses to run as root at import (`test_b1.py:23-24`); every artifact path is under `BAILEY_TEST_ROOT` and every privileged command is PATH-stubbed; the `is_root`-only steps (`restorecon`, `chown`, the `spm` branch in b1_build) are correctly skipped in non-root tests. All Round 1 item-12 gaps are covered (uid collision, journal-before-userdel, stop with failing front, check mismatches, failed-create cleanup, both `nft -c` paths, active-only restart list, dead-man armed, relay disconnect).

## Remaining should-fix

1. `inst:1049-1051` — the only unguarded `shutil.rmtree` in `_delete_unlocked` (drop-in dir). An `OSError` here escapes before home removal, leaving the account's secrets on disk and aborting the rest of delete. Every other destructive step is try/except-and-tag; wrap this one the same way. (Contrast `inst:1075-1078`.)
2. `inst:1359` and `inst:1402` — `uid = int(row["uid"])` raises `TypeError` on a malformed row with `uid=None` (states `stopped`/`active` are not validated to carry a uid at `inst:288-292`). Exit is still non-zero (uncaught traceback), but `stop` would die before attempting to stop anything. Validate in `load_instances` or guard here.
3. `inst:1337-1343` + `inst:1038-1059` — the uid-collision path (`inst:1186-1189`): create refuses, then cleanup runs uid-keyed destructive steps (stop `user@<uid>`, drop-in removal, journal purge) on a uid another row still records, because passwd ownership points at the new account. Only reachable when `instances.json` was already inconsistent, but the cleanup pass should skip uid-based steps if another live row holds the same uid.

## Notes

- After a rollback, `check-egress.sh` ExecStartPre fails for active Bailey users (sets are gone with the restored `egress.nft`), so `user@<uid>` starts fail and rollback exits non-zero with warnings. Fail-closed and loud — acceptable, but operators should know rollback "with errors" is the expected outcome while users exist.
- Two patch sources (Round 1 note): the test now asserts both the `.patch` and the embedded generator contain the same seven Bailey rule lines (`test_b1.py:56-105`), but they target different baselines (pre-G1 h1 file vs. post-G1 anchor) and are not byte-compared. Partially addressed; fine to ship.
- Unverified (no shell available, read-only): file hashes vs `a4961d5c`, test execution, and all systemd/quadlet/pasta behavior — Elephant/owner to run. One runtime caveat to verify on the pinned podman: the curated library mounts contain spaces (e.g. `User Avatars`, `inst:60-81`) and are rendered into `Volume=` lines unquoted (`inst:873-874`); confirm the pinned Quadlet treats spaces inside a value as literal rather than word-splitting.

Bottom line: merge after fixing item 1 above (one-line try/except); items 2–3 are hardening worth doing in the same pass.
