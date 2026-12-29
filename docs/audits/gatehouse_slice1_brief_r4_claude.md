VERDICT: CHANGES

**Blocking**

1. **The log-hygiene test can't pass as written (§5 item 4, and §4.6).**
   - §5 plants canaries for "`state`, `nonce`, attempt cookie" and says "assert none appear anywhere in emitted JSONL events or HTTP replies".
   - §4.6 likewise says "Never include emails, tokens, secrets, `sub`, URLs, or reasons in any reply or log".
   - The successful `/auth/start` reply has to carry `state` and `nonce` in `Location`, and the attempt value in `Set-Cookie` (`CONTRACT.md` §2.3, brief §§4.4 and 4.6).
   - A builder must therefore break the contract or loosen the GH-C13 test on their own judgment.
   - **Smallest fix:** add to both places: "Sole exception: the `/auth/start` 303 carries `state` and `nonce` in `Location` and the attempt value in `Set-Cookie`. They must appear nowhere else. `code_verifier` and every other canary must appear in no reply."

**Should-fix**

2. **A slow Google can outlast `front`'s 30-second limit (§4.4).**
   - The brief specifies only `httpx.AsyncClient(transport=..., timeout=10.0)`. In httpx this limits each connect, read, write or pool wait, not the whole request.
   - One callback can also make several requests: the token exchange, the JWKS fetch and a forced refresh.
   - `CONTRACT.md` §2.1 gives `home` 30 seconds for the whole reply, and §2.3 says "`home` MUST send 403 on `/auth/callback` for every failure, a failed token exchange or key fetch at Google included."
   - Past 30 seconds, `front` reports `home_down`, while `home` may still go on to record a `sub` and log `signin_verified`. This doesn't let anyone in, but it breaks the contract and makes the events misleading.
   - **Smallest fix:** "Bound all network work in one callback with a single overall deadline of 20 seconds (`asyncio.timeout`); expiry raises `ProviderFailedError`." Add a test with a stalled transport and an injectable deadline.

3. **The `httpcore` silence test proves nothing (§4.6 "MUST silence the `httpx` and `httpcore` loggers", §5 item 4).**
   - The tests inject a mock transport, so `httpcore` never runs and the `caplog` assertion passes even if silencing is broken.
   - `httpcore` logs through child loggers such as `httpcore.connection` and `httpcore.http11`. Setting `disabled = True` on the parent doesn't silence them, so a plausible implementation would leak connection details and response headers if DEBUG logging were on.
   - **Smallest fix:** "Set `propagate = False`, a `NullHandler` and a level above `CRITICAL` on the `httpx` and `httpcore` parent loggers. Test by emitting records directly through `httpx`, `httpcore.connection` and `httpcore.http11`, and assert nothing is captured."

**Notes**

- **No other contradictions found** with the listed SPEC requirements or the contract. I found no fail-open path in the OIDC checks, `sub` pinning, whitelist or per-source limits. GH-C1, C2 and C14 are covered, with the machine-level part of C2 and the key part of C14 correctly deferred. C13 is covered once findings 1 and 3 are fixed. There is no Slice 2+ scope creep.
- **Memory claim:** "memory stays strictly bounded under flood" (§4.4) holds per source. Start history isn't covered by the 1,000 total, because a callback frees its attempt slot but leaves its timestamp for 600 seconds. That is acceptable while sources are known Tailscale devices, but revisit it for gstories.org.
- **Not checked:** the reference `google_oidc.py` is outside my permitted directory. This checkout also has no `.venv`, which §4.1 and §6 rely on, so confirm it exists where the builder will run.
