# Expression record: succession increment A1 (`gs-appoint`) on aiserver, and the first appointments

No secrets, addresses or household details in this record.

## Build

| Field | Value |
|---|---|
| Design | `royalty/APPOINTMENTS.md` draft 0.2 (Gemini, geneline rounds 1–3) |
| Code | `royalty/succession/gs-appoint` `2fb11844…8898`, `gs_appoint_install.sh` `9758248d…239b` (reviewed commit `f2c998cb`; merged `f553bff0`) |
| Builder | Royal succession build chat (Antigravity/Gemini); installed by the owner (root route) |
| Reviews | Hermes R1, R2; Opus R3 clean LGTM (`docs/audits/gs_appoint_r*.md`) |
| Rehearsal | Proving Ground 2027-01-01, all six steps PASS (`nobility/proving_ground/HANDOFF.md`) |
| Owner's go | 2027-01-01: keep the root-owned file (not Titan-signed tags); install and record both generations |

## Checks

| Check | Result | Evidence |
|---|---|---|
| Root copies | pass | 2/2 hashes match in `/root/run/succession/` (owner checked) |
| `apply`, `check` | pass | `ALL PASS (10/10)` each; `gs-appoint` `bin_t`; `/etc/gstories/` and `appointments.d/` `root:root 0755` `etc_t` |
| Generation 1 recorded | pass | `--add-gen 1 … --status ended --ended 2027-01-01`; diff shown; owner typed `yes` |
| Generation 2 appointed | pass | `--add-gen 2 --agent gstories-royal-chat-gen2 --appointed 2027-01-01`; diff shown; owner typed `yes` |
| Pinned | pass | seed commit `50b6d61805b1e074642b78b3a432bcfd38761b2c`, seed sha256 `fac4aa9b…dab2`, review `docs/audits/geneline_gen1_r3_gemini.md` `4ac2cf2f…d78f` |
| `--check` as `osmon` | pass | exit 0; prints generation 2's active line |
| File | pass | `/etc/gstories/appointments` `root:root 0644` `etc_t`, sha256 `c3d418cb80f1d2caf94cde7dfb966201a0cd8cb7f895210d44fb08dac5ada69d`; `osmon` write refused |
| History | pass | one snapshot + `.sha256` in `appointments.d/`, both `root:root 0444` `etc_t` |
| Denials | pass | `ausearch` from the start of the install (21:54:32): `<no matches>` |
