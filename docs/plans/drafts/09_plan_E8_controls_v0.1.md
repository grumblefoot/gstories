<!-- Plan E step 8, refined for the owner's working model of 2026-12-28. Draft. -->
# Plan E, step 8: controls on AMDServer (outbound block, monitoring, admin path, recipe)

DRAFT rev 0.4, 2026-12-28 (0.4: Gemini's round 2; 0.3: round 1, both in section 7; 0.2: the owner's
answers, section 5). Nothing built. Refines plan E step 8 (`../06_plan_E_amdserver.md`) for the owner's working
model: dev and admin stay on aiserver, services are deployed onto AMDServer and tested there with
local users over the tailnet, and the wipe and rebuild (9a) come only once the stack is mature. Plan
D's rules apply: the owner's go before each increment, one reviewer per increment (D6), two before
anything opens to the internet.

How the layers fit together: `castle_layers.md`. Step 8 is the ground they stand on.

## 1. Goal

Controls that hold whatever service runs on AMDServer:

- **Outbound:** AMDServer starts no connection to the internet, the home LAN or the tailnet, with
  four narrow exceptions: Tailscale's own traffic, time sync, the network's own housekeeping (DHCP,
  IPv6 neighbour discovery, and DNS lookups for those programs only), and an update download that
  aiserver starts and that ends by itself (F1). No other account can even look up a name.
- **Monitoring:** the owner hears about an outage or overheating within about 20 minutes, and
  about a changed file within a day, by numbers only, without anyone reading chats.
- **Recipe:** the admin path and the rebuild recipe are written and tested, so 9a is a repeat, not
  an experiment.

**What these controls stop, and what they don't.** They stop background downloads, mistakes, and a
service account that has been taken over (through a card, a chat or a bug) from reaching anything
outside its neighbours, and they make such events visible. They do **not** stop someone who already
has root or the admin account on AMDServer: during the test phase the admin account has password-free
`sudo` for the agents (E-D4), and root can change any rule. That is accepted for a test box on the
home network, and is why 9a wipes and rebuilds with a Titan-key `sudo` (H3).

**Not in this step:** the Gatehouse, the bailey or the forebuilding (`castle_layers.md`). From plan E
step 8, deferred to the 9a/9b plan: the firewall for the wifi interface after the move, the daily
isolation probes and alive push from the isolated network, the tunnel and Cloudflare preparation
(9c), and disk encryption and Secure Boot on the live box (recipe settings only here, applied at 9a).

## 2. What exists today (read 2026-12-28)

| Fact | Consequence |
|---|---|
| `table inet egress` (hook `output` only) drops outbound traffic for `llm`, `spm`, `st`, `stfront` by account, loopback included (each may reach only its listed local ports) | Root, `amdserveradmin` and the system daemons can reach anything. H1 adds host-wide rules **after** these, so they keep working as they are |
| Root timers `dnf-makecache.timer` and `fwupd-refresh.timer` run on their own; `fwupd` is active; `cockpit-packagekit` is installed | AMDServer downloads metadata itself, against E-D8. H1 masks the timers and removes the Cockpit package plugin |
| `chronyd` syncs time from Fedora's internet NTP pool, by name | H1 keeps a narrow exception for it, or the clock drifts and TLS and Tailscale fail |
| `systemd-resolved` forwards DNS to the home router. Name lookups reach it through `nsswitch.conf` (`resolve`) over a Unix socket open to every account (`0666`) and over D-Bus, which IP firewall rules can't see. **Checked 2026-12-28: the SillyTavern account `st` resolves internet names today** | Every account, the service accounts included, can send data out encoded in DNS lookups, although none can connect out. H1 removes `systemd-resolved` and lets only three programs use DNS |
| sshd: `AllowUsers amdserveradmin`, `UseDNS no`; mDNS and LLMNR off in `resolved.conf.d` | H2's `gsmon` needs adding to `AllowUsers`; with `systemd-resolved` gone, the mDNS and LLMNR settings go with it |
| One global IPv6 address is up | IPv6 neighbour discovery must keep working |
| IP forwarding is off (IPv4 and IPv6) | A `forward` chain that drops everything costs nothing and covers later container mistakes |
| systemd 262 | `NFTSet=` (systemd 255+) can put a unit's cgroup into an nftables set at start and take it out at stop, so firewall rules can name a program reliably across restarts and reboots |
| `tailscaled` (root) needs Tailscale's servers and relays; household tablets on the home wifi may connect to AMDServer directly over the LAN (WireGuard, UDP) | Its exception covers both until the move (9b) |
| Agents use password-free `sudo` over LAN SSH from aiserver (E-D4) | Titan-key `sudo` waits for the rebuild (H3). Monitoring uses its own account without `sudo` (H2) |
| AMDServer can't open connections to aiserver (tailnet policy and P5) | Monitoring is pulled by aiserver over LAN SSH, not pushed (test phase only) |
| No journald size limit; journal 154 MB; SPM logs 244 KB; disk 30 % used of 100 GB | H2 adds caps before logs can fill the disk |
| Kernel 7.3.9 with the patched `amdgpu` module in `updates/`; kernel packages version-locked | The recipe needs a Fedora kernel with the VFCT fix, or builds the module (H4) |

