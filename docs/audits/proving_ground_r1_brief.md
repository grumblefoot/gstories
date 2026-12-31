# Security & Correctness Review Brief: Proving Ground 0.3 (Round 1)

You are performing a read-only security and correctness review of the Proving Ground 0.3 scripts in `nobility/proving_ground/`.

## Rules & Scope

- Read-only review. Do NOT read `logs/`, `qa-logs/`, `.env`, credentials, or SillyTavern data.
- Apply the criteria and threat model in `docs/reviewers/security-architect.md`.
- Read `nobility/proving_ground/HANDOFF.md` for context and decided points (do not reopen decided points).
- Review these exact 5 files:
  1. `nobility/proving_ground/pg_host_setup.sh`
  2. `nobility/proving_ground/proving-ground.service`
  3. `nobility/proving_ground/proving-ground-run`
  4. `nobility/proving_ground/50-proving-ground.rules`
  5. `nobility/proving_ground/proving-ground`

## Focus Areas (5 items)

1. **Root-route host setup (`pg_host_setup.sh`)**: privilege safety, symlink/TOCTOU hazards, package install/rollback safety, SELinux relabeling, and `check` accuracy on Fedora 45.
2. **Network fence (`proving-ground.service` + `proving-ground-run`)**: verify `IPAddressAllow`/`IPAddressDeny` rules, IPv4-only / IPv6 deny, `passt --no-map-gw`, localhost exposure, DNS resolvers, and whether the guest can reach aiserver's tailnet, LAN, or localhost services.
3. **Privilege & isolation boundary (`proving-ground.service`, `proving-ground-run`, `50-proving-ground.rules`)**: systemd hardening directives, `gs-proving` group boundary vs `osmon`, socket permissions (`/run/proving-ground`), polkit rule tightness, and `vm.env` / disk / seed / console.log handling.
4. **Operator script (`proving-ground`)**: Fedora image fetch & `gpgv` verification chain, cloud-init seed generation, SSH options (`known_hosts`, `StrictHostKeyChecking`), fence check reliability in `create`, and `reset`/`destroy` safety.
5. **Consistency & edge cases**: version/naming consistency, error handling, quoting, exit codes, and rollback/re-run idempotency.

## Output Format

- Start with a clear verdict: **LGTM** or **LGTM with changes** / **Changes required** (distinguish Blocking vs Non-blocking findings).
- For each finding: exact file and line(s), weakness, concrete attack or failure path, and minimal recommended fix.
- Separate what you verified from files from what you infer from experience.
- Note plainly what is already solid.

