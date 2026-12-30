### Findings

#### 1. `should fix` — Section 5.6 (Drop-folder permissions break `osmonadmin` reading and deleting the drop file)
- **What is wrong:** [11_plan_E_rev_admin_seat.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/11_plan_E_rev_admin_seat.md#L179-L182) specifies that `gs-cf` writes a `0640` drop file into a **`root`-owned** folder, group `gs-cf`+`osmonadmin`, mode **sticky `1770`**, "so `gs-cf` can create and `osmonadmin` can delete." Two Linux permission rules break this for non-root `gs-run cf-token` (which runs as `osmonadmin` per section 4):
  1. **Sticky bit (`1770`) blocks `unlink()`:** On a `root`-owned sticky directory, only `root` (directory owner) or `gs-cf` (file owner) can delete a file owned by `gs-cf`. Non-root `osmonadmin` will fail with `EPERM` when deleting the drop file.
  2. **Missing setgid (`2000`) breaks `0640` read:** Without setgid on the directory (or an explicit `chgrp` in the handoff script), a `0640` file created by `gs-cf` inherits `gs-cf`'s primary group rather than the shared `gs-cf`+`osmonadmin` group, so `osmonadmin` will get `EACCES` reading it.
- **Fix:** Either make the drop folder `osmonadmin:<shared-group>` mode `3770` (sticky + setgid: `osmonadmin` as directory owner can unlink `gs-cf`'s file, setgid ensures `0640` files inherit `<shared-group>` so `osmonadmin` can read them, and `gs-cf` cannot unlink anything owned by `osmonadmin`), or `root:<shared-group>` mode `2770` (setgid, non-sticky, since `osmonadmin` never creates files in that folder).

#### 2. `nit` — Section 5.6 (Per-user service token format vs. tunnel token JSON decode)
- **What is wrong:** [11_plan_E_rev_admin_seat.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/11_plan_E_rev_admin_seat.md#L192) says "The per-user service tokens of plan E step 9c follow the same handoff and checks." Cloudflare Access service tokens are opaque `CF-Access-Client-Id` / `CF-Access-Client-Secret` strings, not base64-encoded JSON containing an account tag and tunnel ID.
- **Fix:** Clarify that service tokens use the same drop-folder handoff and file/charset checks (without the tunnel token's base64-JSON account-tag decode), with exact format checks settled in the `gs-run cf-token` spec.

---

### Answers to Section 11 Questions

1. **Are round 3's findings closed (section 10, round 3)?**
   - **Sec G1 (`/dev/uinput` injection, blocker):** Closed. Masked via empty `/etc/udev/rules.d/40-kdeconnect-uinput.rules` **now** (with `ptrace_scope=1`), verified after reboot with `getfacl /dev/uinput`, checked in 5.1, watched (both udev rule folders + `/dev/uinput` ACL) in 5.9, and paired with `loginctl terminate-user osmonadmin`.
   - **Sec G2 / Gemini 2 (token handoff, outbound wall, `gs-cf` Titan discipline):** Substantively closed (stdin script, `O_NOFOLLOW`/regular/owner/nlink/size/charset checks, base64-JSON account-tag pin + tunnel ID display, `gs-cf` logout + Titan unplug, default-deny outbound wall covering `gs-cf`), **except** for the drop-folder `root` + `1770` permission breakage noted in Finding 1.
   - **Sec G3 / Gemini 1 (`/var/log/gs-run/` permissions):** Closed. `root:osmonadmin 1775` (files `0644`) lets both `sudo gs-run` and non-root `gs-run` write logs, prevents `osmonadmin` from deleting `root`-owned logs, and keeps `osmon` read-only.
   - **Sec G4 / Gemini 4 (export binding):** Closed. Plain-copy option dropped; root clean clone fetched from private remote or verified `git bundle` (never `osmon`'s local repo); bound to full git commit hash (not jj change ID) plus per-file SHA-256 against the reviewer's output.
   - **Sec G5 / Gemini 3 (SDDM PAM scoping & `gs-cf` hygiene):** Closed. `/etc/pam.d/sddm` scopes `pam_u2f` to `gs-cf` and refuses `osmonadmin` (`pam_succeed_if`); `gs-cf` has no linger and uses the system browser package.
   - **Sec G6 (diagnostics unit states):** Closed. Restricted to systemd's fixed state words for listed units only; no unit descriptions, process names, or file names.
   - **Gemini 5 (service tokens):** Closed (with minor format clarification in Finding 2).

2. **Anything the changes broke?**
   - Yes, one concrete operational breakage: making the `gs-cf` drop folder `root`-owned with sticky mode `1770` (and without setgid) prevents non-root `gs-run cf-token` (`osmonadmin`) from deleting (and, without setgid, reading) `gs-cf`'s `0640` drop file (Finding 1). Nothing else in the draft was broken by the Round 3 edits.

---

LGTM with changes
