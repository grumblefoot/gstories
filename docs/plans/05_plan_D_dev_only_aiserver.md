# Plan D: aiserver as a dev-only machine

Rev 3, 2026-12-06. Status: draft, not reviewed. Replaces plan C, which is frozen as a record.

> **Point in time (note of 2027-01-01).** Plan D's process (small increments, D6 review, the owner's go)
> still governs. Several of its steps were superseded by later owner decisions recorded in `AGENTS.md`,
> which wins: D4 and step 6 (agents never push; the owner pushes with a Titan-backed deploy key),
> goal 3 and step 4 (aiserver's dev data is readable by agents; only `.env` files are blocked, in Claude
> Code's managed settings), and step 3's account details (see `AGENTS.md` and the seed, section 2c).

## 1. Intent and scope

Plan D is a short list of small changes, each built and checked on its own. It is not an
end-to-end design; plan C grew past that. Older plans stay as reference text, and a step may point
to a plan C or plan B section for detail. Where plan D and an older plan disagree, plan D wins.

**In scope:** the owner's accounts, aiserver as a dev-only machine, GitHub and backups, a small
amount of monitoring, and the new home router.

**Out of scope, each a follow-up plan:** the service box (AMDServer) and SPM hosting on it; the
household SPM instance; hosted SillyTavern for edge devices; testers; Cloudflare; Hermes on a
second server. SPM testing is off while the container work goes on, so nothing here waits on them.

Origin: `docs/audits/simplicity_review_2026-12-06.md` and the owner's answers to it.

## 2. Machines

| Machine | Role now | Later |
|---|---|---|
| aiserver | Dev only: Claude Code, Antigravity, Lemonade, ComfyUI, the owner's own SillyTavern | Same |
| AMDBox | Owner's gaming PC, its own SillyTavern | Same |
| AMDServer | Not bought yet; configuration open (GPU choice among 2x RX 6800 XT or an RTX 4060 12 GB) | Service box, follow-up plan |
| Home network | ASUS: RT-BE92U main router (live 2026-12-06); RT-AX89X node in the computer room (aiserver, AMDBox) on wireless backhaul; RT-AX82U node | AMDServer on its own isolated network, likely Wi-Fi only (open question 1) |

## 3. Goals

1. Nobody can take over the owner's accounts or his wife's.
2. A tricked coding agent on aiserver cannot become root, cannot quietly persist, and cannot read
   the owner's credentials.
3. Text written by others (downloaded cards, chats, logs) is never read by an agent with shell or
   tool access.
4. The household's daily use does not change.
5. One non-expert can run it, and a machine tells him when something breaks.

## 4. Decisions

| ID | Decision (owner, 2026-12-06 unless noted) |
|---|---|
| D1 | A dedicated service box, AMDServer, will host SPM and other services later: fresh Linux, isolated, the only machine that may ever get a Cloudflare tunnel. Its own plan. |
| D2 | Each PC runs its own SillyTavern. Hosting SillyTavern for edge devices is a follow-up. |
| D3 | Internal testing moves off aiserver. Testers use Chrome with a second Google account, not the account the owner's services use. |
| D4 | GitHub: the private dev repo stays private. Agents work on branches with a token limited to that repo (contents and pull requests). Humans review and merge into `main`. On the free plan this is a habit, not enforced; backups (step 7) cover a bad push. Accepted. Releases go to a future public repo, by hand. |
| D5 | Monitoring is a short daily hash list plus a daily alive push, not plan C's watcher suite. |
| D6 | One reviewer per step, reading the change and the threat model. Two independent reviewers, one not Claude, before any tester goes live or anything is exposed publicly. A finding blocks only if it names a concrete path from an attacker position to an asset with no second layer; wording fixes go on a list. |
| D7 | Carried over: C11 (Claude Code on the owner's own account, done 2026-12-05); W1 to W5 and W7 to W9 from the agent workspaces draft. |
| D8 | Every web fetch and search prompts the owner, in build and research sessions alike (W6, option A). Revisit after a week of counting prompts; the next option is listed sites without a prompt. |

## 5. Attacker positions

- A coding agent on aiserver tricked by text it read (web pages, repos, downloads, cards).
- A compromised household device on the home network.
- Phishing of the owner's or his wife's accounts.

## 6. Steps

Each step lists what changes and the check that shows it worked. Steps 1 and 2 need no aiserver
root work; steps 3 to 5 are root work at the console.

1. **Hardware keys.** Done 2026-12-06. Owner's Google account: Advanced Protection on, two Titan
   keys (main and backup, each used once) plus biometric passkeys on the Pixel 10 Pro and Pixel
   tablet; Advanced Protection has no recovery codes, so the four methods are the recovery.
   GitHub: both Titan keys (preferred), Google Authenticator as backup, phone and email 2FA
   removed, recovery codes downloaded (kept offline, not on aiserver). The password manager is
   Google Password Manager, covered by the Google account. The wife's Google and Apple accounts are
   left to her, outside this plan (owner, 2026-12-06).
   Check: owner confirmed each security page; no reviewer, as the step was account settings done
   by the owner with nothing built.
2. **Tailscale console from the phone only.** Done 2026-12-06. Default-deny policy: the phone and
   both tablets reach SillyTavern on aiserver (tcp 8000), nothing else; no Tailscale SSH rules. The
   laptop SSH and aiserver-to-LM-Studio dev flows are switched off, with how to turn them back on in
   `~/Desktop/Playbooks/home_network_hardening_plan.md` (appendix, the only copy of the policy).
   Device approval on, Send Files off, key expiry off for aiserver only, aiserver never tagged and
   no operator set. The Lenovo tablet stays signed in as the owner, untagged (it is only handed to
   testers in person and watched). Console changes are made from the Pixel 10 Pro only.
   Check: SillyTavern opened from the phone after saving; aiserver's Tailscale reports no SSH
   access allowed; aiserver's key expiry shows disabled. Review:
   `docs/audits/plan_D_step2_tailscale_review.md`.
3. **Admin seat.** An `admin` account whose `sudo` needs a password and a key touch; the dev account
   out of `wheel` and `input`; root work only at a text console; the admin account never runs
   anything from the dev-owned linuxbrew prefix. Check: `sudo` from the dev account fails.
   Ref: plan C 4.7, bootstrap order.
   Status 2026-12-06: discussed, not started. Facts checked on aiserver: `osmon` is in `wheel`
   and `input`; `pam-u2f` 1.4.0 is in the Fedora 44 repo, not installed; linuxbrew is put on PATH
   only by `osmon`'s `.bashrc`, so `admin` won't pick it up; `/etc/pam.d/polkit-1` does not exist
   (Fedora's default is `/usr/lib/pam.d/polkit-1`). **Finding:** Fedora's firewalld polkit rule
   lets any `wheel` member in an active local session change the firewall with no password, so
   today any agent running as `osmon` can open ports without `sudo` (not tested, to avoid changing
   the firewall). Leaving `wheel` closes it, along with Fedora's other wheel-only rules (KDE clock,
   third-party repos).
   Outline (owner walked through it): root password set at a text console with `/usr/bin/sudo` in
   full; install `pam-u2f pamu2fcfg`; `useradd -m -G wheel admin`; both Titan keys mapped in
   root-owned `/etc/u2f_mappings`; `auth required pam_u2f.so authfile=/etc/u2f_mappings cue`
   above the `system-auth` include in `/etc/pam.d/sudo`, tested from a second console with a root
   console open; `osmon` out of `wheel` and `input`; `pam_wheel.so use_uid` in `/etc/pam.d/su`;
   reboot; check groups of agent processes in `/proc/<pid>/status`.
   Proposed, awaiting the owner: `/etc/pam.d/polkit-1` that always refuses (`pam_deny`), so no
   desktop pop-up can grant admin rights; admin work only at the text console. A desktop dialog
   cannot prove its origin, and a key touch alone can be tricked, so refusing all of them is the
   simpler control. Costs: Discover updates, the firewall settings screen, system-wide Flatpaks,
   printer setup and date/time move to the console.
   Open for the owner: (1) the always-refuse polkit file, yes or no; (2) anything on aiserver that
   needs `input` (controller, remote desktop); (3) one reviewed script run from a root-owned
   folder, or typed commands. Then one review (D6) before it runs.
   Status 2026-12-15, part done by the owner: admin account `osmonadmin` created (in `wheel`);
   `osmon` taken out of `wheel` (its running processes show groups `osmon` and `input` only), which
   closes the firewalld polkit finding for the dev account. Not done yet: `osmon` still in
   `input`; `pam-u2f` not installed, so `sudo` takes a password only; `pam_wheel.so` in
   `/etc/pam.d/su` still commented out; no `/etc/pam.d/polkit-1` (open item 1). Check for the
   rest: `sudo` from `osmon` fails (expected, as `osmon` is not in `wheel`); a key touch is asked
   for by `sudo` as `osmonadmin`.
4. **Managed settings file.** Connectors off, bypass mode off, hooks and MCP servers managed-only,
   cross-session messaging refused, `RemoteTrigger` denied, Read denies on credential files and
   household data. Check: `/status` shows the managed source; a denied read fails.
   Ref: agent workspaces draft 3, section 4.
5. **Shell sandbox.** Seccomp filter installed as root; a one-day trial, then the sandbox with its
   locks in the managed file. Check: the three failure tests in draft 3, section 6.
6. **GitHub credentials.** Revoke every GitHub credential the dev account holds today, checked
   from the phone; issue one fine-grained token for the dev repo. Check: GitHub lists only it.
7. **Off-site backups agents cannot delete.** Versioned or append-only, covering the repos and the
   plans. Check: one restore.
8. **Hash list and alive push.** A root job hashes the managed settings, sudoers, PAM,
   `authorized_keys`, system units, firewall, tailnet policy and jj config, and sends a daily alive
   push. Check: a changed file shows in the next report; stopping the job raises the alert.
9. **New router.** The RT-BE92U is the main router (live since 2026-12-06), with the RT-AX89X and
   RT-AX82U as nodes: admin password and firmware updates on all three, remote admin (WAN access)
   off, WPS off, UPnP off, a guest network for IoT and visitors with intranet access off. (LAN > VLAN
   page checked 2026-12-06: absent; see open question 1.)
   Check: guest devices cannot reach aiserver. Done 2026-12-06: settings applied on the RT-BE92U
   (AiMesh nodes take admin login, WPS, UPnP and remote admin from it); a phone on the guest
   network could not reach aiserver, and aiserver got no ping reply and no TCP answer from it.
   Ref:
   `~/Desktop/Playbooks/home_network_hardening_plan.md`.

Smaller items that can ride along with any step: a Lemonade API key; research sessions started
with web tools only and memory off.

## 7. Open questions

1. **How AMDServer is isolated.** Researched 2026-12-06 against ASUS's documentation (FAQs 1049414,
   1049415, 1050281, 1042732, 1045327, 1009857). Findings:
   - The RT-AX82U cannot do it. It has no 3.0.0.6 firmware (latest 3.0.0.4.388_25103), so it has
     no "Network" profiles (Guest Network Pro) and no LAN > VLAN; on a 3.0.0.4 node, guest
     networks are Wi-Fi only.
   - The RT-BE92U (3.0.0.6.102_40497) probably can: its release notes mention "Networks profiles",
     but it is not on ASUS's official model lists, and ASUS calls VLAN ports an early beta.
   - ASUS documents isolation in one direction only (guest cannot reach the main network with
     "Access Intranet" off).

   Checked by the owner, 2026-12-06: the RT-BE92U has no LAN > VLAN page, so no wired port can be
   put on its own network. Leading option: AMDServer on Wi-Fi only, on its own "Network" profile
   (the RT-BE92U already runs separate home, guest and IoT networks) with its own SSID, WPA3, a
   long unique password and Access Intranet off; its wired port unplugged or disabled; a host
   firewall on AMDServer as the second layer. Costs: Wi-Fi drops and slower model downloads.
   A wired option would need extra hardware: a small router or firewall that can block traffic to
   the home network in both directions. Rejected: the RT-AX82U as a second router (stock firmware
   cannot stop the PC reaching the main network). Whichever is used, test both directions (ping
   and a port scan each way). The RT-AX82U is no longer needed for AMDServer and stays an
   ordinary node. The choice is made in the AMDServer follow-up plan.
