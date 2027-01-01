Review complete. All three source files read as specified; findings below.

**Verdict: LGTM with minor notes**

**Item 1 — adjtimex read + upper-bound semantics: accurate.**
- SPEC.md:207–212 describes the read as read-only `adjtimex(2)` with `modes=0`; `_read_kernel_timex` (gsmon-status:1295–1306) sets `tx.modes = 0`, calls `libc.adjtimex` directly via ctypes, no subprocess — matches, including the stated rationale (NoNewPrivileges / no SELinux `nnp_transition`).
- `offset_ms` as non-negative upper bound: gsmon-status:1320–1323 computes `est_us = max(abs(offset_us), max(0, esterror))` then rounds to ms. Non-negative is guaranteed, and `>= |measured offset|`, so it errs high exactly as the ANSWERS note (lines 12–14) requires. `null` when unsynced matches lines 1316 and 1319 (and the exception path 1326).

**Item 2 — rtcsync note: present.** SPEC.md:211–212 carries "and `synced` requires chrony's `rtcsync` to clear `STA_UNSYNC`", satisfying the ANSWERS ask ("note that it needs chrony's `rtcsync`"), and consistent with the code's `not bool(status & TIMEX_STA_UNSYNC)` gate (gsmon-status:1317, constant at line 42).

**Item 3 — wording vs. implementation and the 1000 ms alert: no contradictions.** The alert condition `time_sync.synced == false or |offset_ms| > 1000` exists in SPEC.md, and since `offset_ms >= |measured offset|` and errors high, the alert can over-fire but never under-fire — "still fires safely" is a fair characterization. The `synced == false` disjunct cleanly covers the `null` case (no numeric comparison on `null` needed).

Minor notes (non-blocking):
1. Brief line-reference slip, not a spec error: the brief cites line 322 for `|offset_ms| > 1000`, but that text is at SPEC.md lines 326–327; line 322 is the drop_service/kernel_mcast non-latch list. Content of the check itself matches.
2. SPEC's `max(|offset|, esterror)` omits two implementation details: the code clamps negative `esterror` to 0 before the max (gsmon-status:1321), and saturates the result at ±86,400,000 ms (`MAX_OFFSET_MS`, line 39 / 1323). Both are benign edge guards; the lower clamp is unreachable since the value is already non-negative. Fine to leave out of a one-sentence note.
3. `synced` in code is `(ret != TIME_ERROR) and not (status & STA_UNSYNC)` (line 1317); SPEC mentions only `STA_UNSYNC`. This is a fair simplification since the kernel returns `TIME_ERROR` precisely when the clock is unsynced, but worth knowing if the spec is ever tightened.
4. Because `offset_ms` is now always non-negative, the `|offset_ms|` in the alert is technically redundant — harmless, and worth keeping for robustness if a future reader reintroduces signed offsets.
