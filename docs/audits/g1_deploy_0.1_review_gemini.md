**Not ready**

1. **D1 / D2 — Accounts do not exist yet when D1 loads `egress.nft`**
   - **What is wrong:** D1 adds `meta skuid` rules for `gh-home`, `gh-front`, and `gh-watcher`, restarts `egress-rules`, and runs `systemd-run -p User=…`, but D2 is what runs the installer that creates those accounts. `nft -c -f` will fail to resolve non-existent usernames and refuse to load. (Note: the Unix socket itself is outside `table inet egress` and `gh-front`/`gh-watcher` stay blocked as intended.)
   - **Source:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L51-L72), [gatehouse-install.sh](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/deploy/gatehouse-install.sh#L38-L51), [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md#L486) (H1 hit this same issue with `gsmon`).
   - **Fix:** Swap D1 and D2 so the installer creates the accounts (starting nothing) before `egress.nft` is loaded and tested, or create the three accounts in D1 first.
   - **Blocking:** Yes.

2. **D2 — `allowlist.json` as an empty list will crash `front` on startup**
   - **What is wrong:** D2 specifies "an empty list at G1" (`[]`). `ProxiedAllowlist.from_json` requires a JSON object with `"sillytavern"` containing `"non_get_exact"`, `"get_exact"`, and `"get_prefixes"`, so `[]` causes `front` to exit 78.
   - **Source:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L89), [front_server.py](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/src/gatehouse/front_server.py#L199-L208).
   - **Fix:** Write `{"sillytavern": {"non_get_exact": [], "get_exact": [], "get_prefixes": []}}` (`root:root 0644`). Also state in D2 to set `rp_id` to the tailnet name and clear `front.json.example`'s `u_sample01` entries in `user_upstreams` and `spm_upstreams` to `{}`.
   - **Blocking:** Yes.

3. **D2 — Letting an agent write `whitelist.json` from dictation violates GH-R27 and leaks personal data**
   - **What is wrong:** D2 allows "the agent writes it from the owner's dictation", which puts the owner's Gmail address into an agent session and tool/command logs and lets an agent edit the whitelist.
   - **Source:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L78-L80), [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L121-L122) (GH-R27, GH-R6), [08_plan_E7b_home_gate_v1.0.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/08_plan_E7b_home_gate_v1.0.md#L256-L258).
   - **Fix:** Require the owner to write `/etc/gatehouse/whitelist.json` directly from their own terminal (same pattern as `google_client_secret`), including the `two_step_confirmed` date (GH-R5) and G1 service list.
   - **Blocking:** Yes.

4. **D1 & §4 — `egress-rules` restart disrupts the v0.1 stack; `gh-home` rule omits `oifname != "tailscale0"`**
   - **What is wrong:** §4 claims "The v0.1 stack on 8000 is untouched throughout", but `systemctl restart egress-rules` (in D1 and D1 rollback) restarts every v0.1 unit (`Requires=egress-rules.service`) and `tailscaled` (`PartOf=`), dropping active chats and reloading the model. Separately, D1's `gh-home` TCP 443 rule omits `oifname != "tailscale0"`, unlike H1's definition of "public".
   - **Source:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L53-L61), [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L139), [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md#L82-L95), [egress.nft](file:///home/osmon/Desktop/Experiments/gstories/amdserver/e8/h1/egress.nft#L53-L64), [AGENT.md](file:///home/osmon/Desktop/Experiments/gstories/amdserver/AGENT.md#L152).
   - **Fix:** Add `oifname != "tailscale0"` to `gh-home`'s public-443 (and DNS) rules; note the brief stack/model restart in D1 and §4, run D1 in a quiet window with household notice, and verify `tailscaled_cg`, `tailscale0` zone, and v0.1 stack health right after.
   - **Blocking:** No (should-fix).

5. **D3 & §4 — Certificate command filenames and renewal-timer rollback**
   - **What is wrong:** `tailscale cert` writes `<name>.crt`/`.key` in cwd unless given explicit paths, whereas `gatehouse-front.service` expects `/etc/gatehouse/tls/cert.pem` and `key.pem`. Also, §4 omits stopping/disabling D3's monthly renewal timer, which if using `restart` would start a rolled-back `gatehouse-front` back up; §4 should also state stopping Gatehouse units before rolling back D1.
   - **Source:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L91-L96), [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L131-L138), [gatehouse-front.service](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/deploy/gatehouse-front.service#L17-L18).
   - **Fix:** Specify `--cert-file /etc/gatehouse/tls/cert.pem --key-file /etc/gatehouse/tls/key.pem` (`root:root 0400`), use `systemctl try-restart gatehouse-front` in the renewal timer, stop/disable that timer in §4 rollback, and roll back in reverse order (D5/D4/D3/D2 before D1).
   - **Blocking:** No (should-fix).

6. **D6 — Missing passkey approval step, incomplete GH-C12, and GH-C5 overclaim**
   - **What is wrong:** (a) First sign-in requires the owner to approve their newly enrolled passkey on the machine (GH-R31), since `approved_passkeys.json` starts empty — omitted from D5/D6. (b) D6 omits GH-C12's second half: verifying a fourth account (e.g. `stfront` or `gsmon`) cannot open `/run/gatehouse/home.sock`. (c) D6 labels the owner sign-in "GH-C5 in a real browser", but GH-C5 requires a script inside a real SillyTavern page on 8444, which does not exist until G2.
   - **Source:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L107-L119), [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L64-L68), [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L144), [SPEC.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/SPEC.md#L151).
   - **Fix:** Add the on-machine passkey approval step and the fourth-account socket check to D6; scope D6's browser check to home/confirm origins and explicitly defer the SillyTavern cross-origin part of GH-C5 to G2 (also note in §1).
   - **Blocking:** No (should-fix).

7. **§1 — Accepted gaps omit security review finding 9**
   - **What is wrong:** Security review finding 9 (a hung `home` takes down all four ports due to GH-R16; availability only) was left for the owner to record, and is not listed in §1.
   - **Source:** [gatehouse_system_review_security.md](file:///home/osmon/Desktop/Experiments/gstories/docs/audits/gatehouse_system_review_security.md#L121-L125), [09_review_fixes.md](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/briefs/09_review_fixes.md#L121).
   - **Fix:** Add finding 9 to §1's accepted-gaps list (and mention finding 5 alongside 1, 6, and 10 in the intro).
   - **Blocking:** No (note).
