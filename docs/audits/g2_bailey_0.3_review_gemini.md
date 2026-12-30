**LGTM with changes**

The core 0.3 architecture is sound: mutating `bailey_uids` with `nft add/delete element` leaves H1's `tailscaled_cg`/`update_cg` cgroup sets intact (respecting H1's "no reload" rule), splitting engine/Postgres out of the pod with `Network=none` fixes the namespace conflict, and the `user@<uid>` drop-in closes the loopback fallback. Three concrete issues in the new pieces block building until fixed.

### Round 1 findings

| # | Status | One-line check |
|---|---|---|
| 1 | Resolved | Only SillyTavern and proxy share the pod; engine/Postgres run outside with `Network=none`; `pasta` forwards 8081/8082 only (one leftover phrase in §1). |
| 2 | Partly | `user@<uid>` drop-in and `ExecStartPre=` added, but `ExecStartPre=` lacks `+` (root) so `nft list` will fail as `bu-<id>`, and `inst delete` omits drop-in cleanup. |
| 3 | Resolved | §4 states both one-account risks (keep TCP ports + container-escape key/socket exposure); §1 splits ST and proxy checks. |
| 4 | Resolved | §3 and §8 deliver both keep keys (`BACKEND_API_KEY_FILE`, `EMBEDDING_API_KEY_FILE`) as `0400` secrets to the proxy only and list `SPM_PROFILE=tester` inputs. |
| 5 | Resolved | §2/§5/§8 align on one root-owned `:ro` library pre-labelled `container_ro_file_t` (no `:z`/`:Z`); B0 re-audits ST 1.20.2 routes, `_uploads`, and `extensions/`. |
| 6 | Resolved | §5 notes S10 alpha omissions, `inst delete` cleanup, and `--spm-only`; §4 avoids reloads on `inst` and lists B1's full restart scope; B3–B5 add checks, page-load timing, watcher, and records. |

### New findings

1. **Per-element `counter` on `bailey_uids` counts allowed traffic as drops**
   - **Section:** 4, 6 (B5)
   - **What:** `bailey_uids` has per-element `counter` and is matched in *both* the allow rule (`127.0.0.1:8081,8082 accept`) and the drop rule, while B5 feeds those per-element counters to the watcher as `drop_service`. In nftables, a set's per-element counter increments on every matching lookup, so normal keep traffic increments it (and dropped packets increment it twice), firing false `drop_service` alerts. Also, if `egress.bailey.nft` uses `elements = { }`, an empty set fails nftables parsing.
   - **Source:** [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L105-L115), [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L213-L216), [egress.nft](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/egress.nft#L29-L38).
   - **Fix:** Remove `counter` from `bailey_uids`. Use a rule-level `counter` on `meta skuid @bailey_uids counter drop` (or update a separate dynamic `bailey_drops` set with `counter` only in the drop rule). Write `egress.bailey.nft` as `add element` lines so an empty file stays valid.
   - **Blocking:** Yes.

2. **Missing `gh-front` egress rule for `p_st` / `p_sp`**
   - **Section:** 4, 5, 6 (B1, B2)
   - **What:** §4's table grants `gh-front` each user's `p_st` (G2) and `p_sp` (G3), while G1 leaves `gh-front` at `meta skuid "gh-front" counter drop`. B1 only adds `bailey_uids`, and neither B1, B2, nor `inst` adds a `gh-front` allow rule or port set, so `front` remains blocked from reaching any user's SillyTavern.
   - **Source:** [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L100-L115), [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L179-L189), [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L97-L102).
   - **Fix:** In B1's single reload, add a `front_ports` set (`type inet_service;`) allowed for `gh-front` on `127.0.0.1` and maintained by `inst create`/`delete` via `nft add/delete element` plus `egress.bailey.nft` (or statically allow `18001-18099` in G2 and `19001-19099` in G3).
   - **Blocking:** Yes.

3. **`user@<uid>.service` `ExecStartPre=` needs `+` (root) and delete cleanup**
   - **Section:** 4, 5
   - **What:** Systemd's `user@.service` runs with `User=%i`, so an unprefixed `ExecStartPre=` executes as `bu-<id>`, lacks `CAP_NET_ADMIN` for `nft list`, and blocks every start. `inst delete` also omits removing `/etc/systemd/system/user@<uid>.service.d/` and reloading systemd.
   - **Source:** [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L117-L125), [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L174-L176).
   - **Fix:** Use `ExecStartPre=+...` in §4 and add drop-in removal plus `systemctl daemon-reload` to `inst delete` in §5.
   - **Blocking:** Yes.

4. **Shared socket `:Z` label, `pasta` comma syntax, and 0.2 wording leftovers**
   - **Section:** 1, 3, 6 (B2), 8
   - **What:** (a) §8 cites `:Z` without distinguishing shared Unix-socket folders between proxy, engine, and Postgres — `:Z` applies private MCS labels and locks out peer containers (SPM's Quadlets use `:z`); (b) Podman Quadlet `Network=pasta:` splits on `,`, so `-T,8081,-T,8082` is needed rather than `-T 8081,8082`; (c) §1 still says all four containers are "in one rootless pod" and B2 still says "instance mounts" instead of the one curated library.
   - **Source:** [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L25-L27), [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L72-L75), [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L204-L206), [13_plan_E7b_G2_bailey.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/13_plan_E7b_G2_bailey.md#L254), [gst-tester-spm.container](file:///home/osmon/Desktop/Experiments/SillyTavern/SovereignPersistanceMesh/config/quadlet/gst-tester-spm.container#L65-L67).
   - **Fix:** Specify `:z` (or shared Podman volumes) for socket folders and `:Z` only for single-container data volumes; note `-T,8081,-T,8082`; align §1 and B2 wording with §2–§3.
   - **Blocking:** No.
