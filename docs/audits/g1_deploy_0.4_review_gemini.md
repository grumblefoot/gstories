<!-- Gemini (agy-goldfish, gemini-4-neon-medium), 2026-12-30, run by the royal chat on plan 0.4 sha256 36b2970e…c4ab. The royal chat checked both notes against the plan text: both hold. -->

**LGTM**

### Round 2 findings

| # | Finding | Status | Note |
|---|---|---|---|
| 1 | `Requires=` stops the v0.1 stack without restarting it (blocking) | Resolved | D2 step 5 and §4 D2 rollback now explicitly start `tailscaled`, the six stack units, and `spm-postgres` (as `spm`), matching `h1_build.sh`. |
| 2 | Validate `egress.nft` with `nft -c -f` before overwriting the live file | Resolved | D2 step 1 runs `nft -c -f` on the candidate before replacing `/etc/nftables/egress.nft`, and step 2 adds a 5-minute dead-man's switch. |

### 0.4 change (copy-then-hash to `/root/run/`)

- **Order & TOCTOU:** Correct. Copying `gatehouse-install.sh` from `~/staging-gh/` into a root-owned `0700` file under `/root/run/`, then hashing and running that copy, closes the window for a non-root user (`osmon`) to swap the installer between check and run. Inside [gatehouse-install.sh](file:///home/osmon/Desktop/Experiments/gstories/gatehouse/deploy/gatehouse-install.sh), staged sources and wheels are likewise copied into a root-owned `0700` `$STAGE` directory, checked for non-regular files/symlinks, verified against the embedded manifests, and installed from `$STAGE`.
- **Hash provenance:** Sound in intent—the reference hash comes from off-box output rather than `~/staging-gh/` or the build chat's summary, so neither the build chat nor `osmon` can alter it. See non-blocking note 1 below on wording.

### New findings (non-blocking)

1. **D0 & D1 — `/root/run/` creation, `~` expansion, and hash-source wording**
   - **What:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L61-L65) runs `install -o root -g root -m 0700 ~/staging-gh/gatehouse-install.sh /root/run/gatehouse-install.sh` without creating `/root/run/` first, uses `~` in a root command, and cites "the reviewer's own output" for the SHA-256.
   - **Failure scenario:** `install` fails with `ENOENT` if `/root/run/` does not exist yet or if `~` expands to `/root` in a root shell; a read-only goldfish reviewer without a shell cannot run `sha256sum`, so the operator may wonder which output to compare against.
   - **Fix:** Create `/root/run` first (`install -d -o root -g root -m 0700 /root/run`), use an explicit source path (`/home/<admin>/staging-gh/gatehouse-install.sh`), and state "Royalty's (or the reviewer's) own output—never the build chat's summary or a file in `~/staging-gh/`."
   - **Blocking:** No.

2. **D2 — 5-minute dead-man's switch vs. model reload time**
   - **What:** [12_plan_E7b_G1_deploy.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/12_plan_E7b_G1_deploy.md#L106-L120) arms `systemd-run --on-active=5m` before restarting `egress-rules` and cancels it only after all step-6 checks—including LLM stack health after model reload ("a few minutes", P5)—pass. Step 5 also lists the six stack units before `spm-postgres`.
   - **Failure scenario:** If model reload plus the `systemd-run` egress checks exceed 5 minutes, the dead-man's switch fires and rolls back a healthy deployment; starting `spm-engine` before `spm-postgres` can cause transient startup errors.
   - **Fix:** Name the timer unit explicitly (so cancellation is deterministic), cancel it once `tailscaled`, SSH, and the egress checks succeed (or lengthen the window past worst-case model reload), and start `spm-postgres` before `spm-engine`/`spm-proxy` in the D2 script.
   - **Blocking:** No.
