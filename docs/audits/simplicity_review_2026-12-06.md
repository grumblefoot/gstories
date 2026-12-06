# Simplicity review of plan C rev 8 and agent workspaces draft 3

Date: 2026-12-06. One fresh `security-architect` run with no prior context. Question from the owner:
"If we were building this security plan today, now that we have a better idea of the scope, is
this the simplest version we could design?" New facts given: SPM containerized; live SPM testing
may move to AMDBox, leaving aiserver for dev only; jj installed; GitHub free; Claude Pro budget.

## Verdict
No. Most of plan C exists because the tester service shares aiserver with coding agents. If AMDBox
becomes a dedicated Linux service box, write a short plan D (~300 lines): keep plan C's identity
and admin-seat core, move the service to AMDBox. If AMDBox stays the Windows gaming PC (per
`~/Desktop/Playbooks/home_network_hardening_plan.md`, LM Studio on :1234 without a key, "the most
likely of the owner's machines to be compromised"), the move makes things worse.

## Proposed design
- Accounts and network: hardware keys everywhere, Advanced Protection, phone-only Tailscale
  console, default-deny policy, device approval; testers get a node share of AMDBox only, one port;
  no path from aiserver to AMDBox; guest Wi-Fi and router phase 0; agents get a fine-grained token
  for two repos (contents, pull requests); append-only off-site backups.
- aiserver (dev only): admin seat (dev account out of wheel and input, key-touch sudo); one managed
  settings file with the shell sandbox and its locks; Lemonade gets an API key; daily alive push
  plus a short daily hash list. Ideally household SillyTavern and SPM move off aiserver.
- AMDBox (service only): Fedora, SELinux, no agents, browser or games, no dev-account login; SPM
  hardened compose with the plan C 4.3 code fixes; llama-server on loopback; nginx front door from
  4.2 on the Tailscale address; AMDBox pulls an owner-named commit, aiserver never pushes; tester
  data never reaches an agent.

## Cut, replace, defer
- Cut: 4.3 service accounts, per-account nftables, gst-netns, privileged ports, GPU residue; C19;
  C13 key split; 4.4 timers, listener checks, stop-only sudo; the 4.6 marker test; most of C2.
- Replace: the 4.6 validating digest machinery with "AMDBox logs never reach an agent"; the 4.7
  watcher suite and C16 with the short hash list, alive push and a weekly sharee check.
- Defer: Lemonade's own account; the household-log tripwire (gone if household moves).
- From draft 3: cut the git-bundle push flow, `ask` on every fetch and search (keep the research
  session's web-only tools), the model-intake account (keep safetensors/GGUF only, pinned
  revision); defer dev containers and VMs.
- Keep though costly: admin seat; hardware keys and phone-only console; managed settings plus
  sandbox; append-only off-site backups; nginx front door and its tests.

## AMDBox move
Better: separate hardware with a tailnet policy between agents and tester data. Worse: AMDBox as
it is today is the weakest machine; any aiserver-to-AMDBox path becomes a pivot; two machines to
patch; testers still learn the home public IP; several testers need several keys and instances.

## Audit process for a Pro plan
One reviewer per change, reading the diff plus the threat model; two independent reviewers (one
not Claude) only at the go-live gate. A finding blocks only if it names a concrete path from an
attacker position to an asset with no second layer. Wording fixes go to a list. Spend effort on
built-system tests.

## Decisions put to the owner
1. AMDBox as a dedicated Linux service box, no gaming (recommended yes).
2. Household SillyTavern and SPM move to AMDBox too (recommended yes).
3. How many internal testers, on whose devices.
4. Scoped agent GitHub token instead of the bundle flow, with the AMDBox deploy pin as the gate.
5. Short watcher list instead of the 4.7 suite.
6. Freeze plan C rev 8 as a record and start plan D.

## Reviewer's local notes
uid 1000 still in wheel and input; nftables inactive, SELinux enforcing; Lemonade on loopback
13305 and 9000 without a key; jj 0.41.0 under the uid 1000-owned linuxbrew prefix, early on PATH;
SPM uses jj colocated with git; gstories does not. Unverified: jj config can define commands it
runs (add `~/.config/jj` and `.jj/repo/config.toml` to the hash list); jj snapshots new
non-ignored files automatically; the admin account must never run linuxbrew binaries.
