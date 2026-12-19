# S6: Admin access

Version 0.1 (draft), 2026-12-18.

## 1. Purpose and boundary

The owner administers the host over a private admin network (for example a tailnet) from one
named admin device. No one else gets in, and the host can't use the admin network to reach
anything.

## 2. Inherits

`00_context.md`; S5 (host); S4 (the host has no other path once live); S7 (edge secrets are
delivered this way).

## 3. Assets and attackers

Protects: the owner's admin credentials and devices, the household devices on the admin network.
Attackers: anyone controlling the host after a break-in (who would try to use the admin network to
move to the owner's devices); A1 (scanning for admin services); A6 (a tricked agent).

## 4. Requirements

- **S6-R1** Remote admin MUST be possible only over the admin network, only from the named admin
  device, and only to the host's admin service.
- **S6-R2** The host MUST NOT be able to start any connection to any device on the admin network.
  Its membership allows inbound admin only; no routes to other networks, no exit node.
- **S6-R3** Admin logins MUST use keys held on hardware keys; no passwords.
- **S6-R4** Joining the host to the admin network MUST use a single-use, short-lived, tagged
  enrolment key, created on the admin device and entered by the owner at the console. It never
  goes on install media, in git, or through an agent.
- **S6-R5** Break-glass access is the physical console. There MUST be no other recovery path.
- **S6-R6** No agent or other machine holds a standing key to the host in live service. (Test-phase
  access from the dev machine ends at the rebuild.)
- **S6-R7** Admin sessions MUST be logged on the host (who, when, from where; not keystrokes).
- **S6-R8** SHOULD use the admin network's signing feature (for example Tailnet Lock), so a
  compromise of the network's coordination service can't add devices.
- **S6-R9** The host's admin service MUST NOT allow forwarding of connections or sockets.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S6-C1 | R1 | Admin login works from the admin device; fails from other admin-network devices, the segment and the internet. |
| S6-C2 | R2 | From the host, connections to every admin-network device fail; the host's peer list shows only what the policy allows. |
| S6-C3 | R3 | Password login fails; key login needs the hardware key. |
| S6-C4 | R4 | The enrolment key can't be reused and has expired; it appears in no repo, media or record. |
| S6-C5 | R6 | No authorised key on the host belongs to an agent or a dev machine. |
| S6-C6 | R7 | An admin session appears in the log. |
| S6-C7 | R9 | Port and socket forwarding attempts over the admin service fail. |

## 6. Interfaces

- **Offers to S7:** the only route for delivering edge secrets to the host.
- **Expects from S5:** the admin service bound to the admin interface only.

## 7. Open decisions

- Which device is the admin device.
- Whether to turn on the admin network's signing feature (R8).

## 8. Changelog

- 0.1 (2026-12-18): first draft from plan E rev 3, step 4, and its D6 review.
