<!-- Plan E step 8, refined for the owner's working model of 2026-12-28. Draft. -->
# Plan E, step 8: controls on AMDServer (outbound block, monitoring, admin path, recipe)

DRAFT rev 0.2, 2026-12-28 (0.2: the owner's answers, section 5). Not reviewed, nothing built. Refines plan E step 8
(`../06_plan_E_amdserver.md`) for the owner's working model: dev and admin stay on aiserver,
services are deployed onto AMDServer and tested there with local users over the tailnet, and the
wipe and rebuild (9a) come only once the stack is mature. Plan D's rules apply: the owner's go before
each increment, one reviewer per increment (D6), two before anything opens to the internet.

How the layers fit together: `castle_layers.md`. Step 8 is the ground they stand on.

## 1. Goal

Controls that hold whatever service runs on AMDServer:

- AMDServer reaches nothing outside unless aiserver opens a short, logged window (F1).
- The owner learns within a day if something is wrong, by numbers, without anyone reading chats.
- The admin path and the rebuild recipe are written and tested, so 9a is a repeat, not an experiment.

**Not in this step:** the Gatehouse, the bailey or the forebuilding (`castle_layers.md`); the tunnel
and Cloudflare (step 9c); disk encryption and Secure Boot on the live box (recipe only, applied at 9a).

## 2. What exists today (read 2026-12-28)

| Fact | Consequence |
|---|---|
| `table inet egress` drops outbound traffic for `llm`, `spm`, `st`, `stfront` only (by account) | Root and `amdserveradmin` can reach anything, including the internet |
| Root timers `dnf-makecache` and `fwupd-refresh` run on their own | AMDServer downloads metadata itself, against E-D8 ("AMDServer downloads nothing itself"). Small, but the first thing H1 closes |
| `tailscaled` (root) needs Tailscale's coordination servers and relays | It must keep a narrow exception (E-D8 interim exception) |
| Kernel 7.3.9 with the patched `amdgpu` module in `updates/`; kernel packages version-locked | The recipe needs a Fedora kernel with the VFCT fix (7.3.10 or later), or builds the module (plan E step 8) |
| Agents use password-free `sudo` over LAN SSH from aiserver (E-D4) | A Titan-key `sudo` would stop that; it belongs to the rebuild, not to now |
| AMDServer can't open connections to aiserver (tailnet policy and P5) | Monitoring is pulled by aiserver over SSH, not pushed |
| Disk 30 % used of 100 GB; 57 GB RAM available with models loaded | No pressure; monitoring sets thresholds anyway |

## 3. Increments

### H1. Outbound block for the whole machine (F1)

- `table inet egress` gets a host-wide rule: **outbound to anything but loopback is dropped** for
  every account, root and the admin account included, with these exceptions:
  - replies on connections that came in (SSH from aiserver, the tailnet to `stfront`): already allowed;
  - `tailscaled`, matched by its systemd cgroup, to the internet (coordination and relays);
  - the local DNS resolver and DHCP on the LAN, so the network stays up;
  - an **update window**, off by default (below).
- **The update window.** A named set in the table, empty by default. aiserver opens it over SSH with a
  fixed command (`egress-window open <minutes>`, at most 60); a root timer on AMDServer closes it at
  the end whatever happens. While open, only root may reach the internet on TCP 443 (Fedora's mirrors
  for `dnf`). Every open and close is logged and shows in H2's numbers. No service account ever gets it.
- `dnf-makecache.timer` and `fwupd-refresh.timer` are masked. `dnf upgrade` runs inside a window,
  **weekly** (owner, 2026-12-28), started from aiserver by the owner or by an agent on the owner's go
  (E-D8 interim exception, now with a door that shuts itself). Kernel packages stay locked.
- Gatehouse's `home` account will need TCP 443 to Google (E7b 3.6, owner agreed 2026-12-27). That
  exception is added in the Gatehouse deployment step, by account, not here.

**Check:** as `amdserveradmin` and as root, `curl` to an internet address and to the LAN (other than
DNS) fails, with drop counters rising; `tailscale status` stays online after `systemctl restart
tailscaled` and a reboot; the household chat still streams over the tailnet; with the window open,
`dnf check-update` works as root and fails as `amdserveradmin`; the window closes on its own after
the set minutes and after a reboot; all checks from 7a P1 still pass.
**Rollback:** `egress-rules.service` loads the saved previous `egress.nft`; unmask the two timers.

### H2. Monitoring and alerts, numbers only

Deterministic and LLM-free (runtime survival split, `AGENTS.md`).

- **On AMDServer, a root timer every 5 minutes** writes one small numbers-only status file: each unit
  active or not and its restart count; GPU junction and memory temperature, power and clocks per card;
  CPU temperature; disk and memory use; egress drop counters per account; kernel error counts (MCE,
  AER, ring timeouts, GPU resets); update window open or closed; Tailscale online.
- **Heat limit:** if a GPU's junction stays above 100 °C for 60 s (owner, 2026-12-28), the
  timer stops `llm-chat@` and records why. It does not restart it: the owner decides.
- **File hash list:** a daily hash of `/etc/gstories/`, `/etc/nftables/`, the systemd units in
  `/etc/systemd/system/`, `/usr/local/{bin,sbin}/`, `stfront.py` and its allowlist, compared with a
  list kept on aiserver. A change outside a recorded deployment is an alert.
- **aiserver pulls** the status file over the existing LAN SSH (no new port, no connection from
  AMDServer), every 15 minutes, keeps 30 days and checks thresholds. Missing a pull for an hour is an
  alert itself.
- **How alerts reach the owner (owner, 2026-12-28):** ntfy, self-hosted on aiserver, listening on
  127.0.0.1 and on the tailnet only, with its app on the owner's phone. Nothing goes to a third party.
  Opening its port on aiserver's tailnet zone and a tailnet policy grant from the phone to it need the
  owner's OK in the H2 step. The Gatehouse can use the same route (its spec's open question 1).
