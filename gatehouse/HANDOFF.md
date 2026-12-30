# Gatehouse hand-off, 2026-12-30

For the royal chat (final inspection and G1 rollout prep). **Slices 0–9 are built, tested,
D6-reviewed (`VERDICT: LGTM`), and committed.** Nothing has been deployed onto AMDServer or pushed.

## Where things stand (updated 2026-12-30)

- **Slice 9 is complete and D6-approved (`VERDICT: LGTM`, Round 3):** built by Antigravity/Gemini
  (`qxvoxurk`, `lvmlrtkk`) from [briefs/09_review_fixes.md](briefs/09_review_fixes.md) and reviewed
  cross-family by Claude Goldfish across 3 rounds
  ([R1](../docs/audits/gatehouse_slice9_code_review_claude.md),
  [R2](../docs/audits/gatehouse_slice9_code_review_r2_claude.md),
  [R3 `LGTM`](../docs/audits/gatehouse_slice9_code_review_r3_claude.md)). Fixes whole-system review
  findings **1 (per-service wall + `ExecStartPre=+` unconditional-drop check), 2, 3, 4, 6 and 7**.
- [SPEC.md](SPEC.md) is unchanged at **0.7** (per [castle_layers.md](../docs/plans/drafts/castle_layers.md): basic user = SPM key only; SillyTavern and Personal Agent = privileged services).
- [CONTRACT.md](CONTRACT.md) is **frozen at v1.1 (owner, 2026-12-30)** with matching [contract/examples.json](contract/examples.json).
- All implementation slices (**Slices 1–9**) are built under `src/gatehouse/`, `deploy/`, and `tests/`, packaged via [pyproject.toml](pyproject.toml).
- Full test suite passes in air-gapped `goldfish-test` on **Python 3.15.3** (`cryptography 51.0.1`,
  `httpx 0.29.0`): **`1,679 passed`** (`-W error`, 0 failures, 0 skipped). `bash -n` passes on
  `deploy/gatehouse-install.sh`, `deploy/check-egress.sh`, and `deploy/make-release.sh`.
- Embedded release manifests are up to date inside [deploy/gatehouse-install.sh](deploy/gatehouse-install.sh)
  (SHA-256: `a3c5f3b1ee7291acc1ad030bdd5e25fec93bcccb2031e15b271ceac18543ddf4`).

## Royal chat, 2026-12-30: done, and stale-release fix completed

- **Contract 1.1 frozen by the owner** (`CONTRACT.md` header and history updated).
- **G1 plan 0.4:** the installer is copied to a root-owned path, then hashed and run from there.
- **Stale release fixed (2026-12-30):** re-ran `deploy/make-release.sh` to refresh the embedded hashes
  for `src/gatehouse/sessions.py` (`1fa8c6de...`) and `deploy/check-egress.sh` (`80177bb5...`),
  verified all **1,679 tests passing** (`-W error`, Python 3.15.3) and `bash -n` on all three deploy
  scripts, and committed (`xxqttovv`). Verified installer SHA-256:
  `a3c5f3b1ee7291acc1ad030bdd5e25fec93bcccb2031e15b271ceac18543ddf4`. Ready for G1.
- **Worktree migration & re-verification (2026-12-30):** moved the Gatehouse build chat to the
  isolated worktree (`/home/osmon/.gemini/antigravity/worktrees/gstories/gstories_gatehouse`,
  branch `gstories_gatehouse`), merged `main` (`a197c64`), and re-verified on the worktree:
  **`1,679 passed in 25.20s`** (`-W error`, using `/home/osmon/Desktop/Experiments/gstories/.venv/bin/python`),
  `bash -n` clean on all three deploy scripts, and installer SHA-256 unchanged
  (`a3c5f3b1ee7291acc1ad030bdd5e25fec93bcccb2031e15b271ceac18543ddf4`). Ready for Royalty inspection.

## Next actions for the royal chat (before G1 starts)

1. ~~Freeze [CONTRACT.md](CONTRACT.md) v1.1~~ — done 2026-12-30.
2. ~~Update [12_plan_E7b_G1_deploy.md](../docs/plans/drafts/12_plan_E7b_G1_deploy.md)~~ — done (G1 plan 0.4).
3. Verify the installer SHA-256 (`a3c5f3b1ee7291acc1ad030bdd5e25fec93bcccb2031e15b271ceac18543ddf4`)
   and proceed with G1 deployment on the owner's go.

