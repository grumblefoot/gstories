# S4: Isolated network

Version 0.1 (draft), 2026-12-18.

## 1. Purpose and boundary

The service host sits on a network segment of its own. If the host is taken over, the attacker
must not be able to reach the household network, and household devices must not be able to reach
the host. The segment gives the host internet access (for the tunnel, updates and the admin
network) and nothing else.

**Not its job:** the host's own firewall (S5), which is the second, independent wall.

## 2. Inherits

`00_context.md`; S5 (host firewall, the second wall); S6 (admin network); S7 (tunnel).

## 3. Assets and attackers

Protects: the household (the most important asset).
Attackers: anyone controlling the host after a break-in (via A1, A2, A3, A5); A4 (a device on the
same segment); A7 (someone who learns the segment's passphrase).

## 4. Requirements

The segment
- **S4-R1** The host MUST be the only device on its segment.
- **S4-R2** The segment MUST NOT route, bridge or forward to the household network in either
  direction, on IPv4 or IPv6, including link-local addresses, broadcast and multicast discovery.
- **S4-R3** From the segment, the router MUST answer only the services the host needs to get an
  address and resolve names (address assignment, DNS). Its admin interface, file sharing, remote
  access, UPnP and other services MUST NOT answer.
- **S4-R4** The segment MUST give the host outbound internet access only (the tunnel, updates,
  the admin network's coordination, time).
- **S4-R5** The isolation MUST hold on every access point that could carry the segment; if
  extenders or mesh nodes can't be proved isolated, the segment is limited to the main router.

The host's link
- **S4-R6** The host MUST have exactly one network path in live service: the segment. Any other
  interface (wired ports, other radios) MUST be disabled below the operating system (firmware
  setting) where possible, and the operating system's profiles for it removed.
- **S4-R7** If the host's link fails while live, no other path may be connected until the public
  edge's tunnel is stopped (procedure, S7).

Access to the segment
- **S4-R8** Joining the segment MUST need strong authentication (WPA3-Personal or better for
  wifi) with a long random passphrase.
- **S4-R9** The passphrase MUST be made and entered by the owner only, at the host's console and
  the router, and MUST NOT enter any agent session, git repository, recipe, install media or
  expression record. A passphrase that ever appeared in one is retired.

Proof
- **S4-R10** Isolation MUST be proved by test, not assumed from the router's settings, before the
  tunnel opens and after every router firmware update or network change.
- **S4-R11** The host MUST re-run the outbound isolation probes daily and alert the owner on any
  reply from a household address or any new interface or route. With the host firewall on, this
  proves the host's wall, not the router's; the router's isolation is re-proved by hand (both
  passes) after every router firmware update or network change (R10).

## 5. Checks

Each check is run twice: first with the host's own firewall block (S5) off, to prove the network;
then with it on, to prove the host.

| ID | Proves | What must be observed |
|---|---|---|
| S4-C1 | R1, R5 | The router lists only the host on the segment; the host is connected to the main router (or a proved-isolated access point). |
| S4-C2 | R2 | From the host: no reply from any household device, wired or wireless, by ping and port scan, on IPv4, global IPv6 and link-local IPv6; household names don't resolve; the host's neighbour tables show only the gateway. From a household device: no reply from the host. |
| S4-C3 | R3 | On the segment's gateway address only address assignment and DNS answer; a scan of common admin and sharing ports and UPnP discovery find nothing. |
| S4-C4 | R4 | Internet, DNS, the tunnel provider and the admin network's coordination work from the host. |
| S4-C5 | R6 | The host shows only the segment's interface; the disabled interfaces don't appear to the OS. |
| S4-C6 | R8, R9 | The segment uses WPA3 or better; the passphrase appears in no repo, recipe, media or record (checked by the owner, not by an agent). |
| S4-C7 | R10 | The test results above are recorded with date and the router's firmware version. |
| S4-C8 | R11 | The daily probe runs and a planted reply (a test device on the segment, then removed) raises the alert. |

## 6. Interfaces

- **Offers to S5:** a single interface whose only legitimate peers are the router's address and
  DNS services and the internet.
- **Expects from S5:** the host firewall drops all private, link-local and unique-local ranges
  except the router's DHCP, DNS and neighbour discovery.

## 7. Open decisions

- Whether the segment hands out IPv6, and if so whether the host uses it.

## 8. Changelog

- 0.1 (2026-12-18): first draft from plan E rev 3, step 2, and its D6 review.