- No chat, card, log line or SPM content is read or sent; only counts and states (E-D4).

**Check:** each threshold fires on a test value; stopping a unit, raising a drop counter and changing
a hashed file each raise an alert; a stopped pull raises one; the heat limit stops a test unit and
leaves it stopped; a week of status files stays under a few MB.

### H3. Admin path, written now, applied at 9a

Kept out of the running box, because it would end the agents' password-free `sudo` (E-D4) while
services are still being deployed:

- `sudo` needs a password and a Titan key touch (`pam_u2f`, plan D step 3); SSH only on `tailscale0`
  from the owner's admin device, key only (plan E step 4); no Cockpit.
- Written as recipe scripts and tested in a VM on aiserver (H4). The owner's admin device is named
  here (plan E open question).
- **Now, on the running box:** Cockpit stays, open on the LAN to aiserver only (owner, 2026-12-28).
  The recipe leaves it out.

### H4. The recipe

- A Kickstart file and setup scripts in this repo, no secrets, that rebuild AMDServer from the Fedora
  ISO to the state reached by then: host prep (7a P1), keep (P2), and each later layer as it lands.
  7a's scripts are the start.
- **Kernel:** check whether a Fedora kernel with the VFCT fix is out (through `goldfish-research
  --profile web`). If yes, the recipe uses it and the patched module retires; if not, the recipe
  builds the module from Fedora's source package with the patch's hash pinned.
- Disk encryption unlocked by the TPM (E-D2) and Secure Boot (with a stock kernel) as recipe settings.
- **Model hash list:** each model's SHA-256 checked against the publisher's, recorded in the repo.
- **Tested in a VM on aiserver** (no GPUs: everything but the GPU parts), from the ISO to H1's checks.
  The real run is 9a.

**Check:** a VM built from the recipe passes 7a P1's checks and H1's; the hash list matches the
publishers; a second run from scratch gives the same result.

### H5. Smaller items (ops, not increments)

- After the extra PSU cables arrive: `verify-gpus.sh` and a short two-card load; optionally both cards
  at their caps at once (service stopped, owner's OK).
- Tailscale update to the current release: downloaded and checked on aiserver, copied over (S8-R9).
- The quarantine reader's one end-to-end run on a harmless file, before its first real use (7a E-D4).

## 4. Order

H1 → H2 → H4, with H3 written alongside H4. H5 items fit in wherever convenient. The Gatehouse
deployment (E7b G1) can start after H1, since its `home` exception is added on top of H1's rules.

## 5. Owner's answers (2026-12-28)

1. **Alerts:** ntfy on aiserver, tailnet only (H2).
2. **Cockpit:** kept for now, LAN to aiserver only; left out of the recipe (H3).
3. **Update windows:** weekly, kernel excluded (H1).
4. **Heat limit:** 100 °C junction for 60 s, then the model stops and waits for the owner (H2).

Still open: the owner's admin device for after the move (H3, plan E open question), named when H3 is
written.
