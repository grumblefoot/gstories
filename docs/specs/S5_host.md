# S5: Host hardening, firewall and monitoring

Version 0.3 (draft), 2026-12-20.

## 1. Purpose and boundary

The host runs the service's pieces with least privilege, blocks everything not needed, keeps
itself patched, and tells the owner when something is wrong. It is the second wall behind the
isolated network (S4) and the edge (S7).

## 2. Inherits

`00_context.md`; S4; S6; S7; S8; and every service spec running on it (S1, S2, S3, S10).

## 3. Assets and attackers

Protects: the household (through S4 and this firewall), the admin path, the service's secrets and
users' data.
Attackers: anyone who breaks into a service on the host (A1–A3, A5); A4 (a device on the segment).

## 4. Requirements

Inbound
- **S5-R1** Services MUST NOT listen on the isolated network's interface. Remote admin listens only
  on the admin network (S6). The tunnel connects outbound and opens no inbound port.
- **S5-R2** Local discovery and sharing services (mDNS, LLMNR, network file sharing, web consoles)
  MUST be off.

Outbound
- **S5-R3** The host MUST drop outbound traffic to all private, link-local and unique-local ranges
  (IPv4 and IPv6), except the router's address assignment, DNS and neighbour discovery. Drops are
  logged.
- **S5-R4** Outbound access MUST be tied to identities: each service identity may reach only what
  its spec allows, and name lookups (DNS) are a permission granted per identity too. SPM
  instances, the scheduler gate and the model backends get none. Unlisted identities have no
  outbound access.
- **S5-R19** The host's clock MUST be kept in sync from a trusted time source, and a drift beyond a
  set bound alerts the owner (key expiry and logs depend on it).
- **S5-R5** The tunnel client MUST be able to reach only the key service's local channel (S3) on the host,
  so a mistake at the edge can't route the internet to admin access or other local services.

Least privilege
- **S5-R6** Each service MUST run under its own identity with no administrator rights, no login,
  read-only system files, only the writable paths and devices its spec needs, and the host's
  process restrictions (no new privileges, limited system calls, no namespace creation unless
  required). Service binaries, libraries and administrator-managed static content MUST live in
  administrator-owned read-only paths outside personal home directories. Each service MUST be
  denied every device its spec doesn't list (devices the OS leaves open to all local identities
  included).
- **S5-R7** Mandatory access control (for example SELinux) MUST be enforcing.
- **S5-R8** If a firewall table, an identity rule or a confinement for a service fails to load,
  that service MUST NOT start (fail closed). This dependency MUST cover per-user service managers
  and rootless container runtimes as well as system-level service definitions.
- **S5-R9** Firewall changes by one component MUST NOT wipe another's rules. When a virtual
  network interface (such as an admin-network or tunnel interface) is destroyed and recreated on a
  daemon restart, its firewall zone and rules MUST re-bind automatically without falling back to a
  permissive default zone.
- **S5-R20** Where user file uploads are forbidden, every content directory of the service except
  required runtime state MUST be read-only to the service's identity.
- **S5-R21** Traffic on an interface with no zone binding MUST be dropped: the default zone
  denies all inbound.

Admin rights
- **S5-R10** Administrator rights MUST need the owner's password plus a hardware key touch. No
  password-free administrator rights in live service.
- **S5-R11** Password logins for remote access MUST be off; remote access keys live on hardware
  keys (S6).

Patching and integrity
- **S5-R12** Security updates MUST install automatically; the owner is told when a reboot is due.
- **S5-R13** The host MUST boot with Secure Boot on and full disk encryption unlocked by the TPM
  (physical access is out of scope; this protects drives that leave the host). If the host needs
  a self-built kernel or module (S8-R8), it is signed with an owner-enrolled key as S8-R13 says.
- **S5-R14** A list of hashes of key system and service files MUST be checked regularly, and
  changes reported.

Monitoring
- **S5-R15** The host MUST send the owner a daily "alive" report: service status, failed checks,
  firewall drop counts, the isolation probes (S4-R11), disk use, temperatures, pending updates. A
  missing report raises an alert from off the host (S13-R8).
- **S5-R16** Immediate alerts MUST go to the owner for: an isolation probe failure, a new network
  interface or route, repeated firewall drops from a service identity, a service failing closed,
  hash list changes, and S3's concurrent-use flags past threshold.
- **S5-R17** Alerts and reports MUST contain only enumerated values and counts: no user content,
  keys, secrets, raw paths, headers or other attacker-written text. They go only to the alert
  destination, through the alert sender's own identity (S13-R7).
- **S5-R18** The hardware MUST be protected from sustained load: GPU power and clock limits and a
  heat limit that stops or throttles work before damage.

## 5. Checks

| ID | Proves | What must be observed |
|---|---|---|
| S5-C1 | R1, R2 | A listener list and an external scan of the segment interface show nothing; admin access answers only on the admin network; discovery services are off. |
| S5-C2 | R3 | From each identity, connections to private, link-local and unique-local addresses fail except DHCP, DNS and neighbour discovery to the router; drops are logged. |
| S5-C3 | R4, R5 | Each identity reaches only its listed destinations; the tunnel client can't reach admin access, the model server or any instance directly. |
| S5-C4 | R6, R7, R20 | Each service's identity, rights, binary paths, writable paths and devices match its spec (writing to static content directories fails; opening an unlisted device, including one the OS leaves world-accessible, fails); MAC is enforcing; the exposure score per service is recorded. |
| S5-C5 | R8, R9, R21 | With each firewall table or confinement forced to fail or removed in turn, every protected service — including per-user managers and rootless containers — refuses to start; restarting one firewall component or virtual-interface daemon leaves every other component's rules and virtual-interface zone bindings intact. An interface with no zone binding accepts no inbound connection. |
| S5-C6 | R10, R11 | Administrator rights without the key touch fail; password remote login fails. |
| S5-C7 | R12 | Automatic updates are enabled and a test update installs. |
| S5-C8 | R13 | Secure Boot reports enabled; the disk is encrypted and unlocks only on this host's TPM. |
| S5-C9 | R14 | Changing a listed file is reported in the next check. |
| S5-C10 | R15–R17 | The daily report arrives with the listed contents and no content or secrets; stopping it raises a missing-report alert; each alert trigger, simulated, alerts the owner. |
| S5-C11 | R18 | Under sustained full load, temperatures stay within the environment's limits; the heat limit trips in a test. |
| S5-C12 | R19 | Time sync is active; a forced drift past the bound alerts the owner. |

## 6. Interfaces

- **Offers to every service spec:** separate identities, identity-tied network rules, a secret
  store, confinement, resource limits.
- **Expects from S6:** the admin network interface and its rules. **From S8:** the build.

## 7. Open decisions

- Reboot policy for updates (automatic at a quiet hour, or the owner's go).

## 8. Changelog

- 0.2 (2026-12-19): system-path binaries and read-only content folders (R6, C4); fail-closed
  coverage for per-user managers and rootless containers (R8, C5); virtual-interface zone
  re-binding across daemon restarts (R9, C5) from E7a D6 review 2.
- 0.3 (2026-12-20): R6 denies unlisted devices, including world-accessible ones; the read-only
  content rule moved to its own R20 (C4 remapped); R21 (new) drops traffic on unbound interfaces, with a line in C5;
  from the Claude D6 review of 0.2.
- 0.1 (2026-12-18): first draft from plan E rev 3, step 8, and its D6 review.
