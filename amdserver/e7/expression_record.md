# Expression record: plan E step 7a (stack v0.1, partial expression) on AMDServer

No secrets, chat content, IPs, MACs, serials or household details in this record.

## Build

| Field | Value |
|---|---|
| Specs built (ID and version) | Partial expression of S1 0.3, S2 0.3, S5 0.3, S6 0.1, S8 0.3 (S4 deferred entirely in v0.1 per plan E7a) |
| Spec repo commit read | `dedcae5228b06f4f4d11d5bfe2f3bd1210d2ffcf` |
| Environment and version | `environments/amdserver.md` 0.3; Fedora Linux 45 (Server Edition), kernel `7.3.9-300.fc45.x86_64` (patched `amdgpu` VFCT in `updates/`), `python3.14` (3.14.10) |
| Pinned components | SPM `6586fa94735f3649463eb731d346b53d6728919e` (tag `v0.6.0`, archive `5008fedc...`); Python 3.14 lock `6e91c553...` (24 wheels, `--require-hashes`); Postgres `docker.io/pgvector/pgvector:pg16@sha256:1d533553fefe4f12e5d80c7b80622ba0c382abb5758856f52983d8789179f0fb` (aiserver image ID `5fa1d4c74299c466a1a051ed66ce7a44b69cf27b66444a202f7e5592963ed596`); SillyTavern `1.20.1` (upstream tarball `1b017901...`, Node 26 built archive `a32d30dc...` incl. `SPM-Chat-ID` v0.5.0); HauhauCS Gemma 4 26B Q4_K_M (`3c131334...`); Qwen3-Embedding-0.6B-Q8_0 (`06507c7b...`); `llama.cpp` E5 ROCm build `1579b02545274244eb159d204218d8dfab37baf0` (`v1.1.1-dev`); Tailscale `1.98.9-1` RPM (`8e25a1f8...`, GPG key `2596A99EAAB33821893C0A79458CA832957F5868`); Node.js `nodejs26` (`1:26.12.1-2.fc45`, Fedora `dnf` interim exception) |
| Builder | Antigravity (Gemini); 2026-12-20 |
| Owner's go | P0 started 2026-12-20; STOP 1 pending owner/elephant go for P1 |

## Checks

### P0: Staging on aiserver (E-D8, S8-R6, S8-R7)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| P0-hashes | `p0_stage.sh --copy-only`: `sha256sum -c` on AMDServer for all 32 staged files in `~/staging-e7a/` + HauhauCS model in `/srv/models/gguf/` | pass | All 32 staged files and HauhauCS matched `amdserver/e7/staged_hashes.txt` on AMDServer |
| P0-models-publisher | Compared local/AMDServer SHA-256 against Hugging Face LFS OID listings | pass | HauhauCS (`3c131334...`, 16796015520 B) and Qwen3-Embedding-0.6B-Q8_0 (`06507c7b...`, 639150592 B) match publisher OIDs |
| P0-tailscale-sig | `rpmkeys --checksig -v` in isolated rpmdb with Tailscale `repo.gpg` | pass | RSA/SHA256 header + payload signatures OK (`2596A99EAAB33821893C0A79458CA832957F5868`) |
| P0-st-symlinks | Walked `npm ci` build tree (`SillyTavern 1.20.1`, Node v26.0.0) before packing | pass | 34 symlinks, 0 escaping tree; 0 native `.node` addons |
| P0-llama-flags | `llama-server --help` on AMDServer (`1579b025...`) | pass | Confirmed `--fit`, `--no-webui`, `--api-key-file`, `-fa` (`--flash-attn`), `--parallel` all present |

### P1–P6 & Spec checks (S1, S2, S5, S6, S8)

| Check | Method used | Result (pass, fail, not run) | Evidence summary |
|---|---|---|---|
| S1-C1..S1-C16 | Pending P3–P4 | not run | To be executed in P3–P4 |
| S2-C1..S2-C15 | Pending P2 | not run | To be executed in P2 |
| S5-C1..S5-C12 | Pending P1–P5 | not run | To be executed in P1–P5 |
| S6-C1..S6-C7 | Pending P1 & P5 | not run | To be executed in P1 & P5 |
| S8-C5 (staging) | P0 staging + hash verification on AMDServer | pass (partial) | Staged archives, wheels, models, RPM, and OCI archive verified; runtime install checks pending P2–P5 |
| S8-C1..S8-C4, S8-C7..S8-C8 | Deferred to step 9a rebuild | not run | Partial expression (v0.1); full rebuild is step 9a |

## SHOULDs skipped

| Requirement | Reason |
|---|---|
| (none recorded in P0) | |

## Deviations and questions for the spec

- **P0 wheel download `--platform` tags:** `pip download --only-binary=:all:` treats `--platform manylinux_2_28_x86_64` strictly and rejects wheels tagged `manylinux_2_17_x86_64` / `manylinux2014_x86_64` (e.g. `pydantic-core`, `watchfiles`) even though glibc 2.28 is backward-compatible with 2.17. Added `--platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64` alongside `--platform manylinux_2_28_x86_64` when downloading the `uv pip compile` lockfile for `x86_64-manylinux_2_28`.
- **P0 Node.js major version:** aiserver runs Node `v26.0.0`, and Fedora 45 `updates` provides `nodejs26` (`1:26.12.1-2.fc45`), matching SillyTavern `1.20.1`'s `engines.node: ">= 20"`. P4 will install `nodejs26` via `dnf` so both hosts share Node major 26.
- **P0 SPM extension placement:** `SPM-Chat-ID` (`v0.5.0`) was placed in `public/scripts/extensions/third-party/SPM-Chat-ID/` inside the staged SillyTavern archive (read-only to `st`, shared across accounts). P4 will confirm whether SillyTavern 1.20.1 loads it for all users from there or also needs per-user copies under `data/<user>/extensions/`.

## Reviewer (plan D, D6)

| Reviewer | Date | Verdict |
|---|---|---|
| (pending STOP 1 / final review) | | |
