VERDICT: CHANGES

**Blocking**

1. **§4.4/§4.6 step 2, Gmail bypass switch.** "make the Gmail check a configurable flag `require_gmail: bool = True`" contradicts GH-R3 ("every other address MUST be refused") and GH-R26 (no "bypass switches").
   *Fix:* delete the flag. The check is unconditional, and the GH-C14 stub returns an `@gmail.com` address.

**Should-fix**

2. **§4.2, unsafe whitelist accepted.** "`os.access(path, os.W_OK)` or writable mode bits" passes a 0444 file that the account owns (it can chmod it) or that sits in a directory it can write (it can replace it). CONTRACT §8 says "could write it".
   *Fix:* also reject if `st_uid == geteuid()` or the parent directory is writable. Put this in a helper that tests can monkeypatch, with no runtime switch.

3. **§4.4 callback, burn order and crashes.** "reject duplicate `state` or `code`" precedes "Pop the attempt … FIRST", so a malformed query may leave the attempt live. `hmac.compare_digest` also raises `TypeError` on a missing or non-ASCII `state`.
   *Fix:* pop before parsing. Use `keep_blank_values=True`, and make missing, duplicate or non-ASCII values `attempt_invalid`. Compare bytes, and turn any unexpected callback exception into a logged 403.

4. **§4.6, header type undefined.** `handle_request(method, path, query, headers)` must enforce "exactly one" context and a "single" cookie, but a dict silently collapses duplicates.
   *Fix:* specify `headers: list[tuple[str, str]]` for requests and replies, with case-insensitive names. Test duplicates.

5. **§§4.2–4.6, regex anchors.** With Python's `re.match`, `$` accepts a trailing newline, so `"u_sample01\n"` passes and could reach `Gatehouse-Verified`.
   *Fix:* require `re.fullmatch` everywhere and test trailing newlines.

6. **§4.4 `GoogleOidcConfig`, unchecked endpoints.** Only `redirect_uri` must be HTTPS. An `http://` `token_uri` exposes the client secret, and an `http://` `jwks_uri` allows forged keys.
   *Fix:* require `https://` for both, and require `auth_uri` to begin with `https://accounts.google.com/` (CONTRACT §2.3).

7. **§4.4, attempt lifetime and limiter memory.** "`age <= 600s`" contradicts CONTRACT §5.1 "under 10 minutes old". Nothing says to prune the per-source start history, although GH-R1 requires bounded memory.
   *Fix:* use `age < 600`, prune at `>= 600`, and delete empty or expired source histories.

8. **§4.3, append corruption.** A valid last line without `\n` would merge with the next append and damage the whole record. A short `os.write` is also unhandled.
   *Fix:* treat a non-empty file without a final newline as damaged, and raise `GoogleIdsError` on a short write.

9. **§4.6 health, missed alert.** "on transition from healthy to unhealthy" can be read as no event when records are already damaged at startup.
   *Fix:* the first failed check also emits `home_records_unavailable`. Emit once per outage.

10. **§5 item 4, GH-C13 too narrow.** "emitted JSONL events or HTTP replies" misses Python logging, stdout and stderr, while GH-C13 says "any log".
    *Fix:* also assert over `caplog` (DEBUG) and `capsys`, including failure paths.

**Notes**

- §4.6 checks `not_gmail` before finding the person, while CONTRACT §5.1 finds the person first. Access is unaffected, but logged `outcome` and `user` can differ. Follow the contract's order.
- §4.4 JWKS caching should subtract the response's `Age` from `max-age`, or keys may outlive GH-R2's limit.
- C1, C2, C13 and C14 are otherwise covered without Slice 2+ scope creep. GH-C2's "`home`'s account can't change or remove a recorded id" needs Slice 8's machine guard, so the builder shouldn't claim it proven. GH-C14 should also assert unchanged services; its key part belongs to Slice 5.
