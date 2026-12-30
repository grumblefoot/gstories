### Findings

#### 1. `blocker` — Section 4.1 (and factual omission vs. Plan D step 3)
- **What is wrong:** Section 4.1 summarizes "rest of plan D step 3" as `pam_u2f`, polkit, and not running `osmon`'s files, omitting two open items explicitly recorded in [05_plan_D_dev_only_aiserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/05_plan_D_dev_only_aiserver.md#L106-L110): `osmon` is still in the **`input` group**, and `pam_wheel.so use_uid` in `/etc/pam.d/su` is still commented out. Membership in `input` gives `osmon` read access to `/dev/input/event*` — a compromised agent in `osmon` can keylog `osmonadmin`'s login password, `osmonadmin`'s `sudo` password, and AMDServer's `sudo` password across text VTs and Wayland sessions.
- **Fix:** Add explicit go-live gates to section 4.1: remove `osmon` from `input`, enable `pam_wheel.so use_uid` in `/etc/pam.d/su`, reboot, and verify `/proc/<pid>/status` groups for running agent processes.

#### 2. `blocker` — Section 4.6 & Section 3 (Cloudflare dashboard vs. text-console admin)
- **What is wrong:** Section 4.6 states Cloudflare tunnel and service tokens are created in the Cloudflare web dashboard and carried to AMDServer from the admin account, never in `osmon`. If `osmonadmin` is the admin account and stays text-console-only per [05_plan_D_dev_only_aiserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/05_plan_D_dev_only_aiserver.md#L84-L99), it has no web browser; running a full browser inside `osmonadmin` (`wheel`) exposes aiserver root (and therefore `gs-watch`, `gs-steward`, firewall rules, and the manifest) to browser exploits.
- **Fix:** Separate the roles cleanly: keep `osmonadmin` strictly text-console-only for aiserver root, and either (a) create a separate non-`wheel` `gs-admin` account for AMDServer SSH and a dedicated minimal browser profile used only for the Cloudflare dashboard, or (b) create the tokens on the Pixel phone (Titan/passkey login) and enter/transfer them into the admin VT without touching `osmon`. Never pass tokens as CLI arguments (use `stdin` or a `0600` file in `$XDG_RUNTIME_DIR`).

#### 3. `blocker` — Section 3 & Section 4.1–4.2 (Shared-host FIDO2 `/dev/hidraw*` persistence and B1a key rollover)
- **What is wrong:**
  1. On a shared Linux desktop, `systemd-logind` assigns `uaccess` on `/dev/hidraw*` to the active seat, but the kernel does not generically revoke already-open `hidraw` file descriptors when switching VTs. If a Titan key is plugged in while `osmon` is the active desktop session, a compromised `osmon` process can open `/dev/hidraw*` and retain access after the owner switches to the admin VT.
  2. In [10_plan_B1a_titan_admin_key.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/10_plan_B1a_titan_admin_key.md#L22-L24), B1a stores the Titan key handles (`~/.ssh/amdserver_titan1`, `_titan2`) in `osmon`. The draft does not require generating fresh handles in the admin account and retiring `osmon`'s copies at go-live.
- **Fix:** Add to section 4:
  - Physical key discipline: keep Titan keys unplugged during `osmon` sessions; plug in only after switching to the admin VT/session, and unplug before switching back.
  - Generate **new** `ed25519-sk` keys directly in the admin account at go-live (strongly consider `-O verify-required` for FIDO2 PIN on go-live keys), remove B1a's handles from `osmon` and AMDServer's `authorized_keys`, and avoid long-lived `ControlPersist` in the admin account (or require `ssh -O exit` after each session).

#### 4. `should fix` — Section 4.1 (Factual inaccuracy vs. Plan D step 3 on polkit)
- **What is wrong:** Section 4.1 says "polkit for the dev account refuses (plan D's proposal)". [05_plan_D_dev_only_aiserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/05_plan_D_dev_only_aiserver.md#L97-L101) actually proposes `/etc/pam.d/polkit-1` with `pam_deny` so **all** desktop polkit auth prompts refuse (admin work only at a text console), not a dev-account-only rule.
- **Fix:** State `/etc/pam.d/polkit-1` always-refuse (`pam_deny`), matching Plan D step 3.

#### 5. `should fix` — Section 4.4 (Contradiction with Plan D step 2 on tagging aiserver)
- **What is wrong:** Section 4.4 says "(the policy names aiserver, tagged or by node)". [05_plan_D_dev_only_aiserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/05_plan_D_dev_only_aiserver.md#L76) explicitly decided: "aiserver never tagged and no operator set."
- **Fix:** Name aiserver by node (untagged) in the tailnet policy to stay consistent with Plan D step 2, or explicitly propose amending Plan D step 2 in section 6.

#### 6. `should fix` — Section 6 (Incomplete list of documents that must change)
- **What is wrong:** Section 6 misses several statements in the context documents that become false under this revision:
  - [06_plan_E_amdserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/06_plan_E_amdserver.md#L38-L39) (E-D4 "no aiserver key", E-D5 "Data and admin rights flow one way, aiserver to AMDServer, by USB only"), step 2 (9b check: "`tailscale status` on AMDServer lists only the admin device" — now that *is* aiserver; plus "daily alive push" vs. continued `gsmon` pull), step 9a ("no aiserver key"), and section 5 ("A tricked agent on aiserver. Its only way into AMDServer is the rebuild USB (E-D5)").
  - [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md#L229) (H2: "Test phase only: 9a/9b replaces the pull (AMDServer loses aiserver's SSH)" and `gsmon` `AllowUsers` from aiserver's *LAN* address -> switches to aiserver's *tailnet* address at 9b).
  - [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L211-L217) (section 2e still assumes an open window gives a noble agent root on the castle; at go-live under this revision, no agent has access to the window).
- **Fix:** Add these entries to section 6 so the threat model (Plan E section 5), E-D5, H2's post-9b transport (tailnet `gsmon` pull vs. alive push), and seed 2e stay consistent.

#### 7. `should fix` — Section 4.2 & 4.7 (Session isolation, socket hygiene, G7, and manifest/copy-first gate)
- **What is wrong:** Section 4 does not explicitly require:
  - Separate `systemd-logind` session / VT (never `su` or `sudo -u` from `osmon`'s KDE session) so `XDG_RUNTIME_DIR`, Wayland compositor, user D-Bus, and clipboard are never shared with `osmon`.
  - Keeping `ControlPath` (`~/.ssh/cm/%C`, `0700`) and `SSH_AUTH_SOCK` (`$XDG_RUNTIME_DIR`, `0700`) out of shared `/tmp`.
  - Explicitly calling out **G7** (goldfish web cell blocked from LAN/tailnet/loopback, currently open in [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md#L134) 2c) in 4.2 — especially since section 2 cites "web research only through goldfish cells" as a present strength.
  - Requiring either **B1 step 4 (owner's manifest)** or an explicit root-copy + diff + SHA-256 verification step (seed section 5) before running any agent-authored script against live AMDServer.
- **Fix:** Add these explicit checks to section 4 (items 1, 2, and 7).

#### 8. `should fix` — Section 5 (Cold standby on the laptop doesn't work as described if aiserver is lost)
- **What is wrong:** Section 5 proposes generating Titan SSH handles on the laptop and keeping them off *both* the tailnet policy and AMDServer's `authorized_keys` until an emergency. If aiserver is down or lost, adding the laptop's public keys to AMDServer's `authorized_keys` requires standing at AMDServer's physical console — which is already break-glass root. As described, it provides no away-from-home recovery.
- **Fix:** Clarify which recovery goal is intended:
  - **Local-only fallback (aiserver dead for days):** Pre-testing Windows FIDO2 SSH once is worthwhile; keeping keys off both tailnet and `authorized_keys` is safe and gives you a tested laptop path after one console visit.
  - **Away-from-home fallback:** Pre-place the laptop's Titan public keys in AMDServer's `authorized_keys` with `from="<laptop-tailnet-ip>"` (and ideally `-O verify-required`), while keeping the laptop blocked in the Tailscale policy until enabled from the phone in an emergency.

#### 9. `nit` — Section 4.5 (`AllowUsers` wording and steward target account / IPv4-IPv6 `from=`)
- **What is wrong:** `AllowUsers` names SSH user accounts (optionally `user@host`), not keys; keys and `from=` live in `authorized_keys`. The draft also does not name which AMDServer account the steward's forced-command keys log into, nor note `AddressFamily inet` (or listing both IPv4 and IPv6 tailnet addresses in `from=`, as [10_plan_B1a_titan_admin_key.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/10_plan_B1a_titan_admin_key.md#L76-L86) did for LAN).
- **Fix:** Clarify the exact AMDServer account(s) in `AllowUsers` and note tailnet IPv4/IPv6 matching for `from=`.

---

### Answers to Section 7 Questions

1. **Is aiserver a sound admin seat with these controls? What does the separate-device design lose?**
   - **Yes, conditionally** (once blockers 1–3 and the should-fix items above are closed). Against two unmanaged general-purpose Windows PCs and Android devices, a hardened Fedora host with a walled-off admin account is the least risky device available.
   - **What is lost:** (a) **Kernel/hardware isolation** — a Linux kernel LPE in `osmon` becomes root on aiserver and can hijack the owner's next Titan-authenticated SSH session (residual risk; cannot be fully closed on one host, should be stated explicitly as accepted); (b) **independent failure domain** — losing aiserver takes down both admin and watcher/steward/ntfy simultaneously (mitigated by missing-heartbeat detection on the phone); (c) **Plan E's USB-only/one-way invariant** — must be updated in Plan E section 5 and E-D5.
2. **One admin account (`osmonadmin`) or a separate one for AMDServer (`gs-admin`)?**
   - **Recommend two accounts:** keep `osmonadmin` (`wheel`, text-console only, no browser, no AMDServer keys) for aiserver root, and create `gs-admin` (no `wheel`, no `sudo` on aiserver) for AMDServer Titan SSH and, if needed, the minimal Cloudflare dashboard browser profile. That prevents any compromise of `gs-admin` (or a browser used for Cloudflare) from escalating to aiserver root. If keeping one account, Cloudflare dashboard work must stay off `osmonadmin` (e.g., phone only).
3. **Are items 1–7 of section 4 complete and enough?**
   - **Not yet.** Missing: removing `osmon` from `input` and enabling `pam_wheel.so use_uid` in `/etc/pam.d/su` (blocker 1); resolving the Cloudflare browser vs. text-console contradiction (blocker 2); `/dev/hidraw*` plug-in discipline + fresh go-live Titan keys (blocker 3); explicit VT/session separation (no shared Wayland/D-Bus/clipboard, no sockets in `/tmp`), G7 web-cell fix, and B1 step 4 manifest / root-copy verification (finding 7).
4. **Cold standby on the laptop: worth having, and safe as described?**
   - Safe as described, but doesn't enable away-from-home recovery because the keys aren't in `authorized_keys` (see finding 8). Testing Windows FIDO2 SSH ahead of time is worth doing; decide explicitly between local-only fallback (console visit needed) vs. pre-authorized keys gated by the phone-controlled Tailscale policy.
5. **Does anything in the seed need to change?**
   - **Core invariants hold:** "Royalty holds no key" and the steward's forced-command limits do **not** need to loosen (this revision strengthens them by removing SSH from `osmon` entirely at go-live).
   - **Updates needed:** Beyond section 6's note for seed 2f/4 (watcher and steward required at go-live even with one castle), note in seed 2f/4 that `gs-noble` isn't needed for one castle because the owner runs changes directly from the admin account, update seed 2e (no agent rides the go-live window), and reflect aiserver's elevated go-live role in seed 2c.

---

Not ready
