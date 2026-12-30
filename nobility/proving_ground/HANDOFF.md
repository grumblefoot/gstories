# Proving Ground: hand-off to the Proving Ground cell

Started 2026-12-30 by the royal chat (owner named it). The Proving Ground is a disposable Fedora 45 VM on
aiserver where AMDServer deploys are rehearsed as root, with SELinux enforcing, before they touch the real
box. It will also rehearse the rebuild (plan E 9a). It manages nothing on AMDServer.

## How this doc works

The royal chat writes the job, rules and decided points here, and answers in [ANSWERS.md](ANSWERS.md) on
`main`. This cell writes its status and numbered questions below, newest first, dated. The owner carries
messages.

## What exists (version 0.3, in this folder)

| File | Runs as | Job |
|---|---|---|
| `pg_host_setup.sh` | root (owner's root route) | `apply`/`check`/`rollback`: installs `qemu-kvm-core` + `qemu-img`, the `gs-proving` account, `/var/lib/proving-ground` (2770), the unit, the run script, the polkit rule; adds `osmon` to the group |
| `proving-ground.service` | `gs-proving` | Runs qemu + passt. **The fence:** `IPAddressAllow=localhost`, `IPAddressDeny=` tailnet, LAN, private, link-local, multicast and all IPv6; public IPv4 allowed (package installs). Sockets in `/run/proving-ground` (0700). Not enabled at boot |
| `proving-ground-run` | `gs-proving` | The unit's ExecStart/ExecStop: passt (`-4 --no-map-gw`, SSH only on `127.0.0.1:2222`, public DNS) then qemu in the foreground |
| `50-proving-ground.rules` | polkit | `osmon` may start/stop/restart `proving-ground.service`, nothing else |
| `proving-ground` | `osmon` | Operator tool: `fetch` (Fedora image verified against the signed CHECKSUM payload), `create` (first boot, **fence check**, clean snapshot), `start`/`stop`/`reset`/`ssh`/`status`/`destroy` |

Review so far (Claude wrote 0.1–0.3, so Gemini reviewed): `docs/audits/rehearsal_vm_0.1_review_gemini.md`
and `rehearsal_vm_0.2_review_gemini.md` (old names; the royal chat's notes are in each header). Round 2's
finding 1 was wrong (systemd allows by default after the deny list; checked in the installed man page);
findings 2–5 are applied in 0.3.

**Why a system unit:** the guest's traffic leaves through passt as aiserver, so without a fence it would
carry aiserver's tailnet identity (AMDServer's port 8000). systemd ignores `IPAddressDeny=` in user units
(tested 2026-12-30), so the VM runs as its own account in a system unit.

## The job

1. **Final review of 0.3** under the build-chat flow. It runs as root, so the final round is
   `claude-goldfish` with `docs/reviewers/security-architect.md`. Fix, loop (at most 5 rounds), return with
   the reviewed commit and SHA-256s. Then the owner runs `pg_host_setup.sh apply` through the root route,
   and `proving-ground fetch` + `create` (the fence check must pass).
2. **Rehearsal runbooks**, one per AMDServer step, in this folder: how to make the guest look enough like
   AMDServer for that step (accounts such as `amdserveradmin`, the sshd layout, the egress table, the
   stand-in units), run the step's `apply`/`check`/`rollback` exactly as in the window, and record the
   result (numbers and fixed words only). Order: **W1 + S1** first (the next window), then W2 against the
   guest as a stand-in AMDServer, then G1, then B0/B1.
3. Each rehearsal ends with `proving-ground reset`.

## Decided: don't reopen

- The VM runs as `gs-proving` in a system unit with the address fence; nothing in it reaches the tailnet
  or the LAN. The fence check in `create` must pass before any rehearsal.
- No libvirt, no bridge, no port beyond `127.0.0.1:2222`. No GPU in the guest: model-backed checks stay
  deploy-window checks on AMDServer.
- Root inside the guest is fine (disposable). Root on aiserver is the owner's root route only.
- Nothing from AMDServer's live data goes into the guest (E-D4 when testers exist); rehearsals use the
  repo's scripts and stand-in data.

## Rules

- Branch `proving_ground`, jj workspace `~/Desktop/Experiments/gstories-worktrees/proving_ground`. Use
  `jj`; commit explicit paths, then `jj bookmark set proving_ground -r @-`. Merge `main` with
  `jj new proving_ground main`, `jj commit -m "Merge main into proving_ground"`, then move the bookmark.
- Never `ssh amdserver` or anything under `~/.ssh/cm/`; never `.env` or secrets; no push; no ports,
  tunnels or Cloudflare changes. The guest (`proving-ground ssh`) is fine once the owner has installed it.
- Hermes for text rounds; Claude goldfish for the final round of root or network work. Let `--out` write
  every report; if a run exits non-zero, say so and re-run.

## Builder's status

*(Antigravity: newest first, dated.)*

## Questions for the royal chat

*(Numbered; answers come in ANSWERS.md.)*
