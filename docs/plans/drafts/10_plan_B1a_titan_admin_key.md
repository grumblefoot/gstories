# Increment B1a: AMDServer's admin key on the owner's Titan key

DRAFT 0.4, 2026-12-29. Owner's decision (seed 0.8, question 5): with one castle, the castle admin
key moves onto the owner's Titan key instead of splitting Nobility into three accounts. **Built
2026-12-29** on the owner's go (record in section 7). 0.3 answers review round 1
(`docs/audits/b1a_0.2_review_gemini.md`, findings 1–8); 0.4 applies round 2's three nits
(`docs/audits/b1a_0.3_review_gemini.md`, LGTM with nits).

## 1. Why

Today `~/.ssh/amdserver_test` on aiserver, owned by the dev user `osmon`, gives password-free admin
(`sudo`) on AMDServer. Every agent that runs as `osmon` can use it without the owner knowing: this
chat, other chats, Antigravity, or anything a bad web page or file talks into acting (seed 2c, audit
finding 4). After B1a, a new login to AMDServer as the admin needs a touch on the owner's Titan key,
so no agent can start admin work unless the owner is there and touches the key.

## 2. What changes

- **Two new SSH keys of type `ecdsa-sk` (as built: the Titans refused `ed25519-sk`), one per Titan (main and backup, plan D step 3).** The
  private half never leaves the Titan; the file on aiserver (`~/.ssh/amdserver_titan1` and
  `_titan2`) is only a handle and is useless without the physical key. Touch required on every
  signature (OpenSSH's default for `-sk` keys). If a Titan turns out to be U2F-only and refuses
  `ed25519-sk`, use `ecdsa-sk` for it instead.
- **AMDServer** accepts only those two keys for `amdserveradmin`, each limited to aiserver's LAN
  address (`from=`). Its SSH server already accepts `-sk` keys (checked 2026-12-29: OpenSSH 10.6,
  four `sk-` algorithms allowed). Nothing else on AMDServer changes; `sudo` stays password-free there
  until the 9a rebuild (E8 H3), and Cockpit stays the accepted password surface (E8 H3).
- **The window:** aiserver's SSH config for AMDServer reuses one connection (the block in step 3).
  The first connection of a work session needs a touch; later commands ride on it.
- **The old key** comes off AMDServer and off `osmon`. A root-only copy is kept for one week as a
  break-glass rollback, then deleted.
- **Not affected:** the watcher's read-only `gsmon` key (E8 H2, its own account, not built yet);
  goldfish cells (they have no SSH to AMDServer).

**Limits of the window (accepted, stated plainly):**
- While it is open, any `osmon` process can ride on it, as with any build window.
- `ControlPersist 30m` is an *idle* timer: it counts from the last command. A process that keeps
  sending commands, or holds one open, keeps the window open for as long as it does. So the habit
  is: **close the window when you are done** (`ssh -O exit amdserver`), don't wait for the timer.
- `osmon` owns its own `~/.ssh/config`, `~/.bashrc` and `~/bin`. A bad `osmon` process could change
  the block in step 3 (e.g. make the window endless, or add a command to the next login) before the
  owner's next touch. B1a does not close that; watching `osmon`'s files waits for B1 step 6 (seed
  2c). What B1a does close: no login, and so no admin, without a touch.

**On touches:** touch the Titan only when you started something that connects to AMDServer. A
blinking key you didn't expect means some process is trying to log in: don't touch, and tell the
royal chat. (A FIDO2 PIN, `-O verify-required`, would add a PIN prompt per new connection; left out
for now by the owner, 2026-12-29; can come in a follow-up.)

## 3. Steps

Who does each: **O** the owner, **A** the agent (this chat), **R** root on aiserver through the root
route (from the separate `osmonadmin` login, seed section 5).

1. **O, on aiserver as `osmon`,** in a terminal on aiserver's own desktop (or with that desktop
   session active: Fedora gives the security key to the user at the active local desktop). Plug in
   the main Titan for the first command, the backup for the second; each needs a touch:
   ```
   ssh-keygen -t ecdsa-sk -O application=ssh:amdserver -C amdserver-admin-titan1 -f ~/.ssh/amdserver_titan1 -N ''
   ssh-keygen -t ecdsa-sk -O application=ssh:amdserver -C amdserver-admin-titan2 -f ~/.ssh/amdserver_titan2 -N ''
   ```
