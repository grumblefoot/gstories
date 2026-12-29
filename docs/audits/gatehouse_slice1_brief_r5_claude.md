VERDICT: LGTM

No blocking or should-fix findings. This is a review of the text only. I read the three files in full, plus `contract/examples.json`. I did not open the reference `google_oidc.py` or the earlier review files.

**1. Contradictions: none found**
- The §4.6 callback order matches `CONTRACT.md` §5.1 step 5: person lookup and `id_mismatch`, then `not_gmail`, then `not_listed`, then recording the id.
- Replies, cookie grammar, events, outcomes, limits and whitelist rules match §§2.2, 2.3, 2.5, 4.5, 6, 7 and 8.

**2. Security: no reachable bypass or fail-open path found**
- **Attempts:** they are popped before the query is parsed, and bound to cookie, `state` and `source`.
- **`sub` pinning:** a recorded `sub` takes precedence over email. A different `sub` for a listed email is refused, and recording rechecks both directions.
- **Records:** missing or damaged records refuse everyone, and a partial write is detected.
- **Limits:** refused starts store nothing, and a full table cancels nobody's attempt.

**3. Coverage and scope: clean**
- GH-C1, C2, C13 and C14 are each mapped to tests in §5.
- The parts that can't be proved here are explicitly deferred: `chattr +a` to Slice 8 and the key part of C14 to Slice 5.
- `front`, sessions, passkeys, keys and the socket server are excluded.

**Notes** (optional, none needed before building)
1. **§4.4, "string `sub` (1..255 chars)" and "non-empty string `email`":** this is looser than the §4.3 store rule ("no control chars") and the ASCII-only whitelist emails.
   - If `record_sub` wrote a `sub` that the loader rejects, everyone would be locked out. Unicode `.lower()` can also fold a non-ASCII letter to an ASCII one (U+212A to `k`).
   - Both need a Google-signed token with abnormal values, so neither is a practical attack.
   - Smallest hardening: have `record_sub` validate `sub` against the §4.3 rule before writing, and require `email.isascii()`, otherwise `token_invalid`.
2. **§4.6, "Never include emails, tokens, secrets, `sub`, URLs, or reasons in any reply or log":** read literally, "reasons" conflicts with the required `outcome` field of `signin_check_failed`. The explicit event rules and tests settle the intent. "Free-text reasons (only the fixed `outcome` codes)" would be clearer.
3. **§4.4, "Also use `repr=False` on attempt secrets (`state`, `nonce`, `code_verifier`)":** `AuthStartResult` and `HomeResponse.headers` also carry `state`, `nonce` and the attempt cookie value. Giving those fields `repr=False` would stop a later slice leaking them through a traceback or debug print.
