<!-- Plan E step 8, refined for the owner's working model of 2026-12-28. Draft. -->
# Plan E, step 8: controls on AMDServer (outbound block, monitoring, admin path, recipe)

DRAFT rev 0.16, 2027-01-01 (0.16: folds in Plan E revision 0.5, `11_plan_E_rev_admin_seat.md` — `aiserver` stays the admin seat through `osmonadmin`, both `gs-watch` and `gs-steward` get their own accounts even with one castle, no `gs-noble`, the `gsmon` pull continues over the tailnet after 9b, and H3 names `osmonadmin` + `gsstew` + `gs-run` — retiring the top override notice; 0.15: after the whole-geneline review, text only: the plan E rev 0.5 notice, the status file's 15-minute interval as built in W1, and `gsstew` in the `AllowUsers` note. 0.14: update drift also covers the `installing` mark, so package changes during an install aren't triggers (steward chat; royal sign-off). 0.13: two narrow edits proposed by the steward chat, Claude-reviewed in its spec rounds, signed off by the royal chat: `gs-update` detects a dropped SSH session by polling its output instead of `--pipe`, download limit 3000 s; the cells' sshd drop-ins in bucket P. 0.12: Gemini's round 4, then round 5 LGTM with one note applied (loopback counter class, a duplicate removed): the partition made exhaustive, the patched module in P, counting-chain details; 0.11: Gemini's round 3 on seed 0.6: drop counters reached by every drop, hash categories partitioned exactly; 0.10: seed 0.6's answers to Gemini's round 2: update drift by category, hash categories split by owner, drop counters split two ways, the port-8000 check only after aiserver's firewall, H4 checks against the owner's manifest; 0.9: seed 0.5's answers to Gemini's seed review: the weekly update pauses after one unreviewed run, update drift vs triggers in H2, named LAN/tailnet drop counters, more hash categories, heartbeat, outside check after closing the front door, H2 accounts split, all proposed; 0.8: standing approval for the weekly update, owner; 0.7: ROCm packages locked, owner; 0.6: round 4 on H1, "ready with changes", folded in; 0.5: Gemini's round 3
and the owner's time-source answer; 0.4: round 2;
0.3: round 1, all in section 7; 0.2: the owner's answers, section 5). H1's DNS part is already live
as H1a (section 3). H1 built 2026-12-28 (owner's go; files `amdserver/e8/h1/`, record in
`amdserver/AGENT.md`); H2 to H5 not built in full as written here, but B1a (Titan admin keys, 2026-12-29),
the steward's S1 (2026-12-31), and the watcher's W1 and W2 (2027-01-01) are live; see
`royalty/STATE_OF_THE_REALM.md`. Full admin-seat specification: `11_plan_E_rev_admin_seat.md`.

Refines plan E step 8 (`../06_plan_E_amdserver.md`) for the owner's working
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
step 8, deferred to the 9a/9b plan: the firewall for the wifi interface after the move, adding step
2's daily isolation probes (with their own drop-counter allowance so a probe does not misfire a
`drop_other` trigger) and wired-interface check into H2's `status.json` (carried by the watcher's
tailnet pull and daily heartbeat, replacing Plan E's earlier "alive push"), the tunnel and Cloudflare
preparation (9c), and disk encryption and Secure Boot on the live box (recipe settings only here,
applied at 9a).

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
| Agents use password-free `sudo` over LAN SSH from aiserver (E-D4; since B1a, 2026-12-29, each **new** admin SSH connection requires the owner's Titan touch, though an open window's reused `~/.ssh/cm/` socket stays usable by `osmon` until closed, and `amdserveradmin` still has password-free `sudo` during the LAN phase) | Titan-key `sudo` (`pam_u2f`) waits for the rebuild (H3). Monitoring (`gsmon`) and routine steward jobs (`gsstew`, exact `NOPASSWD` wrappers only) use their own narrow accounts (H2, H3) |
| AMDServer can't open connections to aiserver (tailnet policy and P5) | Monitoring is pulled by aiserver (`gs-watch` → `gsmon`): over LAN SSH before 9b (live since W2, 2027-01-01), then over tailnet SSH (`from=` aiserver's tailnet address) from 9b onward (`11_plan_E_rev_admin_seat.md`) |
| No journald size limit; journal 154 MB; SPM logs 244 KB; disk 30 % used of 100 GB | H2 adds caps before logs can fill the disk |
| Kernel 7.3.9 with the patched `amdgpu` module in `updates/`; kernel packages version-locked | The recipe needs a Fedora kernel with the VFCT fix, or builds the module (H4) |

## 3. Increments

### H1. Outbound block for the whole machine (F1)

