# S8: Rebuild and supply chain

Version 0.3 (draft), 2026-12-20.

## 1. Purpose and boundary

The host is built from reviewed text, from a wiped disk, with fresh secrets, every time. Everything
it runs comes from pinned, verified sources. A rebuild is the way to recover from doubt.

## 2. Inherits

`00_context.md`; every spec (the recipe builds all of them); S6 and S7 (secrets that are not in the
recipe).

## 3. Assets and attackers

Protects: the integrity of everything on the host.
Attackers: A5 (crafted model files, packages, images); A6 (a tricked agent changing the recipe or
the media).

## 4. Requirements

The recipe
- **S8-R1** The whole host MUST be buildable from a recipe: an unattended installer answer file plus
  setup steps, kept as short text in the repo, holding no secrets.
- **S8-R2** The owner MUST read the recipe's changes since the last build (as a diff) before each
  rebuild.
- **S8-R3** Each rebuild MUST start from a wiped disk and a verified, signed operating system image.
- **S8-R4** Install media MUST be written and its hash checked by the owner (as administrator), not
  by an agent. Data and admin rights flow one way: dev machine to host, by the media only.
- **S8-R5** The host MUST end each rebuild with no dev-machine key, no password-free administrator
  rights, no test-phase leftovers, Secure Boot on and disk encryption on (S5-R13).

Pinning and verification
- **S8-R6** Every source MUST be pinned and verified: OS packages from signed repositories; service
  source at a full commit id; container base images by digest; language dependencies by hash,
  locked and fetched for the target host's exact interpreter version, ABI and platform when staged
  on another machine; multi-file staged trees packaged as a single hash-verified archive that
  preserves symbolic links and is extracted with every link target confined to the tree; model files by SHA-256 checked against the publisher's own published
  hashes.
- **S8-R7** Model files MUST reach the host on the install media or another offline path, not
  downloaded by the host.
- **S8-R8** A kernel or driver fix the hardware needs MUST come from the distribution's kernel, or
  from a build whose patch and source hashes are pinned in the repo; no hand-copied binaries.
- **S8-R13** A self-built kernel or module MUST be signed so it boots with Secure Boot on: with an
  owner-enrolled signing key, made fresh at each rebuild on the host or kept offline by the owner
  (open decision), never in git or on agent-reachable machines.
- **S8-R9** Pinned versions MUST be reviewed on a schedule (monthly, plus security notices for the
  model server, SPM's dependencies and the OS); each bump goes through review and the checks.

Secrets
- **S8-R10** Every secret MUST be generated fresh on the host during the rebuild, or (for edge and
  admin-network enrolment) entered by the owner afterwards (S6-R4, S7-R8). No secret survives a
  rebuild.

Proof
- **S8-R11** After every rebuild, all specs' checks MUST be run and recorded before the tunnel opens.
- **S8-R12** Rebuilding the same recipe twice SHOULD give hosts that pass the same checks; required
  after major recipe changes.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S8-C1 | R1 | A rebuild from the recipe alone, with no hand steps beyond those the recipe names, gives a working host. |
| S8-C2 | R2, R4 | The record shows the reviewed diff and the media hash checked by the owner. |
| S8-C3 | R3 | The disk was wiped and the OS image's signature verified (recorded). |
| S8-C4 | R5 | No dev-machine key, no password-free admin rights, no test files; Secure Boot and encryption on. |
| S8-C5 | R6, R8 | Every running component matches its pin; staged language packages install offline with no index access on the target interpreter ABI, and staged archives verify by hash with symbolic links intact; model hashes match the publisher's; the kernel fix comes from a pinned source. |
| S8-C6 | R7 | The host made no download of model files. |
| S8-C7 | R10 | Every secret differs from the previous build's (compared by fingerprint, never by value). |
| S8-C8 | R11, R12 | All checks pass and are recorded after the rebuild; a second rebuild passes the same. |

## 6. Interfaces

Builds every other spec's expression.

## 7. Open decisions

- Whether the kernel fix is in a distribution kernel by the time of the live rebuild.

## 8. Changelog

- 0.3 (2026-12-20): staged archives extracted with link targets confined to the tree (R6), from
  the Claude D6 review of 0.2.
- 0.2 (2026-12-19): target-ABI dependency locking and single-archive hash verification for
  off-host staged trees (R6, C5) from E7a D6 review 2.
- 0.1 (2026-12-18): first draft from plan E rev 3, decisions E-D5 and steps 8 and 9a, and its D6
  review.
