### Prior findings

**Attack:**
1. **Blocking (browser agent / silent re-auth):** Partly closed — R30/R31/C19 cover key actions and re-auth, pending §8 Q1 approval.
2. **Blocking (rate limit / state exhaustion):** Closed — R1 bounds memory; R23 is per-source without locking out others.
3. **Should-fix (spy dwell time):** Partly closed — R24/R25/R17 add device binding, alerts, and last-used, but R18 Renew keeps the same key.
4. **Should-fix (passkey boundary / recovery):** Partly closed — R30/R31 close the design, pending §8 Q1.
5. **Should-fix (`sudo` agent silencing alerts):** Partly closed — R24 adds an off-machine copy, but an on-host `sudo` agent can silence the watcher.

**Fit:**
1. **Blocking (R3 vs R6/R27):** Closed — R3 separates `home`'s `sub` store from the whitelist.
2. **Blocking (R15/C9 vs SillyTavern):** Closed — matches [stfront.py](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/stfront.py) (S3-R20 framing, safe GET prefixes).
3. **Blocking (R23 total limit / source):** Closed — per-source limits; `front` passes peer source.
4. **Blocking (R24 vs R20/§7):** Partly closed — watcher added, but R20 bars outbound connections; alerting depends on §8 Q2.
5. **Should-fix (§6 shortfalls / S11):** Closed — MVP gaps listed; browser marker dropped.
6. **Should-fix (§5 check gaps):** Closed — C1, C4, C5, C6, C11, C16 cover missing assertions.
7. **Should-fix (§9 slices):** Partly closed — Slice 0 and per-slice C13 added, but Slice 2 claims C4 before `front`/watcher and Slice 3 claims C10/C15 before Slice 5.

### New problems

- **Blocking — R25/R24 "device" undefined:** Tailscale IP works in MVP, but fails at `gstories.org` (roaming IPs, shared NAT) without a device-bound credential or §6 deferral.
- **Should-fix — R30 challenge ownership:** `front` (not `home`) must generate and bind the single-use passkey challenge to user and action; state this in R30 and Slice 0.
- **Should-fix — R3/C2 `sub` immutability:** A `home`-writable `sub` store cannot stop a compromised `home` from altering an existing `sub`; clarify C2 or use append-only storage.
- **Note — R24 puller liveness:** §8 Q2's off-machine collector must alert on missed polls so silencing the watcher is caught.

**Verdict: ready with changes**