2. **A**, with the old key (its last use):
   - back up AMDServer's `~amdserveradmin/.ssh/authorized_keys` to `authorized_keys.pre-b1a`;
   - list every key line for `amdserveradmin` and `root`, so step 5 knows what should remain;
   - append both new public keys with `from="<aiserver LAN address>"`. The old key's line stays
     for now.
3. **A**: `mkdir -p -m 0700 ~/.ssh/cm`. Check `~/.ssh/config` has no earlier `Host`/`Match` block
   that would match AMDServer first (checked 2026-12-29: the file has none). Then add:
   ```
   Host amdserver
       HostName <AMDServer LAN address>
       User amdserveradmin
       AddressFamily inet
       IdentityFile ~/.ssh/amdserver_titan1
       IdentityFile ~/.ssh/amdserver_titan2
       IdentitiesOnly yes
       ForwardAgent no
       ControlMaster auto
       ControlPath ~/.ssh/cm/%C
       ControlPersist 30m
   ```
   (`AddressFamily inet` keeps the source an IPv4 LAN address, so it matches `from=`.)
4. **Check, from a new terminal**. Each login test uses `-S none` (skip any open window) so it
   really proves a fresh login:
   - main Titan only: `ssh -S none amdserver true` asks for a touch and works;
   - backup Titan only: the same;
   - no Titan plugged in: the same command fails;
   - the window: `ssh amdserver true` (touch), then `ssh amdserver true` again with no touch;
     `ssh -O exit amdserver`; the next `ssh amdserver true` asks again. Close it at the end.
5. **A**, with the owner present: open one Titan session with `ssh -S none amdserver`, so it
   stands apart from the window and `ssh -O exit` can't close it, and keep it open while editing (a
   lifeline).
   In a second Titan session, remove the old key's line from `authorized_keys`. Then:
   - `authorized_keys` for `amdserveradmin` holds only the two Titan `sk-` lines,
     each with `from=`; file `0600`, `~/.ssh` `0700`; `root` has no key lines (or only ones listed
     in step 2 and explained);
   - `sudo sshd -T` shows `passwordauthentication no`;
   - old key refused, without the window:
     `ssh -S none -o IdentitiesOnly=yes -i ~/.ssh/amdserver_test amdserveradmin@<AMDServer LAN address> true`;
   - fresh Titan login works: `ssh -O exit amdserver`, then `ssh -S none amdserver true`;
   - no session from the old key still open: `who` / `sudo ss -tnp state established '( sport = :22 )'`
     on AMDServer show only the Titan sessions; end any other.
   Then close the lifeline.
6. **R:** `install -d -m 0700 -o root -g root /root/break-glass`, then
   `install -m 0600 -o root -g root /home/osmon/.ssh/amdserver_test /home/osmon/.ssh/amdserver_test.pub /root/break-glass/`.
   Then **A**: `ssh-add -L` (if an agent is running) shows no old key; delete `~/.ssh/amdserver_test*`
   from `osmon`.
   **One week later:** **R** deletes `/root/break-glass/`; **A** deletes `authorized_keys.pre-b1a`
   on AMDServer.
7. **A:** record in AMDServer's `AGENT.md` and its mirror, the E8 plan, the seed (2c row closed),
   and the playbook's SSH note; tell other chats that deploy to AMDServer that it now needs the
   owner's touch and the `amdserver` alias. Old one-off scripts that name the old key
   (`amdserver/e7/p0_stage.sh`, `amdserver/e7/st_add_content.sh`, `amdserver/e7/p6_compare.py`,
   `amdserver/results/raw/imagegen/scripts/fetch.sh`) are past records and stay as they are; if one
   is ever re-run, point it at the `amdserver` alias first.