**Built 2026-12-28 (owner's go).** Prep and apply via `amdserver/e8/h1/h1_build.sh` with the 5-minute
dead-man's switch; checks passed from a new SSH session and the switch was cancelled. Found while
building: Fedora's own `updates` repo now carries `tailscale` (1.102.5), so tailscale is
version-locked with the kernel and ROCm; on Fedora 45 the repo files live in
`/usr/share/dnf5/repos.d/` and `/etc/yum.repos.d/` is empty, so the HTTPS metalinks are set as
`dnf config-manager setopt` overrides (`/etc/dnf/repos.override.d/`). Left over: the kernel's IPv6
router solicitations on `tailscale0` hit the logged drop after each restart (harmless; silence
later if the log gets noisy); not yet seen across a reboot; the 102 downloaded updates are not
installed.

**DNS without a shared resolver (done as H1a, 2026-12-28, owner's go).** `systemd-resolved` and its
two sockets are masked. The `/etc/resolv.conf` link into `/run` was deleted first, so NetworkManager
writes a regular file that survives a reboot (`dns=default`, `rc-manager=file`, in
`/etc/NetworkManager/conf.d/90-gs-dns.conf`), pointing at the home router. `nsswitch.conf` is owned by
`authselect` and is **not** edited: its `resolve [!UNAVAIL=return] dns` falls through to plain DNS
when the resolver is gone. A lookup is then an ordinary packet from the account that makes it, and
the rules below decide. Local names (`localhost`, the machine's own name) still resolve from files.
Still to add in H1: `nmcli connection modify <LAN profile> ipv6.ignore-auto-dns yes` (and
`ipv4.ignore-auto-ntp yes` if the router hands out NTP servers), then reapply the connection; the
same settings go into the wifi profile when it is made at 9b. (A `[connection]` entry in
`NetworkManager.conf` doesn't support this setting.) Checked 2026-12-28: `resolv.conf` holds one
IPv4 nameserver. Script and rollback: `amdserver/e8/h1a_close_dns.sh`.

**How the rules are loaded.** `egress-rules.service` is `Type=oneshot`, `RemainAfterExit=yes`,
`Before=` and `Wants=network-pre.target`, with **no `ExecReload=`** (it has one today, which H1 removes): every
change is a `systemctl restart egress-rules`, never a reload or a bare `nft -f`, because a reload would
empty the sets that systemd fills (below) without anything filling them again. Before loading, its
`ExecStartPre=-/usr/bin/systemctl kill -s SIGKILL gs-update-dl.service` ends any running update
download, and a second `ExecStartPre=` checks the file (`nft -c -f`) so a typo fails before anything
is replaced. **A restart of `egress-rules` restarts the whole stack** (7a P1 put `Requires=` on every
service), dropping chats in progress and reloading the model: rule changes are made at quiet times
and the household is told.

**Address ranges.** "Public" below means not in these sets: IPv4 `0.0.0.0/8`, `10.0.0.0/8`,
`100.64.0.0/10`, `127.0.0.0/8`, `169.254.0.0/16`, `172.16.0.0/12`, `192.168.0.0/16`, `224.0.0.0/4`,
`240.0.0.0/4`; IPv6 `::/128`, `::1/128`, `::ffff:0:0/96`, `fc00::/7`, `fe80::/10`, `ff00::/8`. And
never through `tailscale0` (`oifname != "tailscale0"`).

**Order of rules in `table inet egress`** (first match wins):

1. Replies on connections that came in (`ct state established,related`): SSH from aiserver, the
   tailnet to `stfront`, ICMP errors. As today.
2. 7a P1's per-account rules for `llm`, `spm`, `st`, `stfront`, unchanged, each ending in a drop; and
   the same for `gsmon` (created in H1 with no login yet; H2/W1–W2 gave it its key) and `gsstew`
   (added in Steward S2, not yet built; `11_plan_E_rev_admin_seat.md` 5.8, `nobility/steward/SPEC.md`
   ST-R8), with nothing allowed, loopback included.
3. Host-wide exceptions, each as narrow as the program allows:
   - **Loopback:** open for the accounts not covered by rule 2 (root, the admin account, system
     daemons).
   - **DNS:** UDP and TCP 53 to the home router's address only, and only for `chrony` (by account),
     `tailscaled` and the update download (by cgroup).
   - **DHCP:** only root (NetworkManager's built-in client): UDP 68 to 67, to the router or
     `255.255.255.255`, not through `tailscale0`; and, if the router hands
     out IPv6 by DHCPv6 (checked at build), UDP 546 to 547 to `ff02::1:2` and `fe80::/10`. **IPv6:**
     ICMPv6 `nd-router-solicit` and `mld2-listener-report` to `fe80::/10` and `ff02::/16`; and
     `nd-neighbor-solicit` and `nd-neighbor-advert` to any address with hop limit 255 (so only on the
     local link, which neighbour replies to a global address need), not through `tailscale0`. Any source
     address, so duplicate-address checks work. No other ICMP leaves the machine except as replies.
   - **Time (owner, 2026-12-28):** only the `chrony` account, UDP 123, to public addresses; it keeps
     Fedora's public pool, resolved by name through the DNS rule above (all 4 current sources are
     public, checked 2026-12-28).
   - **Tailscale:** `tailscaled`, named by its cgroup through an `NFTSet=` drop-in: UDP to any address
     except through `tailscale0` itself (WireGuard and STUN, including household devices on the home
     LAN until 9b), and TCP 443 and 80 to public addresses (coordination, relays, its captive-portal
     check). Nothing else. The drop-in (its own file, e.g. `20-egress.conf`, beside 7a P5's zone
     drop-in, not replacing it) also sets `After=`, `Wants=` and `PartOf=egress-rules.service`:
     the table exists before `tailscaled` starts, and restarting the rules restarts `tailscaled`, which
     puts its cgroup back into the new, empty set (there is no reload; see above).
   - **Update download:** see below.
4. Everything else, for every account, dropped and counted. Drop logging is rate-limited (`limit
   rate`); the counters stay exact for H2.

Plus a `forward` chain with policy `drop` in the same table.

**The update download** (in place of rev 0.2's "window"). One root command on AMDServer,
`gs-update`, started from aiserver over SSH, weekly. **Standing approval (owner, 2026-12-28):** the
steward (the noble's scheduled job, `nobility_seed.md` section 4) runs it on its schedule without
asking, within exactly what this section allows. It doesn't run while any alert or cell-death trigger
is open (H2; seed section 2d) **or an earlier run is still unreviewed** (owner, 2026-12-29; seed
section 4), and each run's package list and result go to the owner afterwards (ntfy). The owner can also start it by hand. Anything outside this section (kernel, ROCm, Tailscale,
the engine, another repository) still needs the owner's go.
It holds a lock (`flock -n`) for its whole run, so two can't overlap, refuses to start unless
`egress-rules` is active, and traps `INT`, `TERM` and `HUP` to stop the download unit, so a dropped
SSH session doesn't leave it running. The download runs in the background of the script
(`systemd-run ... & wait`) so the traps fire at once. While it runs, the script checks its own
output channel every 5 seconds for a hang-up or error (`POLLHUP`/`POLLERR`, rev 0.13, replacing
`--pipe`: OpenSSH without a terminal sends no `SIGHUP`, and `--pipe` only noticed a closed session
when output was written), and once more just before the offline install; on a hang-up it kills the
unit and exits without installing. Both cases, with and without a terminal, are tested, and an `EXIT` trap kills the unit (`systemctl kill -s SIGKILL`):

1. **Download.** `systemd-run --wait --collect -u gs-update-dl.service` with `RuntimeMaxSec=3000` (rev 0.13: inside the steward's job time limit),
   `TimeoutStopSec=10s`, `KillMode=control-group` and `NFTSet=` putting the unit's cgroup into the set
   `update_cg` (**no** `PartOf=`: tied to the rules, a rules restart would restart the download; the
   rules service kills it instead), running `dnf upgrade -y --downloadonly` with the same repository
   flags as step 3: `--disablerepo='*' --enablerepo=fedora,updates --setopt=pkg_gpgcheck=1`. Their mirror lists ask for HTTPS mirrors only (`&protocol=https` on
   the `metalink=` lines in `/etc/yum.repos.d/`). Kernel packages stay locked, and so do the ROCm
   packages the model engine was built against (`rocblas`, `hipblas`, `rocm-hip`, `rocm-runtime`,
   `rocsolver` and what they pull in; owner, 2026-12-28): they change only with an engine update,
   built and tested on aiserver as its own step.
2. The rules allow `update_cg` TCP 443 to public addresses and DNS to the router, nothing else. When
   the unit ends, by finishing, by the time limit, by a rules restart or by the trap, systemd kills every process
   in it (10 seconds at most), their connections end with them, and the cgroup leaves the set.
   `--collect` clears a failed run, so the next week's run isn't blocked. A reboot ends it too; the
   time limit runs on the monotonic clock.
3. **Install offline**, only if the download exited cleanly: `dnf upgrade -y --cacheonly` with the
   same repository flags, outside the unit and only once `update_cg` is empty, so no package script
   ever runs with internet access.
4. Each run logs its start, end, package list and result to the journal. H2 reports the last run and
   whether services or a reboot are waiting (`dnf needs-restarting`, from `dnf5-plugins`). The owner
   reviews the package list; H2's file-hash baseline is then refreshed (H2).
5. **Pause until reviewed** (owner, 2026-12-29; added to `gs-update` when H2 is built). After an
   install, `gs-update` writes `/var/lib/gs-update/unreviewed` (root, `0644`) with the run's time and
   package list, and refuses to start while that file exists; the steward keeps the same mark on
   aiserver. Only the owner's baseline refresh (H2) removes both. With the owner away the castle
   takes one week's updates, then waits.

Also in H1: `dnf-makecache.timer` (and any `dnf5` variant), `fwupd-refresh.timer` and `fwupd.service`
masked (firmware updates become a by-hand job through aiserver, like everything else);
`cockpit-packagekit` removed and `packagekit.service` masked; NetworkManager's connectivity check off.

**Rollout without locking aiserver out.** Before loading the new rules, the new file is checked
(`nft -c -f`) and a dead-man's switch is set: `systemd-run --on-active=5m --unit=h1-deadman` runs the
rollback below in full (old `egress.nft` and `egress-rules.service`, the `tailscaled` drop-in removed,
`daemon-reload`, restart `egress-rules`, then start `tailscaled` and the 7a stack if any is down). It is cancelled only
after a **new** SSH session from aiserver succeeds with the new rules loaded. If all else fails, the
owner rolls back at the console (break-glass, written in the steps). `gs-update` only starts a unit;
it never edits or reloads `egress.nft`. (H1a used the same pattern for the DNS change.)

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
- After a reboot: `/etc/resolv.conf` is a regular file with the router in it; `authselect check`
  passes; `spm-postgres` (rootless, `pasta`) starts cleanly.
- `systemctl reload egress-rules` is refused (no reload action).
- `dnf versionlock list` shows the kernel and ROCm packages; a `gs-update` run leaves their versions
  unchanged and the model still loads.
- `/etc/resolv.conf` holds only the router's IPv4 nameserver; `chronyc sources` lists public addresses
  only.
- IPv6: `curl -6` to a public address fails for every account; the `forward` chain is there with
  policy `drop`; `gsmon` can't reach anything on loopback (`curl http://127.0.0.1:8000`).
- The masked timers and services are masked, `cockpit-packagekit` is gone, the connectivity check is
  off, and drop counters stay at zero over 10 idle minutes (nothing on the box keeps trying).
- After `systemctl restart egress-rules`: `tailscaled_cg` is not empty, `tailscale0` is in the
  `tailnet` zone, every 7a stack unit is active again, and `ausearch -m avc -ts recent` shows no
  SELinux denials for `NFTSet=`, the `ExecStartPre=` kill or the download unit.
- Nothing listens on 5353 or 5355.
- `gs-update` downloads only from HTTPS mirrors and installs offline; a `curl` started inside the unit
  is cut when the unit ends; a second `gs-update` while one runs fails; a run killed at the time limit
  doesn't block the next; a failed download installs nothing; restarting `egress-rules` during a
  download ends it without restarting it and leaves `update_cg` empty; closing the SSH session during a
  download ends it, with and without a terminal (`ssh -t` and plain `ssh`); after a reboot nothing is
  in `update_cg`.
- 7a P1's per-account checks all still pass (loopback limits included).
- The dead-man's switch restores the old rules when not cancelled (tested once on purpose).

**Rollback:** restore the saved `egress.nft` and `egress-rules.service`, remove H1's `tailscaled`
drop-in, `systemctl daemon-reload`, restart `egress-rules`, start `tailscaled` and the 7a stack if
any is down; unmask the timers and `packagekit.service`; reinstall `cockpit-packagekit`. The DNS change rolls back separately
(`h1a_close_dns.sh rollback`).

### H2. Monitoring and alerts, numbers only

Deterministic and LLM-free (runtime survival split, `AGENTS.md`). No chat, card, log line or SPM
content is read or sent; only counts and states (E-D4).

- **Status file.** A root timer every 15 minutes (as built in W1) writes one numbers-only file, atomically (write, then
  rename), to `/var/lib/gsmon/status.json` (`root:gsmon 0640`, directory `0750`): each unit active or
  not and its restart count; per GPU: junction, edge and memory temperature, power and clocks; CPU
  temperature; disk and memory use; drop counters per account and host-wide; kernel error counts (MCE
  and AER: CPU and PCIe hardware errors; ring timeouts and GPU resets); time sync offset; Tailscale
  online; last `gs-update` run and its result; services or reboot waiting after an update; heat
  guard state; the boot id, so aiserver can tell a reboot from a counter going backwards.
- **Heat guard** (its own small service, not the 15-minute status timer). Reads the cards' sensors every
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
  category's per-file list in a separate, owner-facing pull (below). Categories:
  `/etc/gstories/`, `/etc/nftables/`, `/etc/firewalld/`, `/etc/systemd/` (system units, drop-ins,
  `journald.conf*`), `/etc/NetworkManager/conf.d/`, `/etc/authselect/` and `/etc/nsswitch.conf`,
  `/etc/yum.repos.d/` (and the dnf5 overrides), `/etc/containers/systemd/`,
  `/etc/ssh/` (`sshd_config*`), every account's `authorized_keys`, `/etc/sudoers*`, `/etc/pam.d/`,
  `/etc/passwd`, `/etc/group`, `/etc/cron*`, `/var/spool/cron/`, `/etc/dnf/` (repositories and version lock),
  `/etc/sysctl.d/`, `/usr/local/` (`bin`, `sbin`, `lib*`), the patched `amdgpu` module in
  `/lib/modules/*/updates/`, SPM's installed code, SillyTavern's installed code and server
  `config.yaml` (never anything under `data/`, where users' own settings live), and `stfront.py`
  with its allowlist. Plus a hash of the **live** rules (`nft list table inet egress`
  without counters, `firewall-cmd --list-all-zones`), and owner and mode checks on SillyTavern's
  read-only folders and the secret files. Chats, cards and logs are never hashed or read.
- **Pull.** aiserver pulls over LAN SSH as the account **`gsmon`** on AMDServer (created in H1), no
  `sudo`. Its login shell and its `ForceCommand` are the same script, `/usr/local/bin/gsmon-dump`
  (`root:root 0755`, SELinux type `bin_t`). The script ignores its own arguments and reads only
  `SSH_ORIGINAL_COMMAND`, matched against a fixed list: `status` (the status file with the ~20 category
  digests) or `detail <category>` (one of the fixed category names). Anything else gets nothing.
  `Match User gsmon` sets `DisableForwarding yes`, `PermitTTY no`, `PermitUserRC no` and
  `AuthorizedKeysFile /etc/ssh/authorized_keys/%u` (`root:gsmon 0640`, directory `0755`). `AllowUsers`
  (global, above the `Match` block) gains `gsmon` from aiserver's LAN address only. The account's
  password field is set to `*` (Fedora locks new system accounts with `!!`, which refuses key logins). It has no outbound access (H1 rule 2).
  On aiserver the key and the pull job belong to a dedicated account, not the dev user, so agents
  working as the dev user can't read the key. The automatic pull, every 15 minutes, asks for `status`
  only; aiserver refuses anything over 16 KB or not matching a fixed schema (numbers, true/false,
  fixed words, 64-hex digests) and treats a refusal as an alert. A digest mismatch is an alert naming
  the category. `detail <category>` is pulled only when the owner asks, capped at 2 MB, each line
  checked as `<64 hex>  <path>` with a safe path, and never handed to an agent. A counter that rose, or that went back to a non-zero value after a reboot or
  reload, is an alert. 30 days kept. No pull for an hour is an alert itself. Before 9b the pull runs
  over LAN SSH (`AllowUsers` and key `from=` aiserver's LAN address, live in W1/W2); at 9a/9b it
  moves to tailnet SSH (`from=` aiserver's tailnet address, `11_plan_E_rev_admin_seat.md` 5.7–5.8) and
  continues after go-live.
- **Alerts** (owner, 2026-12-28): ntfy, self-hosted on aiserver, `auth-default-access: deny-all`,
  one token to publish (aiserver's checker, kept in the same dedicated account) and one to read (the
  phone), kept out of git; listening on
  127.0.0.1 and aiserver's tailnet address only. Its port on aiserver's tailnet zone and a tailnet
  grant from the phone need the owner's OK in this step. The Gatehouse can use the same route.
- **Disk.** journald capped (`SystemMaxUse=2G`, `SystemKeepFree=10G`); SPM's and SillyTavern's logs
  rotated by size and age; drop logging rate-limited (H1).
- **Update drift vs a trigger** (owner, 2026-12-29; seed section 4). Every path H2 hashes falls in
  exactly one of three buckets, and each bucket's digest is computed without the paths of the
  others, so they never overlap:
  - **P, project-only** (only this project or root by hand writes them; no Fedora package does):
    `/etc/nftables/egress.nft`, `egress.local.nft` and the live `table inet egress`;
    `/etc/gstories/`; `/usr/local/` (`bin`, `sbin`, `lib*`); SPM's and SillyTavern's installed code
    and `config.yaml`; `stfront.py` and its allowlist; this project's units **and their drop-in
    folders** by name (`egress-rules`, `gpu-tune`, `llm-*`, `spm-*`, `sillytavern`, `stfront`, H2's
    own status timer and service, the heat guard, `h1-deadman`, and `tailscaled.service.d/`,
    `user@986.service.d/`, plus any `<unit>.d/` for these); the mask links H1a and H1 made;
    `/etc/NetworkManager/conf.d/9?-gs-*.conf`; the cells' sshd drop-ins `/etc/ssh/sshd_config.d/20-gsmon.conf`
    and `25-gsstew.conf` (rev 0.13; the rest of `/etc/ssh/` stays in U); `/etc/dnf/repos.override.d/` and the version lock
    file; `/etc/containers/systemd/` (root Quadlets; none today); `/var/spool/cron/`;
    `/etc/sudoers.d/`; root's and
    `amdserveradmin`'s user units; the `authorized_keys` of every account that is not a service
    account; the patched `amdgpu` module in `/lib/modules/*/updates/` (the kernel is locked and no
    package writes there); the enablement links of this project's units
    (`/etc/systemd/system/*.wants/<project unit>`); H2's `journald.conf.d/` drop-in; and the owner
    and mode checks on SillyTavern's read-only folders and the secret files. A mismatch here is a
    host-level trigger at any time, update week or not.
  - **U, package-written:** the rest of `/etc/systemd/`, `/etc/NetworkManager/conf.d/`,
    `/etc/authselect/` and `nsswitch.conf`, `/etc/ssh/`, `/etc/pam.d/`, `/etc/passwd`,
    `/etc/group`, `/etc/sudoers`, `/etc/cron*` (not `/var/spool/cron/`), the rest of `/etc/dnf/`,
    `/etc/yum.repos.d/`, `/etc/sysctl.d/`, `/etc/firewalld/` and the live firewalld zones, the rest
    of `/etc/nftables/` (Fedora's stock files). From the start of a `gs-update` install (its `installing` mark, then its `unreviewed` mark; rev 0.14) until the owner's
    next baseline refresh, a mismatch here is reported as `update_drift` (an alert; the update stays
    paused), not a trigger: package scripts legitimately add accounts, edit `/etc`, enable units and
    remove files, so no attempt is made to prove each change came from a package. Outside an update
    week, a mismatch here is a host-level trigger.
  - **S, service-writable** (next item), including the service accounts' own `authorized_keys`
    (they grant nothing: `AllowUsers` admits only `amdserveradmin` and `gsmon`, plus `gsstew` once the
    steward's `25-gsstew.conf` (rev 0.13) is installed in S2; H1 rule 2 blocks `gsstew` from all
    outbound and loopback traffic, `11_plan_E_rev_admin_seat.md` 5.8 and `nobility/steward/SPEC.md`
    ST-R8).

  Any path H2 hashes that is not named in P, U or S is treated as P until it is sorted, so a
  forgotten path can only make H2 stricter.
- **S, service-writable places** (rev 0.10; seed section 2d): buckets P and U above are root-owned.
  **Service-writable places** (`st`, `spm`, `llm`, `stfront`, later each
  Bailey user: their `~/.config/systemd/user/`, `~/.config/containers/systemd/` (`spm`'s Quadlet
  moves here from the main list) and their home folders' start files) are a separate, per-service
  category: a mismatch is an alert and stops that service (contained in place), never the castle.
  Root's and `amdserveradmin`'s user units are in bucket P.
- **Named drop counters** (rev 0.11, a small `egress.nft` change built with H2). Every dropped
  packet passes through one of two counting chains before it is dropped, so no drop escapes the
  split:
  - rule 2's per-account drops keep their per-account counters, then jump (`goto`) to a counting
    chain instead of dropping in place: `st`, `spm`, `llm` and `stfront` (later the Bailey users) to
    **`drop_service`**; `gsmon` (and `gsstew`, once Steward S2 lands) to **`drop_other`**;
  - just before the final drop, the kernel's own IPv6 router solicitations on `tailscale0` (seen
    after each restart in H1's build; harmless) are dropped under their own counter, which never
    alerts;
  - everything else falls through unconditionally to **`drop_other`**, so packets without an owning
    socket and every system account (root, admin, `chrony`, `tailscaled`'s and the update unit's
    drops beyond their allowance, later the Gatehouse's `home`) land there; no `skuid != {...}`
    match is used.

  Each chain counts by destination class, matching loopback (`oifname "lo"`, its own class, since
  the private sets include `127.0.0.0/8` and `::1`) and the tailnet (`100.64.0.0/10`,
  `fd7a:115c:a1e0::/48`) **first**, since those ranges sit inside the private sets, then LAN and
  other private ranges, then the rest; each class has its own counter, then logs (rate-limited) and
  drops. Any `drop_other` count (LAN, tailnet or the internet) beyond what a running job explains is
  a host-level trigger; `drop_service` is contained (seed section 2d). The `forward` chain's counter
  (policy drop; forwarding is off) is reported in the status too, and any count there is an alert. Before arming, H2 records a week of idle counters; any job account seen trying a LAN address
  on its own (for example `chrony` given a LAN time server by DHCP) is fixed or written into its
  allowance first.
- **Accounts on aiserver** (rev 0.10, updated in rev 0.16 for `11_plan_E_rev_admin_seat.md` 3 & 5.3):
  both deterministic cells get their own dedicated accounts and keys on aiserver even with one castle
  (and there is no `gs-noble`): the pull, the checks and ntfy publishing run as **`gs-watch`** (live
  since W2, 2027-01-01); the steward's actions (`gs-update` on its own timer; closing the front door,
  one restart, stopping a listed service, on the watcher's fixed-word state) run as **`gs-steward`**
  using one `restrict` + forced-command key per job into `gsstew` on AMDServer (Steward S2–S4). Each
  cell runs root-owned code and generates its keys inside its own account so `osmon` can never read
  them.
- **Heartbeat** (rev 0.9): once a day at a fixed time the watcher sends one ntfy summary, "all
  green" or the open alerts. The owner treats a missing heartbeat as an alert.
- **After closing the front door** (rev 0.10): the watcher checks from outside that `stfront` no
  longer accepts connections on port 8000 (connect only; it never reads what is served). That needs a
  tailnet grant from aiserver to AMDServer:8000, which would let every agent on aiserver reach the
  household's chats (E-D4). So the check is **not** in H2: it comes **only after `osmon`'s outbound
  deny to AMDServer:8000 is live and verified as `osmon`** (B1 step 2, letting only `gs-watch` reach
  AMDServer:8000), and then needs the owner's OK for the grant. Until then the steward confirms the
  stop over SSH only (best effort, seed 2d). If the port still answers, a "containment failed" alert.
  The owner's off-host cutoff is removing the castle's grants or node in the Tailscale admin console.
- **What H2 can't see:** a status file and hash list made by root on AMDServer can be forged by
  someone who has root there. H2 catches faults, overheating and a taken-over service account, not a
  taken-over root (section 1).

**Check:** each threshold fires on a test value and reaches the phone; stopping a unit, raising a drop
counter, changing a hashed file and changing a live rule each raise an alert; a stopped pull raises
one; an oversize or malformed status file is refused with an alert; `gsmon` can't get a shell, a
forward or anything but the two files; the heat guard (with a lowered test limit) stops the chat unit,
which stays stopped after a reboot, and `llm-switch.sh` reports the trip, until cleared; a reboot
with drops right after it raises an alert; the phone can't read ntfy without its token; the dev user
on aiserver can't read `gsmon`'s key; `sshd -T -C user=gsmon,addr=<aiserver>` shows the `Match`
settings, and `gsmon` from any other address is refused; `ssh gsmon@ 'id'` gets nothing; a week of
status files stays under a few MB.

### H3. Admin path, written now, applied at 9a

Deferred in full from the running box because `pam_u2f` on `sudo` and closing LAN SSH wait for the
rebuild and move (meanwhile B1a, live 2026-12-29, already moved admin SSH onto the owner's two Titan
`ecdsa-sk` keys, while `amdserveradmin` keeps password-free `sudo` during the LAN build phase).
Aligned with Plan E revision 0.5 (`11_plan_E_rev_admin_seat.md`, owner decision 2026-12-29: `aiserver`
stays the admin seat through `osmonadmin`):

- **Admin seat and entry (`11_plan_E_rev_admin_seat.md` sections 3–5):** `aiserver`'s separate,
  console-only admin account **`osmonadmin`** (never `osmon`, which is blocked from non-SSH AMDServer
  ports in B1 step 2 and from AMDServer's SSH port at the B1 steps 4–5 switch, when B1a's `osmon` key
  handles are deleted and replaced by fresh `ecdsa-sk` keys in `osmonadmin`). Changes run at
  `aiserver`'s text console via `gs-run <name>` from the root-owned export checked against the owner's
  manifest.
- **AMDServer SSH and `sudo` (`11_plan_E_rev_admin_seat.md` 5.7–5.8):** `sudo` for `amdserveradmin`
  requires a password and a Titan key touch (`pam_u2f`, both main and backup Titans, plan D step 3);
  `sshd` listens normally and `firewalld` allows `ssh` only in the `tailnet` zone (default zone
  `drop`, plain `sshd` on `tailscale0`, never Tailscale SSH), reachable under the tailnet policy from
  `aiserver`'s tailnet address only (Tailscale admin console changes are made on the owner's phone,
  never in a browser on `aiserver`); no Cockpit.
- **`AllowUsers` and `gsstew`:** `AllowUsers` admits only `amdserveradmin`, `gsmon`, and the steward's
  account **`gsstew`**, with every key carrying `from=` `aiserver`'s tailnet address (IPv4/IPv6 or
  pinned family; pre-9b on the LAN, `20-gsmon.conf` and `25-gsstew.conf` use `aiserver`'s LAN
  address). `gsstew` has a root-owned `/etc/ssh/authorized_keys/gsstew` (`0640`, bucket P), one
  `restrict` + forced-command key per job calling `sudo -n` on one exact root-owned wrapper with
  fixed arguments matched by `/etc/sudoers.d/gsstew` (bucket P, nothing wider; wrappers can never
  clear `/var/lib/gs-update/unreviewed` or refresh H2's baselines), and no outbound or loopback
  access in H1 rule 2 (`11_plan_E_rev_admin_seat.md` 5.8; `nobility/steward/SPEC.md` ST-R8, built in
  Steward S2 and jumping to `drop_other` once W6 lands). `gs-update` is started over tailnet SSH
  either by `gs-steward`'s update key or by the owner via `gs-run`.
- Written as recipe scripts and tested in the Proving Ground / H4's VM.
- Tailscale node keys: `tag:amdserver` has key expiry off (checked 2026-12-29); `aiserver`'s and the
  phone's keys expire unless renewed, which would silence alerts; their renewal dates go into the
  owner's calendar and playbook.
- **Now, on the running box:** Cockpit stays (owner, 2026-12-28): LAN only, to `aiserver`'s address
  only (checked), without its package plugin (H1, plus dnf-wide exclude 2026-12-29). It is a password
  login with root power, unlike SSH; accepted for the LAN phase until B1 step 2 blocks `osmon` from
  non-SSH AMDServer ports (`9090` included) and 9a leaves Cockpit out of the recipe.

### H4. The recipe

- A Kickstart file and setup scripts in this repo, no secrets, that rebuild AMDServer from the Fedora
  ISO to the state reached by then: host prep (7a P1), keep (P2), H1 and H2, and each later layer as
  it lands. 7a's scripts are the start.
- **Packages not on the DVD** (Tailscale, ROCm parts, `llama-server`, `pam_u2f`, `clevis`, Node.js,
  Python wheels, container images, models) come on the USB stick, staged and checked on aiserver
  (E-D8, 7a P0), checked at copy time against publishers' signatures (GPG) where they exist and
  otherwise against the owner's manifest (seed 2f step 4), not against hashes in the repo, which the
  dev user can edit (rev 0.10).
- **Kernel:** whether a Fedora kernel with the VFCT fix is out is looked up through `goldfish-research
  --profile web`, as a lead only; the kernel itself is checked from Fedora's signed packages. If none
  is out, the recipe builds the module from Fedora's source package with the patch's hash pinned,
  and Secure Boot waits for a stock kernel.
- Disk encryption unlocked by the TPM, bound to the Secure Boot state only (`clevis` `pcr_ids=7`), so
  weekly updates don't stop unattended boot, with an offline recovery passphrase (E-D2); Secure Boot.
  The Kickstart package list leaves out Avahi.
- **Model hash list:** each model's SHA-256 checked against the publisher's when staged, then pinned
  in the owner's manifest and checked against it at copy time (rev 0.10).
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

0. **DNS gap:** closed now on the running box as H1a, ahead of the rest of H1.
1. **Alerts:** ntfy on aiserver, tailnet only (H2).
2. **Cockpit:** kept for now, LAN to aiserver only; left out of the recipe (H3).
3. **Updates:** weekly, kernel excluded (H1).
4. **Heat limit:** 100 °C GPU junction for 60 s, then the model stops and waits for the owner (H2).

## 6. Open questions

1. ~~Time source~~: decided (owner, 2026-12-28), `chronyd` keeps Fedora's public pool through H1's
   narrow rule.
2. **More heat limits.** Proposed: GPU memory 100 °C for 60 s stops the model like the junction
   limit; CPU 90 °C for 60 s is an alert only.
3. ~~The owner's admin device for after the move (H3, plan E open question)~~: **decided (owner,
   2026-12-29)** — `aiserver` via `osmonadmin` (`11_plan_E_rev_admin_seat.md` 0.5; folded in rev 0.16).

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

**Running box:** finding 1 was live on AMDServer. Closed the same day as H1a (owner's go): the
service accounts can no longer look up names (checked from a new SSH session; `amdserver/AGENT.md`).

Round 3, Gemini (`../../audits/plan_E8_review_gemini_r3.md`), on rev 0.4: **not ready**. Round 2:
5 resolved, 5 partly; 4 new blocking, 3 should fix, 1 note, all at the level of Fedora and systemd
behaviour. The elephant checked: the live `resolv.conf` is a regular file (H1a removed the link),
`nsswitch.conf` was left to `authselect`, and `egress-rules.service` has an `ExecReload=`. All taken
in rev 0.5; the owner agreed (2026-12-28) that round 4 covers H1 only, and H2's details get their full
check in H2's own review before it is built.

| # | Finding | Where in rev 0.5 |
|---|---|---|
| 1 | `resolv.conf` link into `/run`; `authselect` owns `nsswitch.conf` | H1 DNS paragraph: link removed (as H1a did), `nsswitch` not edited; reboot checks; `ignore-auto-dns` under `[connection]` |
| 2 | `PartOf=` restarts the download on a rules restart | H1: no `PartOf=` on the download; `ExecStartPre` kill in `egress-rules`; check |
| 3 | A reload empties the systemd-filled sets; `gsmon` named before it exists | H1: `oneshot`, no `ExecReload=`, restart only; `gsmon` created in H1 |
| 4 | `gsmon` script must read `SSH_ORIGINAL_COMMAND`; detail pull vs 16 KB | H2: fixed command list, `status` automatic, `detail` owner-only with its own cap |
| 5 | `!!` lock, SELinux label, authorized-keys mode, `AllowUsers` placement | H2 pull paragraph and checks |
| 6 | Offline install repo flags; SSH drop leaves the download running | H1: same flags both steps, signal trap, check |
| 7 | Hash list: repo files, NetworkManager, `authselect`, `nsswitch` | H2 categories |
| 8 | ICMPv6 types, address ranges, PackageKit | H1 address-range paragraph, IPv6 line, `packagekit.service` masked |

Round 4, Gemini (`../../audits/plan_E8_review_gemini_r4.md`), H1 only, on rev 0.5: **ready with
changes**. Round 3's H1 findings: 3 resolved, 2 partly. New: 2 marked blocking, 5 should fix, 1 note.
The elephant checked on AMDServer (2026-12-28): `--setopt=localpkg_gpgcheck=1` is **accepted** by this
dnf5 (finding 1 didn't reproduce; `pkg_gpgcheck` used anyway, as the current name); `resolv.conf` has
one IPv4 nameserver; the time account is `chrony`; Fedora's `20-chrony-dhcp` hook is installed and all
4 time sources are public; `dnf5-plugins` is installed. All taken in rev 0.6:

| # | Finding | Where in rev 0.6 |
|---|---|---|
| 1 | `localpkg_gpgcheck` removed in dnf5 (didn't reproduce) | `pkg_gpgcheck` |
| 2 | `ipv6.ignore-auto-dns` can't go in `NetworkManager.conf` | Set on the connection with `nmcli`; same for 9b's wifi; check `resolv.conf` |
| 3 | Traps don't fire during a foreground `systemd-run`; no SIGHUP without a terminal | Background `& wait`, `--pipe`, `EXIT` trap; check both ways |
| 4 | Dead-man's switch and rollback only half revert | Full rollback in both; `nft -c -f` first; fixed timer name |
| 5 | Neighbour replies to global addresses dropped | NS/NA to any address with hop limit 255, not via `tailscale0` |
| 6 | DHCPv4 unscoped; router-supplied NTP | DHCPv4 to the router or broadcast; `ignore-auto-ntp` if needed; check sources |
| 7 | Check list gaps | Five checks added |
| 8 | `Wants=network-pre.target`; P5 drop-in; stack restart; `chrony`; `dnf5-plugins` | All in H1; the stack-restart window noted |

With round 4 "ready with changes" and its changes folded in, H1 has had its D6 review (plan D) and
waits for the owner's go to build. H2 to H5 are reviewed before each is built.

**After round 4 (owner, 2026-12-28):** the ROCm packages are version-locked like the kernel (H1
update download, and a check). It only narrows what the weekly update may change, so it was not sent
back for review. Found while checking: Tailscale (a staged RPM, no repository enabled) and the
engine (our own build in `/usr/local`) are not touched by the weekly update; each is updated by hand
through aiserver as its own step. The engine binary's `RUNPATH` still points at its build folder in
the admin's home; harmless today (the folder is `0700` and the running engine loads from
`/usr/local/lib64/llama.cpp/`), to be stripped at the next engine update.
