VERDICT: LGTM

No **Blocking** or **Should-fix** findings.

### Review Summary

1. **OIDC & cryptography ([google_oidc.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/google_oidc.py)):**
   - `start_signin` enforces 10 starts/source in a sliding 600s window, 10 unfinished attempts/source (evicting that source's oldest), and 1,000 attempts total without evicting other sources or storing state on refused starts.
   - `complete_callback` pops the attempt before parsing `query` (burning attempts even on malformed queries), validates `state`/`source`/age (`< 600s`) in constant time (`_same`), and wraps token exchange + JWKS fetch + forced refresh in a single `asyncio.timeout(self._callback_deadline)` (`20.0s`). `except Exception:` in `_request` does not swallow `CancelledError`, so the overall deadline is genuinely enforced.
   - `_verify_id_token` / `_claims_hold` enforce `alg == "RS256"`, non-empty `kid`, `>= 2048`-bit RSA keys, `strict_json` (no duplicate keys/NaN), `iss`, `aud`/`azp`, `exp`, `iat`, constant-time `nonce`, clean `sub`, strict `email_verified is True`, and ASCII `email`.
   - `_cache_seconds` fails closed (`0`, uncached) on `no-store`, `no-cache`, quoted directives, missing/malformed/repeated `max-age` or `Age`, and caps at `3600s`; `fetched` is stamped before the HTTP call. Forced refresh on unknown `kid` is throttled to once per 60s.

2. **Whitelist & `sub` pinning ([whitelist.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/whitelist.py), [google_ids.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/google_ids.py), [home_auth.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/home_auth.py)):**
   - `load_whitelist` uses `lstat_regular`, `ensure_not_writable` (checking both file and parent directory for ownership, mode bits including supplementary groups, and `os.access`), `open_checked` (`O_NOFOLLOW` + `os.samestat`), 1 MiB cap, `strict_json`, and `re.fullmatch` with `\Z` throughout.
   - `GoogleIdStore` fails closed on missing, symlinked, non-newline-terminated, malformed, or duplicate-key/duplicate-binding files, and appends via `O_WRONLY | O_APPEND | O_NOFOLLOW` + length check + `os.fsync`.
   - `HomeAuthHandler._callback` follows `CONTRACT.md` §5.1 step 5 verbatim: `sub` match first, then case-insensitive email match with `id_mismatch` guard, unconditional `@gmail.com` check (`not_gmail`), whitelist membership check (`not_listed`), and first-time `record_sub`.

3. **Contract conformance, log hygiene & tests ([events.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/events.py), [home_auth.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/home_auth.py), [test_slice1_signin_whitelist.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/tests/test_slice1_signin_whitelist.py)):**
   - All replies, headers (`Set-Cookie`, `Location`, `Gatehouse-Verified`, `Content-Length`, `Content-Type`), outcomes, and the 7 `home` JSONL events match `CONTRACT.md` v1.0 verbatim.
   - Fixed exception texts, `repr=False` on all secret/identity fields, no `print`/`logging` in Gatehouse modules, and `_silence_http_loggers` on `httpx`/`httpcore` satisfy GH-R21.
   - The test suite genuinely proves GH-C1, GH-C2, GH-C13, and GH-C14 using real 2048-bit RSA signing, real PKCE S256 verification in `FakeGoogle._token`, unpatched `ensure_not_writable` verification, `O_WRONLY | O_APPEND` spying, canary leakage checks across all 7 outcomes, and `contract/examples.json` validation.

### Assessment of Builder's Two Flagged Decisions

- **(a) Returning `503` on unexpected fault during `/auth/start` ([home_auth.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/home_auth.py#L151-L154)):** **Accept.** `CONTRACT.md` §2.3 defines only `303` and `429` for `/auth/start`, and §7 has no `home` fault event for `/auth/start`. Returning `429` would falsely report rate-limiting (`try_later`), whereas `503` fails closed, leaks nothing, and causes `front` to log `home_reply_invalid` (alerted) and return `503 unavailable`.
- **(b) Treating an exact duplicate line in `google_ids` as damage ([google_ids.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/google_ids.py#L64-L66)):** **Accept.** `_load_records()` and `record_sub()` run synchronously without an `await` between them, so a single-process `home` cannot race itself into writing a duplicate. Any duplicate indicates an unexpected writer or file corruption and should fail closed.

### Notes

1. **Slice 8 deployment invariant:** Because `GoogleIdStore.record_sub` relies on single-process serialization (decision (b) above), `home` must run as a single worker process in Slice 8 so concurrent first sign-ins cannot race and produce a duplicate line.
2. **Event logger tightening (optional):** `EventLogger._valid` ([events.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/events.py#L48-L50)) accepts `user=None` for any event with a `user` field; `home_auth.py` never passes `None` to `signin_verified` or `google_id_recorded`, though restricting `user=None` to `signin_check_failed` would make the logger slightly tighter.
