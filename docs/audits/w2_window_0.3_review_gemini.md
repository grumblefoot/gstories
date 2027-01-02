`LGTM with changes`

All five brief checks pass on the core retry mechanics: Section 2 and part B match W2.1's [w2_install.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh) and [W2_NOTES.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/W2_NOTES.md); nothing in `do_check` will falsely fail before part C (both `ALERT: ssh_failed reason=nonzero_exit` for pull and `ALERT: pull_missed` for liveness are accepted); and the retry is safe over the first try's rollback state (`snapshot_w2_files`/`restore_snapshot` preserve the pre-W2.1 `code_*.absent` tags in `/root/w2-backup/initial/`, add `sbin_*.absent`, overwrite `last-apply/`, and reuse the kept `gs-watch` account, key, and data directory cleanly).

### Blocking

None.

### Should-fix

1. **Part D does not run `ausearch` on aiserver after the first live pull** — [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L123-L141).
   D's rollback rule triggers on "any SELinux denial on AMDServer **or aiserver**", and D is the first time `gs-watch-pull` actually succeeds and exercises its write/history/pruning path on aiserver (B2 stopped at SSH auth). Yet D only checks `ausearch` on AMDServer. Also, `ausearch -ts today <C start>` without `LC_ALL=C` can fail on non-C `LC_TIME` locales (unlike `w2_install.sh`, which forces `LC_ALL=C`).
   - **Smallest fix:** In D on aiserver, capture `T=$(LC_ALL=C date +%H:%M:%S)` before starting the two units and add `sudo LC_ALL=C ausearch --input-logs -m avc,user_avc -ts today "$T"` (expect `<no matches>`). Prefix AMDServer's `ausearch` in D with `LC_ALL=C` as well.

2. **Part D's `journalctl -n 3` / `-n 5` is too tight after W2.1 added `SELINUX_DOMAIN=`** — [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L125-L130).
   Each W2.1 oneshot run now emits `Starting …`, `SELINUX_DOMAIN=unconfined_service_t`, `EVENT=…`, `Deactivated successfully.`, `Finished …` (and optionally `Consumed … CPU time.`). `-n 3` on `gs-watch-liveness.service` can cut off `EVENT=liveness_ok`, and `-n 5` on `gs-watch-pull.service` can miss `SELINUX_DOMAIN=` or a preceding `ALERT:`.
   - **Smallest fix:** Capture `T=$(date +%s)` before starting the units and query `--since "@$T"` (or widen both to `-n 8`).

### Notes

1. **Kept `pull_state.json` from the first try** — [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L194-L202), [w2_install.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh#L688-L690).
   If the first try's `apply` seeded `/var/lib/gs-watch/data/pull_state.json` more than 60 minutes before the retry, `apply` keeps it and `gs-watch-liveness.service` will log `ALERT: pull_missed` until D's pull succeeds. `do_check` still passes (`check_journal_lines` allows `pull_missed`), and D runs pull before liveness, so nothing breaks; worth noting in section 10/B2 so it doesn't surprise the operator.
2. **B2 output wording precision** — [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L88-L93), [w2_install.sh](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh#L328-L331) & [L872-L895](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/w2/w2_install.sh#L872-L895).
   `check` specifically expects `ALERT: ssh_failed reason=nonzero_exit` (not any reason other than `spawn_error`), and checks `auditd` silently (printing only `OK: 0 SELinux denials since check started (...)` when active and clean).
3. **Rollback verification & `/tmp/w2_1/` cleanup** — [18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L94-L95) & [L157-L162](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L157-L162).
   In section 5's "Then check", also checking `! test -e /usr/local/sbin/gs-watch-pull -o -e /usr/local/sbin/gs-watch-liveness` confirms W2.1's `sbin` binaries were removed (and catches accidental use of the old `/root/run/w2/w2_install.sh rollback`). Also mention removing `/tmp/w2_1/` on rollback (B3 / section 5), as E2 does on success.
4. **Minor editorial** — Section 1 table lists `P5` before `P4` ([18_plan_E8_W2_window.md](file:///home/osmon/Desktop/Experiments/gstories/docs/plans/drafts/18_plan_E8_W2_window.md#L22-L23)); [W2_NOTES.md](file:///home/osmon/Desktop/Experiments/gstories/nobility/watcher/W2_NOTES.md#L48-L69) still references `/root/run/w2/` rather than `/root/run/w2_1/`.
