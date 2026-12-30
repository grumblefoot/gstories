# Review: plan E revision 0.1 (aiserver stays the admin seat): security architect (Claude)

2026-12-29. Brief: `plan_E_rev_admin_seat_0.1_review_brief.md`, plus the owner's note relayed during the
review: the owner enters `osmonadmin` with `su` from an `osmon` terminal and prefers to keep that,
adding a Titan touch plus PIN or password. Read-only; facts checked on aiserver with read-only commands.
Recorded by the royal chat from the reviewer's report (condensed where marked, findings complete).

## Facts checked on aiserver

- `osmon`: groups `osmon` only (no longer in `input`; plan D step 3's status text is out of date).
  `osmonadmin` in `wheel`. Both homes and `/run/user/1000` are 0700. `osmon` has linger on.
- `kernel.yama.ptrace_scope = 0`: any `osmon` process can attach to any other (Konsole, bash, kwin).
- `dev.tty.legacy_tiocsti = 0`; `fs.protected_symlinks=1`, `fs.protected_regular=1`.
- `/tmp` and `/dev/shm` are one shared sticky tmpfs.
- `pam-u2f` not installed; no `/etc/u2f_mappings`, no `/etc/pam.d/polkit-1`; `pam_wheel.so use_uid`
  commented out in `/etc/pam.d/su`.
- hidraw ACLs follow the active seat user.
- polkit: `wheel` is the admin identity; a prompt in `osmon`'s session asks for `osmonadmin`'s password.
  systemd's `empower.rules` grants group `empower` (empty today).
- `/run/tailscale/tailscaled.sock` is 0666. SELinux enforcing; `osmon` runs `unconfined_t`.

## Findings

**A0. Blocker: the entry route (sections 3, 4.1).** `su` from an `osmon` terminal conflicts with seed 5
("never su or sudo -u from the dev user's shell") and plan D step 3 (root work at a text console). With
touch plus PIN, a compromised `osmon` session can still: (1) show a fake `su` (alias, function, `~/bin`)
that runs the real one on a pty it holds and keeps the resulting shell; (2) type into the genuine admin
shell through Konsole, which `osmon` owns (with `ptrace_scope=0`, any `osmon` process can); (3) read the
PIN or password through kwin, which runs as `osmon`; (4) plain `su` keeps `osmon`'s PATH and aliases.
Touch plus PIN fixes silent escalation, password-only theft and brute force; it does not fix relay or
hijack of an owner-started `su`. Smallest fix: enter `osmonadmin` only from a fresh text console
(Ctrl+Alt+F3, password plus touch, `exit`, back) or a separate SDDM session for GUI work; logind then
takes input devices and hidraw from `osmon`'s session. Then enable `pam_wheel.so use_uid` in
`/etc/pam.d/su` so `su` from `osmon` is refused by configuration. `pam_u2f` with `pinverification=1`
on `sudo` and on `osmonadmin`'s console login (needs FIDO2 Titans with a PIN: check `fido2-token -I`).
Set `kernel.yama.ptrace_scope=1`. Cost: one VT switch, about 10 seconds per escalation.

**B1. Blocker: what the admin account runs is not integrity-checked (section 4).** The copy-first route
checks against a hash the authoring agent gives from inside `osmon`: circular if that agent is
compromised. Inputs (`~/staging`, tarballs, configs) are `osmon`-writable. Running `git`/`jj` as
`osmonadmin` in `osmon`'s repos executes repo config (`core.fsmonitor`, pagers, diff tools), not only
hooks. Fix: B1 steps 4 (owner's manifest) and 5 (root-owned export at the approved commit) become
go-live prerequisites; the admin account runs scripts only from the export, checks staged inputs against
the manifest or publisher signatures, and never runs git or jj in `osmon`'s trees.

**S1. Should fix: name aiserver root compromise (Q1, section 2).** A kernel privilege escalation from
`osmon` gives the admin key handles, sessions and the next touch; a separate device made that a
two-machine compromise. List the fourth option (a small dedicated admin device, e.g. a mini-PC with
minimal Fedora) and accept or reject it on cost. If aiserver: name the residual risk; add prompt kernel
and security updates, `ptrace_scope=1`, plan D steps 4–5 and B1 step 6 to item 7.

**S2. Should fix: contradicted documents (section 6).** E8 H2 (pull is test-phase only, LAN `from=`);
plan E 9a ("no aiserver key"), 9c ("never through aiserver"), section 5 (the tricked agent's only way
in is the USB), step 2's 9b check ("only the admin device"). Add rows.

**S3. Should fix: the Cloudflare dashboard session (4.6).** Whoever holds the dashboard session controls
tunnel ingress and Access policies. Dashboard work only in the admin session (SDDM switch user), a
browser profile used for nothing else, logged out after; never from `osmon`'s browser.

**S4. Should fix: the wall rests on one layer (4.2, 4.4).** The tailnet policy can't tell Linux users
apart; `from=` stops other hosts, not `osmon`; aiserver's nftables `skuid` rules are the one network
wall. `tailscaled.sock` is 0666; LocalAPI dialing is believed to need operator or root (not verified).
Checks as `osmon`: AMDServer:22 unreachable over LAN and tailnet, also from rootless podman/pasta and
the goldfish web cell (G7); `tailscale nc <AMDServer> 22` refused; `tailscale set --operator` unset.
B1 step 6 hashes polkit rules and group membership (`empower`).

**S5. Should fix: B1a keys and the PIN (sections 3, 5).** Go-live admin keys are new `ed25519-sk` keys
made in the admin account with a different `application=`; B1a's handles deleted; the 9a check proves
no B1a line survives; admin handles stay out of any backup `osmon` can read. Use `-O verify-required`
(PIN) for go-live keys.

**S6. Should fix: session hygiene (Q3, 4.1).** Separate login session (A0) is what separates clipboard
and Wayland. Short `ControlPersist`, `ssh -O exit`, `loginctl terminate-user osmonadmin` when done;
never forward the agent. Never type `osmonadmin`'s password into a polkit prompt in `osmon`'s session;
adopt plan D's always-refuse `/etc/pam.d/polkit-1`. Admin scripts use `mktemp`, never fixed `/tmp`
names, and don't run from `/tmp`.

**S7. Should fix: the laptop standby doesn't work (section 5, Q4).** Adding its key "in an emergency"
needs the admin access that was lost, i.e. the console. Pre-placing it puts a live admin path on the
Windows laptop. Drop it; keep the console plus a one-page "rebuild the admin seat" procedure.

**S8. Should fix: reconcile the seed (Q5).** Seed 1, 2f step 1(c) and 4 still describe `gs-noble` with
an agent-loaded change key; 2e says "inside an open window the noble agent has root". Say that at
go-live agents get no window, and whether the several-castle design keeps an agent-loaded key.

**N1.** Name aiserver by its tailnet address, not a tag (plan D step 2). Decide Tailnet Lock at go-live.
**N2.** Plan D's polkit proposal refuses for all accounts, not "the dev account".
**N3.** "Web research only through goldfish" overstates it: Claude Code's web tools prompt the owner.
**N4.** One admin account (`osmonadmin`) is acceptable; keep it small instead (terminal only, console
entry, a Cloudflare-only browser profile, nothing autostarted).

## Answers

1. Sound, over the Windows machines, once A0 and B1 are fixed and S1's residual risk is accepted on paper.
2. One account (N4).
3. Not complete: add A0, B1, S3, S4's checks, S5, S6.
4. Not worth it as described (S7).
5. Reconcile per S8; Royalty and the steward's limits unchanged.

Already good: the three-level split; agents write, only the owner runs; plain sshd on `tailscale0`;
`tag:amdserver` starts no connections; console changes on the phone; console break-glass; B1a as a step.

**Verdict: Not ready** (A0, B1). With them and the should-fix items applied, LGTM expected.
