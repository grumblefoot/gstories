# Security & Correctness Review Brief: Proving Ground 0.3 (Round 2 — Final Claude Goldfish)

You are performing a read-only security and correctness review of the Proving Ground 0.3 scripts in `nobility/proving_ground/`.

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply the criteria, threat model, and reporting style in `docs/reviewers/security-architect.md`.
- Read `nobility/proving_ground/HANDOFF.md` and `nobility/proving_ground/ANSWERS.md` for context and decided points (do not reopen decided points).
- Review these exact 5 files:
  1. `nobility/proving_ground/pg_host_setup.sh`
  2. `nobility/proving_ground/proving-ground.service`
  3. `nobility/proving_ground/proving-ground-run`
  4. `nobility/proving_ground/50-proving-ground.rules`
  5. `nobility/proving_ground/proving-ground`

## Context from Round 1 (`docs/audits/proving_ground_r1_hermes.md`) & Host Verification

- Host is Fedora 45 (`aiserver`): `/usr/lib/udev/rules.d/50-udev-default.rules` sets `/dev/kvm` to `0666 root:kvm` by default, and Fedora Cloud `*-CHECKSUM` files are inline PGP clearsigned (verified via `gpgv --keyring ... --output ... CHECKSUM`).
- Per `systemd.resource-control(5)` on this host, `IPAddressAllow=`/`IPAddressDeny=` allow-match grants, else deny-match denies, else default-allows (so `IPAddressAllow=localhost` + `IPAddressDeny=<private/tailnet/LAN/IPv6>` allows public IPv4 egress).
- Changes applied since Round 1:
  - `proving-ground.service` + `proving-ground-run`: passed `$MAINPID` explicitly to `ExecStop` and short-circuited stop wait if unset; added `! -L` symlink checks for `vm.env` and `console.log`; added `198.18.0.0/15` and `192.88.99.0/24` to `IPAddressDeny=`; added `MemorySwapMax=0`, `PrivateIPC=yes`, `ProtectProc=invisible`.
  - `pg_host_setup.sh`: added `gpg` to `NEEDED_TOOLS`; surfaced `restorecon` failures as a warning instead of hiding stderr; filtered `rollback` `dnf remove` to currently installed packages; updated version/prefix strings.
  - `proving-ground`: raised `--max-filesize` to 4 GiB; echoed unit `IPAddressAllow`/`IPAddressDeny` and expanded guest fence probes in `create` (`100.100.100.100/53`, `192.168.1.1/80`, `10.0.0.1/80`, `169.254.169.254/80`) with `destroy` hints on failure.

## What to Check

1. Root-route host installer (`pg_host_setup.sh`): privilege escalation, symlink/TOCTOU, SELinux relabeling, `check`, and `rollback` safety.
2. Network fence (`proving-ground.service` + `proving-ground-run`): tailnet/LAN/IPv6/host-loopback isolation, `passt` flags, DNS resolvers.
3. Privilege & isolation boundary (`proving-ground.service`, `proving-ground-run`, `50-proving-ground.rules`): systemd hardening, `gs-proving` group vs `osmon`, `/run/proving-ground` sockets, polkit rule, `vm.env`/disk/seed/console.log safety.
4. Operator script (`proving-ground`): image fetch & `gpgv` verification, cloud-init seed, SSH options, fence check in `create`, `reset`/`destroy` safety.
5. Correctness, quoting, exit codes, and edge cases.

## Output Format

- Lead with a clear verdict (**LGTM** or **Changes required**), distinguishing Blocking vs Non-blocking findings.
- For each finding: exact file and line(s), weakness, concrete attack or failure path, recommended fix, and cost to the owner.
- Separate what you verified from files/docs from what you infer from experience.
- State plainly where the implementation is already solid.