## 4. Rollback

- **Before step 5:** remove the two new key lines on AMDServer and the `Host amdserver` block on
  aiserver. Nothing else changed.
- **After step 5, before step 6:** from a Titan session, copy `authorized_keys.pre-b1a` back over
  `authorized_keys`. The old key on `osmon` works again. Then `ssh -O exit amdserver` and remove the
  `Host amdserver` block.
- **After step 6:**
  1. on AMDServer, from a Titan session, or at AMDServer's console if no Titan works, restore
     `authorized_keys.pre-b1a`;
  2. **R:** `install -m 0600 -o osmon -g osmon /root/break-glass/amdserver_test /root/break-glass/amdserver_test.pub /home/osmon/.ssh/`;
  3. **A:** `ssh -O exit amdserver` and remove the `Host amdserver` block, so nothing forces the
     Titan keys.

## 5. Checks (all)

- Each Titan logs in by itself with a touch (`-S none`); no Titan, no login; the old key refused.
- The window reuses one connection, and closes on `ssh -O exit` and after 30 idle minutes.
- AMDServer's `authorized_keys` holds only the two Titan lines; `root` has none unexplained;
  password login off; no old-key session left open.
- `~/.ssh/amdserver_test*` gone from `osmon`, not in any `ssh-agent`; the break-glass copy in a
  `0700` root folder.
- AMDServer's services unaffected (nothing there changes but `authorized_keys`).

## 6. Decided by the owner (2026-12-29)

1. Touch only for now. A FIDO2 PIN can be added in a follow-up if needed (new keys with
   `-O verify-required`, same steps).
2. Window: 30 idle minutes for now. Long jobs such as updates may need a longer window later; that
   is a one-line change to `ControlPersist`.

## 7. Build record (2026-12-29)

- **Step 1:** `ed25519-sk` failed on the Titan ("requested feature not supported"), so both keys are
  `ecdsa-sk` (`sk-ecdsa-sha2-nistp256@openssh.com`). Keygen asked for the Titans' FIDO2 PIN (already
  set); logins ask only for a touch. titan1 `SHA256:rfp2eNxES/a2sfARil82yTNENID93E5Jm1c7zTP8tGM`,
  titan2 `SHA256:q83gEIFOy+wHTLhojkoDSWkM5+xa+ov0vfuGm3wCiGk`. aiserver: Fedora 45, OpenSSH 10.6p1.
- **Step 2:** `authorized_keys` held **two** old lines, not one: the test-phase key and
  `elija-antigravity` (added 2026-12-16 18:53, used 56 times that evening from another LAN PC, never
  since; private key not on aiserver; the firewall already limits 22/9090 to aiserver). Both kept
  until step 5. root: no `authorized_keys`. Backup sha256 `9dfdb12c…96af`.
- **Step 3:** `~/.ssh/config` did not exist; created with only the `Host amdserver` block (0600);
  `~/.ssh/cm` 0700.
- **Step 4:** all pass (each Titan alone; none denied; window reuse, `-O exit`, asks again).
- **Step 5:** with the owner's lifeline open, the file was rebuilt from the two Titan lines only
  (written to a temp file, count checked, moved). Old key refused; `sshd -T` password,
  kbd-interactive and root login off; label `ssh_home_t`; only the lifeline connected.
- **Step 6:** break-glass copy in `/root/break-glass/` (0700, hashes match); `ssh-add -L` empty;
  `~/.ssh/amdserver_test*` deleted from `osmon`.
- **Follow-ups:** after 2027-01-05 delete `/root/break-glass/` (aiserver) and
  `authorized_keys.pre-b1a` (AMDServer). The staging scripts (`amdserver/e7/p0_stage.sh`,
  `e7/st_add_content.sh`, `e8/apps/st_stage.sh`) still default `SSH_KEY` to the old key; point them
  at the `amdserver` host alias the next time each is used.

