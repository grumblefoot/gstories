**Verdict: not ready**

1. **Blocking — Tricked browser agent & silent Google re-auth (Q2, Q3)**
   - **Ref:** [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L38-L39) (§3), GH-R8, GH-R24; [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L73-L75) (§3.1).
   - **Problem:** A browser agent tricked by a SillyTavern card or web page acts in the user's real browser (valid origin, CSRF, session, browser marker). Because Google re-auth is silent, GH-R8 lets it mint/replace an SPM key and exfiltrate chats with no second layer or new-browser alert.
   - **Fix:** Require OS user-verified passkey approval for key actions, verified by `front`; bar browser agents from Gatehouse origins.
   - **Status:** Verified in files.

2. **Blocking — Unmeetable distributed rate limit & state exhaustion (Q1)**
   - **Ref:** [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L114-L115) (GH-R23), GH-R1, GH-R16; [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L71-L72) (§3.1).
   - **Problem:** GH-R23 requires a *total* limit that "MUST NOT lock out other people." On the internet, distributed bots either trip the total limit (locking out users) or exhaust `home`'s in-memory OAuth state (crashing `home`, failing closed via GH-R16).
   - **Fix:** Use stateless signed cookies (or bounded LRU) for OAuth state; scope GH-R23 to per-source on tailnet and edge filtering (S7/S9) on the internet.
   - **Status:** Verified in files.

3. **Should-fix — Silent spy dwell time on stolen cookie or key (Q2)**
   - **Ref:** [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L64-L66) (GH-R7), GH-R17, GH-R18, GH-R24; [S3_key_service.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S3_key_service.md#L48-L51) (S3-R7); [S9_access_gateway.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S9_access_gateway.md#L56-L58) (S9-R7).
   - **Problem:** GH-R24 checks the browser marker only at sign-in; a stolen cookie reaches SillyTavern for 12 hours (and key actions within 10 minutes) with zero alerts. A stolen SPM key reaches memories for 30 days—and indefinitely across Renew (same key value)—with zero alerts when used while the victim is idle.
   - **Fix:** Verify the browser marker on every session request; rotate keys on renew; display active sessions and last key use on the home page.
   - **Status:** Verified in files.

4. **Should-fix — Passkey boundary & lost-device recovery risk (Q4)**
   - **Ref:** [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L188-L195) (§8 Q1), §6.
   - **Problem:** Passkeys are worth having in MVP (closes finding 1 and silent Google re-auth), **but** §8's claim that they stop a taken-over `home` holds only if `front` verifies signatures against root-owned public keys. Self-service/email lost-device recovery collapses passkeys back to Google-only; manual recovery still opens social-engineering risk against the owner.
   - **Fix:** Verify WebAuthn in `front`; make recovery strictly out-of-band, owner-verified, on-machine (GH-R6).
   - **Status:** Verified in files (social-engineering risk is a belief).

5. **Should-fix — Tricked coding agent can silence GH-R24 & bypass GH-R27 (Q3)**
   - **Ref:** [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L123-L125) (GH-R27), §6; [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L251-L253) (§5).
   - **Problem:** With agent `sudo` on AMDServer in MVP, a coding agent tricked by hostile text can disable alerts before adding an attacker to the whitelist.
   - **Fix:** Monitor whitelist/config integrity from an off-host or append-only channel agents cannot edit until step 9a removes `sudo`.
   - **Status:** Verified in files.

6. **Note — Alert flooding & MVP port cookie eviction (Q1)**
   - **Ref:** [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L70-L72) (GH-R9), GH-R24; [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L106-L108) (§3.2).
   - **Problem:** Refused-sign-in floods can bury compromise alerts; hostile JS on port 8444 can flood `document.cookie` to evict `__Host-` cookies.
   - **Fix:** Aggregate refusal alerts separately from key/whitelist alerts; use separate hostnames at gstories.org.
   - **Status:** Verified in files.
