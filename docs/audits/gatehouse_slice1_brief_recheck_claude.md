VERDICT: CHANGES

No blocking findings. I found no path that lets an unauthorised person in. The five should-fix items cover contract mismatches, one gap that can lose the 403, one memory bound and missing GH-C1 proof.

**Should-fix**

1. **§4.4, provider errors are misclassified.**
   - The brief says: "Treat missing, empty, duplicate, or non-ASCII `state` or `code` as `attempt_invalid`". It then says `?error=...` with valid attempt, source and state gives `provider_failed`.
   - An OAuth error callback normally has no `code`, so the first rule catches it. `CONTRACT.md` §6 assigns "Google reported an error" to `provider_failed`.
   - **Fix:** validate `state` first, then attempt, age and source. If `error` is present, raise `ProviderFailedError`. Require exactly one valid `code` only when `error` is absent.

2. **§4.6, the check order isn't the contract's.**
   - The brief claims "exact contract order", but step 2 returns `not_listed` before step 3 checks `not_gmail`.
   - `CONTRACT.md` §5.1 step 5 checks `@gmail.com`, "and that they are listed" after it. An unlisted Workspace address would log the wrong `outcome`.
   - **Fix:** in step 2, only look up the person and raise `id_mismatch`. Then check `not_gmail`, then `not_listed`, then record. Test an unlisted non-Gmail address.

3. **§4.6, unexpected exceptions have no outcome.**
   - The brief says: "On ANY failure (including any unexpected exception during callback handling): emit `signin_check_failed`". It names no outcome for that case.
   - §4.5 raises `ValueError` for unknown outcomes. An invented value such as `internal_error` would raise inside the error handler and lose the required 403.
   - **Fix:** map unexpected exceptions to `provider_failed` before an identity is returned, and to `home_records_damaged` afterwards. Test both.

4. **§4.4, refused starts may consume memory.**
   - The brief says: "10 sign-in starts per `source` in a sliding 600s window". It doesn't say whether refused starts are recorded.
   - Recording them grows the history during a flood, including for new sources refused at the 1,000 cap. It also keeps a retrying source locked out. This undermines the brief's own "memory stays bounded".
   - **Fix:** "Append a timestamp only when an attempt is created; a refused start stores nothing." Test repeated refusals at both limits.

5. **§5 item 2, GH-C1 isn't fully proven.**
   - `SPEC.md` GH-C1 requires "replayed or mixed-up attempts" to be refused. The list has replay and wrong `source`, but no wrong `state`, swapped cookie/state pair or wrong `nonce`.
   - §4.4 says only "Exchange `code` at `token_uri`" and never says to send `code_verifier`. A mocked token endpoint would hide that omission.
   - **Fix:** add those mismatch tests. Specify the token form fields: `grant_type=authorization_code`, `code`, `client_id`, `client_secret`, `redirect_uri`, `code_verifier`. Have the mock check that the verifier matches the S256 challenge.

**Notes**

- **Scope is clean.** Nothing from Slice 2+ is pulled in. Deferring `chattr +a` enforcement to Slice 8 and the key part of GH-C14 to Slice 5 is stated and appropriate.
- **§4.2 dates:** Python's `date.fromisoformat` alone also accepts `20260101` and `2026-W01-1`. Pair it with a full match on `[0-9]{4}-[0-9]{2}-[0-9]{2}`.
- **§4.2 names:** the brief bans only ASCII control characters, while `CONTRACT.md` §8 says "no control characters". Also reject U+0080 to U+009F.