## 3. Increments

### H1. Outbound block for the whole machine (F1)

**DNS without a shared resolver.** `systemd-resolved` is masked. NetworkManager writes
`/etc/resolv.conf` itself, pointing at the home router (`dns=default`, `rc-manager=file`), and ignores
IPv6 DNS servers from router adverts (`ipv6.ignore-auto-dns yes`). `nsswitch.conf` becomes `hosts:
files myhostname dns`, so a lookup is an ordinary packet from the account that makes it, and the rules
below decide. Local names (`localhost`, the machine's own name) still resolve from files.

**Order of rules in `table inet egress`** (first match wins):

1. Replies on connections that came in (`ct state established,related`): SSH from aiserver, the
   tailnet to `stfront`, ICMP errors. As today.
2. 7a P1's per-account rules for `llm`, `spm`, `st`, `stfront`, unchanged, each ending in a drop; and
   the same for `gsmon` (H2), with nothing allowed, loopback included.
3. Host-wide exceptions, each as narrow as the program allows:
   - **Loopback:** open for the accounts not covered by rule 2 (root, the admin account, system
     daemons).
   - **DNS:** UDP and TCP 53 to the home router's address only, and only for `chronyd` (by account),
     `tailscaled` and the update download (by cgroup).
   - **DHCP:** only root (NetworkManager's built-in client): UDP 68 to 67, and, if the router hands
     out IPv6 by DHCPv6 (checked at build), UDP 546 to 547 to `ff02::1:2`. **IPv6:** neighbour
     discovery and MLDv2 reports (router and neighbour solicitation and advertisement), matched by
     destination (`fe80::/10`, `ff02::/16`), any source address, so duplicate-address checks work.
   - **Time:** only `chronyd`'s account, UDP 123, to public addresses (not private, CGNAT, tailnet,
     link-local or ULA ranges).
   - **Tailscale:** `tailscaled`, named by its cgroup through an `NFTSet=` drop-in: UDP to any address
     except through `tailscale0` itself (WireGuard and STUN, including household devices on the home
     LAN until 9b), and TCP 443 and 80 to public addresses (coordination, relays, its captive-portal
     check). Nothing else. The drop-in also sets `After=`, `Wants=` and `PartOf=egress-rules.service`:
     the table exists before `tailscaled` starts, and reloading the rules restarts `tailscaled`, which
     puts its cgroup back into the new, empty set.
   - **Update download:** see below.
4. Everything else, for every account, dropped and counted. Drop logging is rate-limited (`limit
   rate`); the counters stay exact for H2.

Plus a `forward` chain with policy `drop` in the same table.

**The update download** (in place of rev 0.2's "window"). One root command on AMDServer,
`gs-update`, started from aiserver over SSH (by the owner, or by an agent on the owner's go), weekly.
It holds a lock (`flock -n`) for its whole run, so two can't overlap:

1. **Download.** `systemd-run --wait --collect -u gs-update-dl.service` with `RuntimeMaxSec=3600`,
   `TimeoutStopSec=10s`, `KillMode=control-group`, `PartOf=egress-rules.service` and `NFTSet=` putting
   the unit's cgroup into the set `update_cg`, running `dnf upgrade -y --downloadonly` with only
   Fedora's `fedora` and `updates` repositories enabled, signature checks on, and their mirror lists
   asked for HTTPS mirrors only (`&protocol=https` on the `metalink=` lines). Kernel packages stay
   locked.
2. The rules allow `update_cg` TCP 443 to public addresses and DNS to the router, nothing else. When
   the unit ends, by finishing, by the time limit or by a rules reload, systemd kills every process
   in it (10 seconds at most), their connections end with them, and the cgroup leaves the set.
   `--collect` clears a failed run, so the next week's run isn't blocked. A reboot ends it too; the
   time limit runs on the monotonic clock.
3. **Install offline**, only if the download succeeded: `dnf upgrade -y --cacheonly`, outside the
   unit, so no package script ever runs with internet access.
4. Each run logs its start, end, package list and result to the journal. H2 reports the last run and
   whether services or a reboot are waiting (`dnf needs-restarting`, from `dnf5-plugins`). The owner
   reviews the package list; H2's file-hash baseline is then refreshed (H2).

Also in H1: `dnf-makecache.timer` (and any `dnf5` variant), `fwupd-refresh.timer` and `fwupd.service`
masked (firmware updates become a by-hand job through aiserver, like everything else);
`cockpit-packagekit` removed; NetworkManager's connectivity check off.

**Rollout without locking aiserver out.** Before loading the new rules, a dead-man's switch is set:
`systemd-run --on-active=5m` restores the saved `egress.nft` and reloads it. It is cancelled only
after a **new** SSH session from aiserver succeeds with the new rules loaded. If all else fails, the
owner rolls back at the console (break-glass, written in the steps). `gs-update` only starts a unit;
it never edits or reloads `egress.nft`. Masking `systemd-resolved` is part of the same rollout and the
same switch puts it back.

The Gatehouse's `home` account will need TCP 443 to Google (E7b 3.6, owner agreed 2026-12-27). That
exception is added in the Gatehouse deployment step, by account, after H1.

**Check:**
- As `amdserveradmin`, root, `st`, `spm`, `llm`, `stfront` and `gsmon`: `curl` to an internet address,
  to a LAN address, to the router's web page and to a tailnet address fails; name lookups fail both
  through the system (`getent hosts`) and directly (`dig @<router>`); drop counters rise. Local names
  still resolve.
- `chronyc tracking` shows sync after a reboot; DHCP renews; IPv6 neighbours resolve.
- `tailscale status` stays online after `systemctl restart tailscaled`, after `systemctl restart
  egress-rules`, and after a reboot; household devices still reach port 8000 and the chat streams.
- Nothing listens on 5353 or 5355.
- `gs-update` downloads only from HTTPS mirrors and installs offline; a `curl` started inside the unit
  is cut when the unit ends; a second `gs-update` while one runs fails; a run killed at the time limit
  doesn't block the next; a failed download installs nothing; after a reboot nothing is in
  `update_cg`.
- 7a P1's per-account checks all still pass (loopback limits included).
- The dead-man's switch restores the old rules when not cancelled (tested once on purpose).

**Rollback:** load the saved `egress.nft`; unmask `systemd-resolved`, its `nsswitch.conf` line and
`resolv.conf` link, and the timers; reinstall `cockpit-packagekit`.

### H2. Monitoring and alerts, numbers only

Deterministic and LLM-free (runtime survival split, `AGENTS.md`). No chat, card, log line or SPM
content is read or sent; only counts and states (E-D4).

- **Status file.** A root timer every 5 minutes writes one numbers-only file, atomically (write, then
  rename), to `/var/lib/gsmon/status.json` (`root:gsmon 0640`, directory `0750`): each unit active or
  not and its restart count; per GPU: junction, edge and memory temperature, power and clocks; CPU
  temperature; disk and memory use; drop counters per account and host-wide; kernel error counts (MCE
  and AER: CPU and PCIe hardware errors; ring timeouts and GPU resets); time sync offset; Tailscale
  online; last `gs-update` run and its result; services or reboot waiting after an update; heat
  guard state; the boot id, so aiserver can tell a reboot from a counter going backwards.
- **Heat guard** (its own small service, not the 5-minute timer). Reads the cards' sensors every
  5 seconds. If a GPU's junction stays above **100 °C for 60 s** (owner, 2026-12-28), or its memory
  above 100 °C for 60 s (proposed), it first writes a trip file atomically to
  `/var/lib/gsmon/heat-trip` with the reason and peak, then stops `llm-chat@*.service`. The chat unit
  gets `AssertPathExists=!` that file, so it stays stopped across a reboot and any start (including
  `llm-switch.sh`, which checks the file and says why) fails visibly until the owner clears it.
  Sensors are found by their labels (`junction`, `mem`), not by `hwmon` numbers, which can change
  between boots; a missing sensor is an alert. CPU above 90 °C for 60 s is an alert only. H5's two-card load test
  confirms normal use stays well below the limits (the 2026-12-27 test peaked at 72 °C).
- **File hash list**, daily, compared on aiserver with the baseline from the last recorded deployment
  or owner-reviewed update. AMDServer sends one digest per category below (each the hash of its sorted
  per-file list), about 20 fixed keys, so the pull stays small; on a mismatch, aiserver asks for that
  category's per-file list in a separate pull. Categories:
  `/etc/gstories/`, `/etc/nftables/`, `/etc/firewalld/`, `/etc/systemd/` (system units, drop-ins,
  `resolved.conf*`, `journald.conf*`), `/etc/containers/systemd/` and the `spm` account's user units,
  `/etc/ssh/` (`sshd_config*`), every `authorized_keys`, `/etc/sudoers*`, `/etc/pam.d/`,
  `/etc/passwd`, `/etc/group`, `/etc/cron*`, `/etc/dnf/` (repositories and version lock),
  `/etc/sysctl.d/`, `/usr/local/` (`bin`, `sbin`, `lib*`), the patched `amdgpu` module in
  `/lib/modules/*/updates/`, SPM's installed code, SillyTavern's installed code and server
  `config.yaml` (never anything under `data/`, where users' own settings live), and `stfront.py`
  with its allowlist. Plus a hash of the **live** rules (`nft list table inet egress`
  without counters, `firewall-cmd --list-all-zones`), and owner and mode checks on SillyTavern's
  read-only folders and the secret files. Chats, cards and logs are never hashed or read.
- **Pull.** aiserver pulls over LAN SSH as a separate account **`gsmon`** on AMDServer, no `sudo`.
  Its login shell is a root-owned script that ignores its arguments and prints only the status file
  or one category's hash list; `Match User gsmon` adds `ForceCommand` to the same script,
  `DisableForwarding yes`, `PermitTTY no`, `PermitUserRC no` and a root-owned authorized-keys file.
  `AllowUsers` gains `gsmon` from aiserver's LAN address only. It has no outbound access (H1 rule 2).
  On aiserver the key and the pull job belong to a dedicated account, not the dev user, so agents
  working as the dev user can't read the key. Every 15 minutes; aiserver refuses anything over 16 KB
  or not matching a fixed schema (numbers, true/false, fixed words, 64-hex digests) and treats a
  refusal as an alert. A counter that rose, or that went back to a non-zero value after a reboot or
  reload, is an alert. 30 days kept. No pull for an hour is an alert itself. Test phase only: 9a/9b
  replaces the pull (AMDServer loses aiserver's SSH).
- **Alerts** (owner, 2026-12-28): ntfy, self-hosted on aiserver, `auth-default-access: deny-all`,
  one token to publish (aiserver's checker, kept in the same dedicated account) and one to read (the
  phone), kept out of git; listening on
  127.0.0.1 and aiserver's tailnet address only. Its port on aiserver's tailnet zone and a tailnet
  grant from the phone need the owner's OK in this step. The Gatehouse can use the same route.
- **Disk.** journald capped (`SystemMaxUse=2G`, `SystemKeepFree=10G`); SPM's and SillyTavern's logs
  rotated by size and age; drop logging rate-limited (H1).
- **What H2 can't see:** a status file and hash list made by root on AMDServer can be forged by
  someone who has root there. H2 catches faults, overheating and a taken-over service account, not a
  taken-over root (section 1).

**Check:** each threshold fires on a test value and reaches the phone; stopping a unit, raising a drop
counter, changing a hashed file and changing a live rule each raise an alert; a stopped pull raises
one; an oversize or malformed status file is refused with an alert; `gsmon` can't get a shell, a
forward or anything but the two files; the heat guard (with a lowered test limit) stops the chat unit,
which stays stopped after a reboot, and `llm-switch.sh` reports the trip, until cleared; a reboot
with drops right after it raises an alert; the phone can't read ntfy without its token; the dev user
on aiserver can't read `gsmon`'s key; a week of status files stays under a few MB.

### H3. Admin path, written now, applied at 9a

Deferred from the running box because it would end the agents' password-free `sudo` (E-D4) while
services are still being deployed:

- `sudo` needs a password and a Titan key touch (`pam_u2f`, both the main and the backup key, plan D
  step 3); SSH only from the tailnet, from the owner's admin device, key only (plan E step 4): `sshd`
  listens normally and `firewalld` allows `ssh` only in the `tailnet` zone (default zone `drop`), so
  boot order can't break it; no
  Cockpit; `gs-update` started from the admin device over tailnet SSH.
- Written as recipe scripts and tested in H4's VM. The owner's admin device is named here (plan E
  open question).
- Tailscale node keys: `tag:amdserver` has key expiry off (checked in H5); aiserver's and the phone's
  keys expire unless renewed, which would silence alerts; their renewal dates go into the playbook.
- **Now, on the running box:** Cockpit stays (owner, 2026-12-28): LAN only, to aiserver's address
  only (checked), without its package plugin (H1). It is a password login with root power, unlike
  SSH; accepted for the test phase. The recipe leaves it out.

### H4. The recipe

- A Kickstart file and setup scripts in this repo, no secrets, that rebuild AMDServer from the Fedora
  ISO to the state reached by then: host prep (7a P1), keep (P2), H1 and H2, and each later layer as
  it lands. 7a's scripts are the start.
- **Packages not on the DVD** (Tailscale, ROCm parts, `llama-server`, `pam_u2f`, `clevis`, Node.js,
  Python wheels, container images, models) come on the USB stick, staged and checked on aiserver
  (E-D8, 7a P0), with their hashes in the repo.
- **Kernel:** whether a Fedora kernel with the VFCT fix is out is looked up through `goldfish-research
  --profile web`, as a lead only; the kernel itself is checked from Fedora's signed packages. If none
  is out, the recipe builds the module from Fedora's source package with the patch's hash pinned,
  and Secure Boot waits for a stock kernel.
- Disk encryption unlocked by the TPM, bound to the Secure Boot state only (`clevis` `pcr_ids=7`), so
  weekly updates don't stop unattended boot, with an offline recovery passphrase (E-D2); Secure Boot.
  The Kickstart package list leaves out Avahi.
- **Model hash list:** each model's SHA-256 checked against the publisher's, recorded in the repo.
- **VM test on aiserver:** UEFI with Secure Boot (OVMF), an emulated TPM (`swtpm`), no network, the
  USB stick's exact layout; Titan keys passed through for `pam_u2f`. Everything but the GPUs, from the
  ISO to H1's and H2's checks, plus a TPM mismatch that must fall back to the recovery passphrase.
- **On-hardware checklist for 9a** (what a VM can't show): TPM unlock on the real board and the
  recovery passphrase after a firmware change; both GPUs under the chosen kernel with Secure Boot;
  `gpu-tune`'s power caps applied before the chat model starts; the USB wifi adapter.

**Check:** the VM build passes 7a P1's, H1's and H2's checks offline; the hash lists match the
publishers; a second run from scratch gives the same result.

### H5. Smaller items (ops, not increments)

- After the extra PSU cables arrive: `verify-gpus.sh` and a two-card load test long enough to reach
  steady temperatures; optionally both cards at their caps at once (service stopped, owner's OK).
- Tailscale update to the current release: downloaded and checked on aiserver, copied over (S8-R9).
  Check that `tag:amdserver`'s key expiry is off.
- The quarantine reader's one end-to-end run on a harmless file, before its first real use (7a E-D4).

## 4. Order

H1 → H2 → H4, with H3 written alongside H4. H5 items fit in wherever convenient. The Gatehouse
deployment (E7b G1) can start after H1, since its `home` exception goes on top of H1's rules.

## 5. Owner's answers (2026-12-28)

1. **Alerts:** ntfy on aiserver, tailnet only (H2).
2. **Cockpit:** kept for now, LAN to aiserver only; left out of the recipe (H3).
3. **Updates:** weekly, kernel excluded (H1).
4. **Heat limit:** 100 °C GPU junction for 60 s, then the model stops and waits for the owner (H2).

## 6. Open questions

1. **Time source.** Proposed: `chronyd` keeps Fedora's public pool through H1's narrow rule. The
   alternative is aiserver serving time on the LAN, which needs a port on aiserver.
2. **More heat limits.** Proposed: GPU memory 100 °C for 60 s stops the model like the junction
   limit; CPU 90 °C for 60 s is an alert only.
3. The owner's admin device for after the move (H3, plan E open question), named when H3 is written.

## 7. Review (D6)

Round 1, Gemini (`../../audits/plan_E8_review_gemini.md`), on rev 0.2: **not ready**, 6 blocking,
7 should fix, 1 note. The elephant checked its facts on AMDServer (2026-12-28): all hold except that
the timer is named `dnf-makecache.timer` there and Avahi isn't installed. All fourteen are taken:

| # | Finding | Where in rev 0.3 |
|---|---|---|
| 1 | Matching `tailscaled` by cgroup path breaks at boot and restart; LAN and tailnet left open | H1 rule 4: `NFTSet=`; UDP any (LAN peers until 9b), TCP 443/80 public only |
| 2 | The window doesn't cut connections; fragile timer; overlaps | H1 update download: transient unit, time limit, connection mark, no overlap, offline install |
| 3 | Loopback order undoes 7a; DNS as an exit; IPv6 neighbour discovery; time sync | H1 rule order (7a first), DNS stub limited, NDP allowed, `chronyd` rule |
| 4 | TCP 443 for all of root; private ranges; package scripts online; timer name; `forward` | H1: cgroup not uid, public only, download then offline install, timers, `forward` drop |
| 5 | A 5-minute timer can't see 60 s; template unit syntax; memory and CPU | H2 heat guard every 5 s, `llm-chat@*.service`, stays stopped across reboot, section 6 |
| 6 | Locking aiserver out | H1 dead-man's switch, console break-glass, `gs-update` never edits rules |
| 7 | Pull with the `sudo` account; no validation; after 9a | H2 `gsmon` account, size and schema limits, test phase only |
| 8 | Hash list too narrow; live rules | H2 list extended, live rules hashed, mode checks |
| 9 | Forgery boundary; ntfy open | H2 "what H2 can't see", ntfy deny-all with tokens and bind addresses |
| 10 | VM can't show TPM, Secure Boot, GPU caps, wifi; packages not on the DVD | H4 OVMF + `swtpm` offline VM, USB staging, on-hardware checklist |
| 11 | Logs can fill the disk | H2 disk caps, H1 rate-limited logging |
| 12 | Cockpit's surface | H1 removes its package plugin; H3 states the trade-off |
| 13 | Deferred step 8 items unlisted; updates after 9a; reboot flag; key expiry | Section 1 list, H3 (`gs-update` from the admin device, key expiry), H2 flag, H5 |
| 14 | Section 1 overstated; jargon | Section 1 rewritten; terms explained in place |

Round 2, Gemini (`../../audits/plan_E8_review_gemini_r2.md`), on rev 0.3: **not ready**. Round 1:
7 resolved, 7 partly. New: 3 blocking, 5 should fix, 2 notes. The elephant checked on AMDServer
(2026-12-28): `nsswitch.conf` uses `resolve`, the resolver's socket is `0666`, and `st` resolves
internet names today; `AllowUsers amdserveradmin`, `UseDNS no`, mDNS and LLMNR off. All taken in
rev 0.4:

| # | Finding | Where in rev 0.4 |
|---|---|---|
| 1 | DNS through `systemd-resolved`'s socket and D-Bus bypasses the rules | H1: resolver masked, NetworkManager writes `resolv.conf`, `nsswitch` `dns`; DNS for three programs only; check with `getent` and `dig` as every account |
| 2 | `tailscaled`'s set empties on boot races and rule reloads; UDP through `tailscale0` | H1 drop-in `After=`/`Wants=`/`PartOf=`; `oifname != tailscale0`; reload check |
| 3 | `gsmon` with no shell can't run `ForceCommand`; `AllowUsers`; its loopback | H2: script as login shell, `Match` block, `AllowUsers` from aiserver only; H1 rule 2 |
| 4 | `gs-update` details; rule 1 redundant | H1: `flock`, `--wait --collect`, `TimeoutStopSec`, `KillMode`, HTTPS metalinks, `-y`, abort before install, `dnf5-plugins`; old rule 1 dropped |
| 5 | Hash list too big for the pull; users' `settings.json` | H2: category digests, per-file list on demand, `config.yaml` only, baseline refresh |
| 6 | `ConditionPathExists=!` hides the trip; write order; sensor numbering | H2: trip file first, `AssertPathExists=!`, `llm-switch.sh` reports it, sensors by label |
| 7 | DHCPv6, IPv6 DNS, TCP 53, NDP source, `fwupd.service` | H1 DHCP/IPv6 lines, `ignore-auto-dns`, TCP 53, NDP by destination; `fwupd.service` masked |
| 8 | Counter resets; `gsmon` key on aiserver | H2: boot id, reset rule; dedicated aiserver account for key and token |
| 9 | mDNS and Avahi | H1 check (5353/5355); H4 Kickstart leaves out Avahi |
| 10 | `clevis` PCRs; `ListenAddress` race | H4 `pcr_ids=7` and mismatch test; H3 firewall-zone SSH |

**Running box, now:** finding 1 is live today, not only in the plan: AMDServer's service accounts
can't connect out, but can look up names, which can carry data out. H1 closes it; until then it is
known and accepted as a test-phase gap (owner to confirm, or close it first as H1's opening piece).
