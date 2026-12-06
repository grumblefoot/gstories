# Plan D: small steps to a dedicated service machine

Rev 1, 2026-12-06. Status: draft, not reviewed. Replaces plan C, which is frozen as a record.

## 1. Intent

Plan D is a list of small, limited changes. Each one is built and checked on its own, and each fits
a real need now. It is not an end-to-end design. Plan C grew past that (owner, 2026-12-06); its
text stays as reference, and an increment here may point to a plan C or plan B section for detail
instead of repeating it. Where plan D and an older plan disagree, plan D wins.

Origin: a fresh simplicity review (`docs/audits/simplicity_review_2026-12-06.md`) and the owner's
answers to it.

## 2. Machines and roles

| Machine | Role | Holds |
|---|---|---|
| aiserver | Dev only | Claude Code and Antigravity, Lemonade, ComfyUI, staging with made-up data, the owner's own SillyTavern |
| AMDBox | Owner's gaming PC | Its own SillyTavern; no service role |
| Service box (new, name to pick) | Services only: Ryzen 9 3950X, 2x RX 6800 XT, 64 GB DDR4-3200, ROG Crosshair VII Hero (X470), fresh Linux | SPM containers, its own model server, tester data; possibly hosted SillyTavern for edge devices; the only machine ever connected to Cloudflare |
| Edge devices | Phones, tablets (the Lenovo tablet for testing) | Clients only |

The service box is isolated from the rest of the home network. Nothing on aiserver can reach it
except, at most, the front-door port the testers use.

## 3. Goals

From the simplicity review; the owner did not correct them.

1. Nobody can take over the owner's accounts or his wife's.
2. A tricked coding agent on aiserver cannot become root, cannot quietly persist, and cannot reach
   the service box or tester data.
3. Testers reach SPM with a personal key over Tailscale, and nothing else.
4. Text written by testers or downloaded with cards is never read by an agent with shell or tool
   access.
5. The household's daily use does not change.
6. One non-expert can run it, and a machine tells him when something breaks.

## 4. Decisions

| ID | Decision (owner, 2026-12-06 unless noted) |
|---|---|
| D1 | A new dedicated service box hosts SPM and other services. Fresh Linux install, isolated from the home network, the only machine that may later get a Cloudflare tunnel. AMDBox stays a gaming PC. |
| D2 | Each PC runs its own SillyTavern. A hosted SillyTavern serves only edge devices that cannot run it; which machine hosts it is decided later (increment 14). |
| D3 | Three internal testers, usually on the Lenovo tablet, sometimes on aiserver or AMDBox. External testers come later through a Tailscale node share. |
| D4 | GitHub: the private dev repo stays private. Agents work on branches with a token limited to that repo (contents and pull requests). Humans review and merge into `main`. Real releases go to a separate public repo, done by hand; that repo does not exist yet. |
| D5 | Monitoring is a short daily hash list plus a daily "alive" push to a dead-man service, not plan C's watcher suite. |
| D6 | Reviews: one reviewer per increment, reading the change and the threat model. Two independent reviewers, one of them not Claude, only before the first tester goes live and before any public exposure. A finding blocks only if it names a concrete path from an attacker position to an asset with no second layer behind it; wording fixes go on a list. |
| D7 | Already done and carried over: C11 (Claude Code on the owner's own account, 2026-12-05); W1 to W5 and W7 to W9 from the agent workspaces draft. |

## 5. Attacker positions

- A coding agent on aiserver tricked by text it read (web pages, repos, downloads).
- A stolen or misused tester key.
- A compromised household device on the home network.
- A malicious character card or model file.
- Phishing of the owner's or his wife's accounts.

## 6. Increments

Each increment lists what changes and how it is checked. Order is a suggestion; increments in
different groups can run in parallel. "Ref" points to older text with the detail.

### Accounts

1. **Hardware keys and recovery.** Titan keys on both Google accounts, GitHub, the password manager
   and the wife's Apple account; Advanced Protection on the owner's; recovery codes sealed. Check:
   each account's security page shows keys only. Ref: plan C 4.7.
2. **Tailscale console from the phone only.** Default-deny policy, device approval on, aiserver
   never tagged and has no operator set. Check: policy file reviewed; a new device needs approval.

### aiserver

3. **Admin seat.** An `admin` account with `sudo` needing password and key touch; the dev account
   out of `wheel` and `input`; root work only at a text console. The admin account never runs
   anything from the dev-owned linuxbrew prefix. Check: `sudo` from the dev account fails. Ref:
   plan C 4.7 (bootstrap order).
4. **Managed settings file.** Connectors off, bypass mode off, hooks and MCP servers managed-only,
   cross-session messaging refused, `RemoteTrigger` denied, Read denies on credential files and
   household data. Check: `/status` shows the managed source; a denied read fails. Ref: agent
   workspaces draft 3, section 4, trimmed to this list.
5. **Shell sandbox.** Seccomp filter installed as root, sandbox with its locks; one-day trial
   first. Check: the three failure tests in draft 3, section 6.
6. **Research sessions.** Started with web tools only and memory off. Check: a removed tool is
   gone in `/status`.
7. **Lemonade API key.** Check: a request without the key is refused.

### GitHub and backups

8. **Credentials.** Revoke every GitHub credential the dev account holds today (checked from the
   phone); issue one fine-grained token for the dev repo. Check: GitHub lists only that token.
9. **Off-site backups that agents cannot delete.** Append-only or versioned, covering the repos
   and the plans. Check: one restore test.

### Monitoring

10. **Hash list and alive push.** A root job hashes the managed settings, sudoers, PAM,
    `authorized_keys`, system units, firewall, tailnet policy, `~/.config/jj` and repo jj config,
    and sends a daily alive push. Check: changing one file shows in the next report; stopping the
    job raises the dead-man alert.

### Home network

11. **Router phase 0 and guest networks.** Ref: `~/Desktop/Playbooks/home_network_hardening_plan.md`.
12. **Service box on its own segment.** Check: from aiserver and AMDBox, the service box's LAN
    address answers nothing.

### Service box

13. **Base install.** Fedora, SELinux enforcing, no agents, browser or games, no dev-account login;
    admin at its own console. Tailscale with the policy from increment 2. Check: open ports scan.
14. **Hosted SillyTavern decision.** Pick the machine that hosts SillyTavern for edge devices.
15. **SPM on the service box.** SPM's hardened containers with the tester profile, its own model
    server on loopback, the nginx front door on the Tailscale address. The box pulls a commit the
    owner names; aiserver never pushes to it. Tester data and logs stay on the box and no agent
    reads them. Check: the pass-through, key and route tests. Ref: plan C 4.2 and 4.3 (code side),
    plan B (dedicated machine).
16. **Three internal testers.** One key and one instance each. Check: each key reaches only its
    own instance.

### Later, each its own increment

- External tester through a node share.
- Cloudflare tunnel, service box only.
- Hermes and local coding on a second dev server.

## 7. Open questions

1. **`main` cannot be protected on the free plan.** The agents' token can push to `main`; "humans
   merge" is a convention backed by backups (increment 9). Accept, or keep agents without push?
2. **Household SPM.** It runs on aiserver today. Does it move to the service box with SPM testing?
3. **Testers on aiserver or AMDBox.** When a tester uses one of the PCs, which account and browser
   do they use?
4. **Web prompts.** The simplicity review suggests dropping the prompt on every fetch and search in
   build sessions (W6); research sessions stay web-only either way.
5. **Network isolation method** for the service box: what the current router can do.
6. **Service box name.**
