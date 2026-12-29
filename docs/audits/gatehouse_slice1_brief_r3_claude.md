VERDICT: CHANGES

No blocking findings. I found no whitelist-bypass or rate-limit bypass, and the lookup order matches `CONTRACT.md` §5.1.

**Should-fix**

1. **The GH-C14 test could push a builder to weaken `sub` pinning (§5 item 5).**
   - Quote: "swap `GoogleOidcProvider` for a stub `SignInProvider` returning the same person (`@gmail.com`)".
   - "Same person" doesn't say whether the `subject` is the same or whether an id is already recorded. With an empty store, the test proves nothing about a swap. With a recorded id and a different `subject`, §4.6 step 2 requires `id_mismatch`, so a builder could loosen pinning to make the test pass.
   - Fix: "First sign in through `GoogleOidcProvider` so the `sub` is recorded. Then swap in a stub returning the same `subject` and email, and expect the same `user` id. A stub returning a different `subject` MUST still get `id_mismatch`."

2. **`Gatehouse-Context` validation is underspecified (§4.6).**
   - Quote: "exactly one valid `Gatehouse-Context` header (base64url without padding of JSON with exact keys `source` and `user`)".
   - The value rules in `CONTRACT.md` §2.2 aren't restated. Python's `urlsafe_b64decode` silently discards invalid characters. A bad `source` could also create an attempt before the event logger raises `ValueError`. On the callback, that second `ValueError` could lose the 403.
   - Fix: add "Check the base64url alphabet before decoding; reject padding and duplicate JSON keys; `source` matches `^[0-9a-f]{64}$`; `user` is `null` or matches `^u_[a-z0-9]{8}$`. Otherwise return 400 before calling the provider or logger." Test each case.

3. **The JWKS fallback can cache longer than Google allows (§4.4).**
   - Quote: "if `max-age` is absent, default to `300` seconds".
   - GH-R2 says "keys cached no longer than Google allows". With no `max-age`, nothing establishes a 300-second allowance, and an `Expires` header could be shorter. Malformed `max-age` or `Age` values are also undefined.
   - Fix: "If `max-age` is absent, or `max-age` or `Age` is malformed or repeated, use the keys for this verification only and do not cache them." Test this.

4. **The log rule doesn't cover ordinary Python logging (§4.6, §5 item 4).**
   - Quote: "Never include emails, tokens, `sub`, or reasons in any reply or event."
   - This leaves out `logging`, stdout and stderr. `httpx` also logs request URLs at INFO, and GH-R21 bars "addresses visited". The canary test wouldn't catch those URLs. Its list also omits the client secret, ID token, access token, `state`, `nonce`, attempt cookie and PKCE verifier.
   - Fix: "The JSONL event logger is the only log output. Modules MUST NOT log or print anything else, exceptions included. Silence the `httpx` and `httpcore` loggers. Secret and identity fields use `repr=False`." Add the missing values to the canaries, and assert that `caplog` and `capsys` contain nothing from Gatehouse or `httpx`.

**Coverage and scope:** GH-C1, C2, C13 and C14 are all addressed, subject to findings 1, 3 and 4. Deferring `chattr +a` to slice 8 and the key part of C14 to slice 5 matches the SPEC. There is no scope creep into Slice 2+.

**Notes**

1. §6's test command omits the `PYTHONPATH=gatehouse/src` given in §4.1, so imports may fail as written. My file search found no `.venv` packages, so confirm that `httpx`, `cryptography` and `pytest` are installed.
2. §4.4 should mark `complete_callback` as `async`, and place `RateLimitedError`, `AttemptInvalidError`, `ProviderFailedError` and `TokenInvalidError` in `auth_provider.py`. Otherwise `home_auth.py` may have to import the Google module, which works against GH-R22.
3. I couldn't open the reference `google_oidc.py`, which is outside my permitted directory. The §2 "do NOT copy" list is therefore unchecked against it.
