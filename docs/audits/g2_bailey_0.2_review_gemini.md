**Not ready**

1. **Pod networking contradiction and missing `pasta` host-loopback forwarding**
   - **Section:** 3, 4, 8
   - **What is wrong:** Section 3 puts all four containers in one pod while claiming Postgres keeps `Network=none`. In Podman, pod members share the pod's network namespace, so a container inside the pod cannot set `Network=none`. Second, inside a rootless Podman pod using `pasta`, `127.0.0.1` is the pod's loopback, not the host's; without explicit `pasta` host-loopback forwarding, the proxy cannot reach the keep on host `127.0.0.1:8081` and `:8082`.
   - **Source:** [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L64-L81), [gst-tester-postgres.container](file:///home/osmon/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh/config/quadlet/gst-tester-postgres.container#L13-L14), [gst-tester-spm.container](file:///home/osmon/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh/config/quadlet/gst-tester-spm.container#L16-L36).
   - **Fix:** Run Postgres (and ideally the engine, which only needs Unix sockets) outside the pod with `Network=none`, sharing only the Unix-socket directories with the proxy container. Explicitly specify `pasta` loopback forwarding (e.g., `Network=pasta:-T,8081,-T,8082` on the pod) and verify it in B1.
   - **Blocking:** Yes.

2. **No fail-closed egress guard for `bu-<id>` against the machine-wide loopback rule**
   - **Section:** 4, 5, 6
   - **What is wrong:** `egress.nft` accepts all loopback traffic (`oifname "lo" accept`) for any account not named in rule 2. G2 relies on adding `bu-<id>` to rule 2, but omits `Requires=egress-rules.service` / `After=egress-rules.service` on `user@<bu_uid>.service`, omits an `ExecStartPre=` check verifying the account's `skuid` rules exist in `nft list`, and omits a systemd `IPAddressDeny=` layer. If a user instance starts before its rule is loaded or after a rule typo, it can reach every other user's published `p_st` and `p_sp` ports on `127.0.0.1`.
   - **Source:** [egress.nft](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/egress.nft#L42), [gatehouse_system_review_security.md](file:///home/osmon/Desktop/Experiments/gstories/docs/audits/gatehouse_system_review_security.md#L17-L40) (finding 1), [07_plan_E7a_stack_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/07_plan_E7a_stack_v0.1.md#L168-L170) (P1).
   - **Fix:** Add a system drop-in on `user@<bu_uid>.service` with `Requires=egress-rules.service`, `After=egress-rules.service`, and an `ExecStartPre=` that fails unless `nft list table inet egress` contains that account's `skuid` drop rule (plus `IPAddressDeny=` defence in depth where compatible with `pasta`).
   - **Blocking:** Yes.

3. **Understated cost of one account and lumped isolation checks**
   - **Section:** 1, 3, 4
   - **What is wrong:** Section 4 claims a taken-over SillyTavern container only reaches its own user's SPM data and justifies this by saying SillyTavern sees only its own user's input. That omits: (a) a malicious user (A8) controls their own chat input and `settings.json`, and a compromised ST container can hit the keep's TCP ports `:8081`/`:8082` directly (unauthenticated `/health`, `llama-server` HTTP parser/connection slots) and hammer its own SPM proxy without `front`'s framing or concurrency cap; (b) a container escape into `bu-<id>` exposes the keep's shared API keys (Podman secrets owned by `bu-<id>`) and the Postgres/engine sockets. Section 1's "Done when" checks "from inside the user's pod" as a lump rather than proving from inside the ST container specifically that Postgres, the engine, and the keep's secret files are unreachable.
   - **Source:** [S10_instance_lifecycle.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S10_instance_lifecycle.md#L17-L18), [07_plan_E7a_stack_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/07_plan_E7a_stack_v0.1.md#L338-L341), [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L218-L220), [castle_layers.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/castle_layers.md#L38-L41).
   - **Fix:** State both risks honestly in section 4 (keep TCP exposure + container-escape key exposure) and split section 1's check so B4 proves from inside the ST container that Postgres, the engine, and the keep's secrets are unreachable, and from inside the SPM proxy that only the keep and its own sockets answer.
   - **Blocking:** No.

4. **Keep has two separate API keys, and required SPM tester settings are omitted**
   - **Section:** 1, 3, 4, 8
   - **What is wrong:** G2 refers to "the keep's key" (singular), but chat (`:8081`) and embeddings (`:8082`) use two separate API keys (`BACKEND_API_KEY_FILE` and `EMBEDDING_API_KEY_FILE`). Section 8 also omits the other required `SPM_PROFILE=tester` settings (`SPM_DEFAULT_MODEL`, `SPM_MAX_TOKENS_CAP`, `SPM_EVENT_HASH_SALT`, `SPM_ADMIN_PASSWORD_FILE`).
   - **Source:** [07_plan_E7a_stack_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/07_plan_E7a_stack_v0.1.md#L204-L206), [gst-tester-spm.container](file:///home/osmon/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh/config/quadlet/gst-tester-spm.container#L31-L62).
   - **Fix:** Update sections 3, 4, and 8 to deliver both keep keys as `0400` Podman secrets to the proxy only, and list the tester-profile env/secret inputs in section 8.
   - **Blocking:** No.

5. **Content mount contradiction, SELinux labelling of shared mounts, and ST 1.20.2 audit**
   - **Section:** 2, 3, 5, 8
   - **What is wrong:** Section 2 says `st_add_content.sh` writes into "an instance's read-only content mount", while sections 5 and 8 say the curated content mount is "shared read-only". Section 8 mentions `:Z` volumes and a shared content mount without noting that shared root-owned paths (both the content mount and `additionalimagestores`) cannot use `:Z` (nor be relabelled by unprivileged `bu-<id>`). Finally, section 3 bumps SillyTavern to `1.20.2`, while `stfront_allowlist.json` and 7a's 23-RO/7-RW folder list (including `_uploads` and `extensions/`) were audited on `1.20.1`.
   - **Source:** [stfront_allowlist.json](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e7/stfront_allowlist.json#L1-L102), [07_plan_E7a_stack_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/07_plan_E7a_stack_v0.1.md#L308-L350).
   - **Fix:** Pick one model (shared vs. per-instance content mount) across sections 2, 5, and 8; pre-label shared root-owned mounts on the host (`container_ro_file_t`) and mount `:ro` without `:z`/`:Z`; add a B0/B2 step to diff ST 1.20.2 routes and `USER_DIRECTORY_TEMPLATE` against 1.20.1 and verify `_uploads` and `extensions/` are read-only.
   - **Blocking:** No.

6. **S10 alpha gaps, `egress-rules` restart scope, and missing operational steps**
   - **Section:** 1, 4, 5, 6, 8
   - **What is wrong:**
     - Section 5 claims S10-R4 and S10-R6 without noting alpha omissions (no storage encryption key / S11-R7, no user proof), and `inst delete` omits removing the user from the instance table and regenerating/reloading `front`'s upstreams (routing record). Section 1 omits `inst` checks (S10-C1/C2/C5).
     - Reloading `egress-rules` stops every dependent unit; by G2 that includes Gatehouse (restarting `front` signs everyone out) and existing `bu-<id>` instances, not just the v0.1 stack and `tailscaled`. Section 5 does not state that `inst create`/`delete` triggers this outage or list all units to restart.
     - Section 6 omits the watcher cell updates promised in section 4, `amdserver/AGENT.md` / expression records, page-load speed measurement (E7b §5), and a basic-user (SPM-only) mode in `inst` (needed from G3 per `castle_layers.md` §3).
   - **Source:** [S10_instance_lifecycle.md](file:///home/osmon/Desktop/Experiments/gstories/docs/specs/S10_instance_lifecycle.md#L38-L62), [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L103-L120) (D2), [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L238-L240), [castle_layers.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/castle_layers.md#L56-L65).
   - **Fix:** Document the S10-R4/R6 alpha omissions; make `inst delete` clean up the instance table and `front` config; specify how `front` reloads upstreams and the full restart list for `egress-rules` reloads (including Gatehouse and `bu-<id>` units); add `inst` checks, page-load measurement, watcher updates, and records to B3/B4 (and note whether SPM-only mode lands in G2 or G3).
   - **Blocking:** No.
