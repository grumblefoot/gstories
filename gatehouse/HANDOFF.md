# Gatehouse hand-off, 2026-12-29

For the next elephant chat. **Slices 0–8 are built, tested, D6-reviewed (`VERDICT: LGTM`), and committed.** Nothing has been deployed onto AMDServer or pushed.

## Where things stand

- [SPEC.md](SPEC.md) is at **0.7** (updated per [castle_layers.md](../docs/plans/drafts/castle_layers.md): basic user = SPM key only; SillyTavern and Personal Agent = privileged services).
- [CONTRACT.md](CONTRACT.md) is **frozen at v1.0** with [contract/examples.json](contract/examples.json) (all 6 round-8 reviewer notes incorporated).
- All implementation slices (**Slices 1–8**) are built under `src/gatehouse/`, `deploy/`, and `tests/`, packaged via [pyproject.toml](pyproject.toml).
- Full test suite passes in air-gapped `goldfish-test`: **`1,629 passed`** (`-W error`, 0 failures, 0 skipped), and `bash -n deploy/gatehouse-install.sh` passes.
- Every slice passed an independent cross-family D6 review (`VERDICT: LGTM`).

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

*(Pre-build spec and Slice 0 brief review history: `../docs/audits/gatehouse_spec_review_*.md` and `../docs/audits/gatehouse_slice0_r1..r8_*.md`.)*

## How to re-verify locally

From the repo root (`/home/osmon/Desktop/Experiments/gstories`):

```bash
goldfish-test --cwd /home/osmon/Desktop/Experiments/gstories -- bash -n gatehouse/deploy/gatehouse-install.sh
goldfish-test --cwd /home/osmon/Desktop/Experiments/gstories -- env PYTHONPATH=gatehouse/src .venv/bin/python -m pytest -p no:cacheprovider -W error gatehouse/tests/ -q
```

## Notes and open items before AMDServer deployment (step G1)

**Deployment notes from the build (approved in D6):**

1. **Port `:443` vs `:8443`:** [deploy/gatehouse-front.service](deploy/gatehouse-front.service) defaults to empty `CapabilityBoundingSet=` / `AmbientCapabilities=` (`:8443`). Binding `:443` directly requires uncommenting `CAP_NET_BIND_SERVICE` as noted in the unit file.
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
- ~~Decide how watcher alerts reach the owner from `aiserver`~~: decided (owner, 2026-12-29). `watcher_collector` runs inside the aiserver watcher cell (`gs-watch`), fetches through AMDServer's `gsmon` forced command, and alerts through ntfy. See `cells/watcher/HANDOFF.md`, increment WG.

Moving Personal Agent is a separate task with its own hand-off, in the Personal Agent repo.