## The main design point

`home` talks to the internet, so assume it can be hacked. It can tell `front` one thing only: "Google
verified this person". `front` holds the sessions and serves the passkey and SPM key confirm pages
itself, on its own web origin (port 8446 in plan E7b). Basic users receive an SPM key only (zero
service doors on the home page); SillyTavern and Personal Agent are privileged services.

## Build & D6 review record

| Step | `jj` change | Deliverables | Tests | D6 review |
| :--- | :--- | :--- | ---: | :--- |
| Spec 0.7 | `yoqwltlt` | `SPEC.md` 0.7 (basic vs privileged user split) | — | — |
| Slice 0 | `wrnxyvuz` | Frozen `CONTRACT.md` v1.0, `contract/examples.json` | — | [gatehouse_slice0_contract_r3_gemini.md](../docs/audits/gatehouse_slice0_contract_r3_gemini.md) (`LGTM`) |
| Slice 1 | `uwylkyzz` | Sign-in, whitelist, append-only `google_ids`, home events (`GH-C1`, `C2`, `C13`, `C14`) | 448 | [gatehouse_slice1_code_review_gemini.md](../docs/audits/gatehouse_slice1_code_review_gemini.md) (`LGTM`) |
| Slice 2 | `mopwnzmz` | Front sessions, refusals, session API (`GH-C3`, `C4`, `C13`) | +274 | [gatehouse_slice2_code_review_gemini.md](../docs/audits/gatehouse_slice2_code_review_gemini.md) (`LGTM`) |
| Slice 3 | `yqktmmqz` | Framing, device binding, rate limits, `AF_UNIX` `home_channel`, `front_server` core (`GH-C4`, `C8–C10`, `C13`, `C15`) | +191 | [gatehouse_slice3_code_review_gemini.md](../docs/audits/gatehouse_slice3_code_review_gemini.md) (`LGTM`) |
| Slice 4 | `qktvpvll` | WebAuthn passkeys, CBOR parser, confirm-site flow, passkey admin (`GH-C19`, `C13`) | +254 | [gatehouse_slice4_code_review_gemini.md](../docs/audits/gatehouse_slice4_code_review_gemini.md) (`LGTM`) |
| Slice 5 | `noqqzylp` | SPM key lifecycle & routes + `front_server`/`confirm_site` integration (`GH-C11`, `C8`/`C10`/`C14`/`C15` key paths, `C13`) | +182 | [gatehouse_slice5_code_review_gemini.md](../docs/audits/gatehouse_slice5_code_review_gemini.md) (`LGTM`) |
| Slice 6 | `pktsqokn` | Home page & Unix-socket `home_server`, basic-user zero-doors layout (`GH-C6`, `C7`, `C13`) | +116 | [gatehouse_slice6_code_review_gemini.md](../docs/audits/gatehouse_slice6_code_review_gemini.md) (`LGTM`) |
| Slice 7 | `ytmmonxk` | Offline log watcher & collector; zero network imports in `watcher.py` (`GH-C16`, `C13`) | +128 | [gatehouse_slice7_code_review_gemini.md](../docs/audits/gatehouse_slice7_code_review_gemini.md) (`LGTM`) |
| Slice 8 | `wxnoqppl` | `pyproject.toml`, CLI entrypoints (`home_main`, `front_main`, `watcher_main`), systemd units, installer, E2E TLS + `AF_UNIX` suite (`GH-C5` simulated, `C17`, `C18`, `C13`) | +36 | [gatehouse_slice8_code_review_gemini.md](../docs/audits/gatehouse_slice8_code_review_gemini.md) (`LGTM`) |
| Slice 9 | `qxvoxurk`, `lvmlrtkk`, `xxqttovv` | Whole-system security review fixes (findings 1, 2, 3, 4, 6, 7), `check-egress.sh`, `make-release.sh`, embedded manifests + TOCTOU-safe `$STAGE` install, Contract 1.1 (frozen 2026-12-30) | +50 | [gatehouse_slice9_code_review_r3_claude.md](../docs/audits/gatehouse_slice9_code_review_r3_claude.md) (`LGTM`) |

