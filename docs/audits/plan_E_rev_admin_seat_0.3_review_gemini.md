### Findings

#### 1. `should fix` — Sections 3 & 4 (`/var/log/gs-run/` permissions break non-root `gs-run`)
- **What is wrong:** Section 4 splits `gs-run` into two modes: `gs-run <name>` runs as non-root `osmonadmin` (without `sudo`) for AMDServer scripts, and `sudo gs-run <name>` runs as root for aiserver scripts. However, Section 3 specifies `/var/log/gs-run/` as `root-owned, 0755, files 0644`. Under `root:root 0755`, non-root `osmonadmin` will get `EACCES` when writing run logs.
- **Fix:** Allow `osmonadmin` to write logs without opening the directory to `osmon`: either make `/var/log/gs-run/` `root:osmonadmin` `1775` (files `0644`), or split into `/var/log/gs-run/root/` (`root:root 0755`) and `/var/log/gs-run/admin/` (`osmonadmin:osmonadmin 0755`).

#### 2. `should fix` — Sections 5.2 & 5.6 (`gs-cf` handoff permissions, untrusted-input validation, hidraw discipline, and outbound wall)
- **What is wrong:** Moving the Cloudflare browser into `gs-cf` closes the Round 2 blocker, but four details of the `gs-cf` boundary are missing or will break:
  1. **Unlink permission:** Section 5.6 puts a `0640` drop file (`gs-cf:osmonadmin`) "in a folder `osmon` can't enter" and has non-root `gs-run cf-token` (`osmonadmin`) read and **delete** it. On Linux, unlinking requires write permission on the parent directory; a `gs-cf:osmonadmin 0750` folder will block `osmonadmin` from deleting the file (`EACCES`).
  2. **Untrusted-input validation:** Because `gs-cf` runs a web browser, it is less trusted than `osmonadmin`. Reading from a `gs-cf`-writable directory without explicit hardening risks symlink tricks or unexpected input reaching `gs-run cf-token` or AMDServer's stdin.
  3. **Titan/hidraw discipline for `gs-cf`:** `gs-cf` uses `pam_u2f` at SDDM and the Titan key in the browser for Cloudflare. Switching from `gs-cf` to `Ctrl+Alt+F3` without logging out of `gs-cf` and unplugging/re-plugging the Titan carries the same `/dev/hidraw*` persistence hazard as switching from `osmon`.
  4. **Outbound wall:** Section 5.2 walls off `osmon` from AMDServer, but does not include `gs-cf`.
- **Fix:**
  - Put the drop file in a dedicated directory owned `osmonadmin:gs-cf` mode `0770` so `gs-cf` can create the `0640` file and `osmonadmin` can unlink it, while `osmon` cannot enter.
  - Require `gs-run cf-token` to open the file with `O_NOFOLLOW`, verify it is a regular file owned by `gs-cf`, enforce a small size cap and strict token charset/format validation (no shell interpolation, no newlines/control characters), stream it over stdin, and unlink it.
  - Extend Section 4/5.5's Titan discipline to `gs-cf`: log out of `gs-cf` (`loginctl terminate-user gs-cf`) and unplug the Titan before switching to `Ctrl+Alt+F3` for `osmonadmin`.
  - Block `gs-cf` from AMDServer (all ports, LAN and tailnet) in Section 5.2 (or state aiserver's outbound rule as default-deny to AMDServer for all accounts except `osmonadmin`, `gs-watch`, and `gs-steward`).

#### 3. `should fix` — Sections 5.1 & 5.6 (SDDM `pam_u2f` scoping and enforcing console-only for `osmonadmin`)
- **What is wrong:** Section 5.6 requires `pam_u2f` on `gs-cf`'s SDDM login, and Section 5.1 requires `osmonadmin` to be text-console only. On Fedora, `/etc/pam.d/sddm` applies to every graphical login: adding `pam_u2f` unconditionally without scoping (`pam_succeed_if` or `nouserok`) would lock `osmon` out of SDDM if `osmon` is not in `/etc/u2f_mappings`, while `osmonadmin` would still be allowed to log into SDDM unless explicitly denied there.
- **Fix:** State in Sections 5.1 and 5.6 that `/etc/pam.d/sddm` scopes `pam_u2f` to `gs-cf` (leaving `osmon`'s desktop login unaffected) and explicitly denies `osmonadmin` (e.g., via `pam_listfile` or `pam_succeed_if`) so "text console only" is enforced by PAM.

#### 4. `nit` — Section 4 (`gs-run` clean-clone source)
- **What is wrong:** Section 4 says the root export script "reads the approved commit from a root-owned clean clone (or copies only the manifest's plain files and diffs against the previous export)". If "clean clone" were pointed at `osmon`'s local repo rather than the remote, root would still invoke git against an `osmon`-writable repository.
- **Fix:** Add "(from the remote, never from `osmon`'s local repo)" or settle in the `gs-run` spec that plain-file copy uses `O_NOFOLLOW`.

#### 5. `nit` — Section 5.6 (Singular "The token" vs. Plan E step 9c)
- **What is wrong:** [06_plan_E_amdserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/06_plan_E_amdserver.md#L211-L220) step 9c creates both the tunnel token and per-user service tokens in the Cloudflare dashboard; Section 5.6 refers to "The token" (singular).
- **Fix:** Change to "the token(s)" or note that the tunnel token goes to AMDServer via `gs-run cf-token` while service tokens follow 9c.

---

### Answers to Section 11 Questions & Factual Check

1. **Are round 2's findings closed (section 10, round 2)?**
   - **Yes — all Round 2 findings are closed** (Gemini 1–8 and Security Architect F1–F10, N1–N3), with one follow-on defect introduced while closing Gemini 2.1–2.2 / Sec F2: non-root `gs-run` cannot write into a `root:root 0755` `/var/log/gs-run/` directory (Finding 1).
2. **Is the `gs-cf` account (5.6) a sound way to keep the browser out of `osmonadmin` and get the token to the console without typing?**
   - **Yes, architecturally sound.** Keeping the Cloudflare browser in a dedicated non-`wheel`, no-`sudo`, no-SSH-key, no-agent account keeps browser risk out of both `osmonadmin` and `osmon` while avoiding hand-typing tokens at the console. Tightening the drop-directory permissions, `O_NOFOLLOW`/format validation in `gs-run cf-token`, `gs-cf` logout + Titan unplug discipline, `gs-cf`'s outbound block to AMDServer, and SDDM PAM scoping (Findings 2–3) makes it clean to build.
3. **Anything the changes broke?**
   - Two concrete operational breakages: (a) `/var/log/gs-run/` (`root-owned, 0755`) blocks non-root `gs-run <name>` from writing logs (Finding 1); (b) a `0750` `gs-cf:osmonadmin` drop folder would block non-root `gs-run cf-token` from deleting the drop file, and unscoped `pam_u2f` in `/etc/pam.d/sddm` would risk locking `osmon` out of SDDM (Findings 2–3).
4. **Factual accuracy against context documents:**
   - Checked against [06_plan_E_amdserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/06_plan_E_amdserver.md), [09_plan_E8_controls_v0.1.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/09_plan_E8_controls_v0.1.md), [nobility_seed.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/nobility_seed.md), [05_plan_D_dev_only_aiserver.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/05_plan_D_dev_only_aiserver.md), [10_plan_B1a_titan_admin_key.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/10_plan_B1a_titan_admin_key.md), and [11_plan_E_rev_admin_seat.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/11_plan_E_rev_admin_seat.md). No factual contradictions found; Section 9's change table accurately maps every affected document.

---

LGTM with changes
