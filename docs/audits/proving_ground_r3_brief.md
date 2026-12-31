# Security & Correctness Review Brief: Proving Ground 0.3 (Round 3 — Final Claude Goldfish)

You are performing a read-only security and correctness review of the Proving Ground 0.3 scripts in `nobility/proving_ground/`, following up on Round 2 (`docs/audits/proving_ground_r2_claude.md`).

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply the criteria, threat model, and reporting style in `docs/reviewers/security-architect.md`.
- Read `nobility/proving_ground/HANDOFF.md`, `nobility/proving_ground/ANSWERS.md`, and `docs/audits/proving_ground_r2_claude.md`.
- Review these exact 5 files:
  1. `nobility/proving_ground/pg_host_setup.sh`
  2. `nobility/proving_ground/proving-ground.service`
  3. `nobility/proving_ground/proving-ground-run`
  4. `nobility/proving_ground/50-proving-ground.rules`
  5. `nobility/proving_ground/proving-ground`

## Changes Applied Since Round 2

- **B1 (`proving-ground`)**: Extracted `fence_check()` and called it on every `cmd_start` (stopping the VM on any failure); `cmd_start` now refuses a disk without a `clean` snapshot unless called from `cmd_create` (`cmd_start 1`); added `CREATING=1` guard in `cleanup()` trap plus explicit `cmd_stop` on `cloud-init` failure so an interrupted or failed `create` always stops the VM.
- **N1 (`proving-ground.service`, `proving-ground`)**: Tightened `ReadWritePaths=/var/lib/proving-ground/vm` so `gs-proving` cannot write to `images/` or `vm.env`; `cmd_create` now re-verifies `$base` against `$base.sha256` before creating the overlay disk.
- **N2 (`proving-ground.service`)**: Added `InaccessiblePaths=-/run/tailscale -/run/dbus -/run/user` (verified `/run/tailscale`, `/run/dbus`, `/run/user` exist on host; no podman/docker/libvirt sockets present).
- **N3 (`proving-ground`)**: `fence_check()` now probes the guest's default gateway on `$SSH_PORT` (testing `--no-map-gw` against passt's own host loopback listener), probes each target from the host first to report `host reachable` vs `host unreachable — inconclusive alone`, and treats SSH exit `255` as a hard error instead of "blocked".
- **N4 (`proving-ground-run`)**: Added `-S none --no-dhcp-search` to `passt` (verified from installed `passt(1)` man page).
- **N5 (`proving-ground-run`)**: Stop helper now reads until the `(qemu)` prompt before sending `system_powerdown\n`, reads once more before closing, and logs a warning to stderr if the 80 s wait expires.
- **N6–N8 (`proving-ground`)**: Added `|| true` inside `sums`, `line`, and `base_image` pipelines so `set -e`/`pipefail` doesn't exit silently before `die`; fixed low-memory error to point to `MEM_MB` in `vm.env`; added `-F none` and `-o ClearAllForwardings=yes` to `ssh_opts`.
- **N9 (`proving-ground-run`)**: Added `-sandbox on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny` to `$QEMU`.
- **N10–N12 (`pg_host_setup.sh`)**: `check` now verifies exact modes (`755`/`644`/`644`), `cmp -s` against `$SRC_DIR` when present, and both `100.64.0.0/10` and `::/0` in `IPAddressDeny`; `rollback` refuses to proceed if the unit stays active, preserves markers and returns non-zero if `gpasswd`/`userdel`/`dnf remove` fails or is declined, and drops `-y` from `dnf remove`.

## Host Facts Verified

- Fedora 45: `/usr/lib/udev/rules.d/50-udev-default.rules` sets `/dev/kvm` to `0666 root:kvm`; Fedora Cloud `CHECKSUM` files are clearsigned; `systemd.resource-control(5)` uses allow-else-deny-else-allow semantics; `bash -n` and `systemd-analyze verify` pass cleanly.

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- Verify that B1 and N1–N12 are properly addressed without introducing regressions.
- Note any remaining residual risks plainly.