*(Pre-build spec and Slice 0 brief review history: `../docs/audits/gatehouse_spec_review_*.md` and `../docs/audits/gatehouse_slice0_r1..r8_*.md`.)*

## How to re-verify locally

From the main repo root (`/home/osmon/Desktop/Experiments/gstories`):

```bash
goldfish-test --cwd /home/osmon/Desktop/Experiments/gstories -- bash -n gatehouse/deploy/gatehouse-install.sh gatehouse/deploy/check-egress.sh gatehouse/deploy/make-release.sh
goldfish-test --cwd /home/osmon/Desktop/Experiments/gstories -- env PYTHONPATH=gatehouse/src .venv/bin/python -m pytest -p no:cacheprovider -W error gatehouse/tests/ -q
```

From the isolated worktree (`/home/osmon/.gemini/antigravity/worktrees/gstories/gstories_gatehouse`),
which does not contain `.venv` (and note: `goldfish-test --cwd` currently refuses paths under
`~/.gemini/` as forbidden auth/secret paths):

```bash
bash -n gatehouse/deploy/gatehouse-install.sh gatehouse/deploy/check-egress.sh gatehouse/deploy/make-release.sh
env PYTHONPATH=gatehouse/src /home/osmon/Desktop/Experiments/gstories/.venv/bin/python -m pytest -p no:cacheprovider -W error gatehouse/tests/ -q
```

## Notes and open items before AMDServer deployment (step G1)

**G1 is planned and is not this workspace's job.** The royal chat runs the deployment in a window the
owner opens: [../docs/plans/drafts/12_plan_E7b_G1_deploy.md](../docs/plans/drafts/12_plan_E7b_G1_deploy.md),
draft 0.4.

**Owner decisions, 2026-12-29:**
- **The home site is on 8443.** `front` keeps an empty `CapabilityBoundingSet=`; at 9c Cloudflare
  serves 443 in front of it.
- **G1 is owner-only.** No other user goes on the whitelist until the watcher cell's collector (WG) and
  ntfy are live. The gap is accepted in writing (review finding 5).
- **Review finding 9 is accepted:** a hung `home` takes all ports down through GH-R16. It affects
  availability only.
- **Gatehouse goes ahead of the per-user containers.** G1 is discovery on the real host: Google sign-in,
  the certificate, passkeys, the outbound rules. G2/G3 plug in afterwards. G4, moving users and closing
  8000, waits for G2/G3 and WG.

**Deployment notes from the build (approved in D6):**

1. **Port:** decided 8443 (above). [deploy/gatehouse-front.service](deploy/gatehouse-front.service) keeps an empty `CapabilityBoundingSet=` / `AmbientCapabilities=`; don't uncomment `CAP_NET_BIND_SERVICE`.
2. **Socket directory permissions:** `/run/gatehouse` is provisioned as `0750 gh-home:gh-channel` so `home` creates `home.sock` itself for `SO_PEERCRED` peer checks.
3. **TLS cert renewal:** `LoadCredential=` snapshots the cert/key at service start, so certificate renewal must restart `gatehouse-front.service`.

**Host-level checks remaining on AMDServer:**

- **GH-C5** in a real browser (cross-origin cookie/session check).
- **GH-C12** egress and service-account isolation on host.
- `chattr +a` on `google_ids.jsonl` on the target filesystem.
- **GH-C18** external port scan after startup.

**Pre-rollout prerequisites (carried over from plan E7b):**

- P7 is corrected (2026-12-28): aiserver keeps SSH and 8443. The owner still has to run its firewall script and set the tailnet policy.
- Ports open one step at a time (plan E7b 3.6) and every change is recorded the same day (plan E7b 6).
- The owner creates a Google Cloud OAuth sign-in client for Gatehouse.
- ~~Decide how watcher alerts reach the owner from `aiserver`~~: decided (owner, 2026-12-29). `watcher_collector` runs inside the aiserver watcher cell (`gs-watch`), fetches through AMDServer's `gsmon` forced command, and alerts through ntfy. See `nobility/watcher/HANDOFF.md`, increment WG.

Moving Personal Agent is a separate task with its own hand-off, in the Personal Agent repo.
