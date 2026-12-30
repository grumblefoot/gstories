# D6 Security Review — Watcher Increment W2 (Round 1, Hermes)

*(Note: `hermes-goldfish` session `local-4a72cf0288f10a00a0a3f05c108809a1b18a40f41604e869e9e961e30cc62381`
emitted this report on stdout with exit 1; saved verbatim below. Elephant verification: B1 below is
false — `nobility/watcher/w2/gs-watch-pull` already sends the fixed literal `"status"` via
`build_ssh_argv`, never `gsmon-status --json --required`. All real findings `S1`–`S5` and notes
`N1`–`N3`, `N5`, `N6` are folded into Round 2.)*

---

W2 Round 1 security review — findings (report in chat; no repo files created).

Verification performed: read all named files in full (installer, puller, liveness, schema, 4 unit files, NOTES, test suite, security-architect brief), plus W1 `gsmon-status` argv/payload paths and SPEC W-R rules for cross-checking. Syntax compiled clean on read. I could NOT execute pytest in this cell (no execution tool available) — the suite was reviewed statically only; recommend owner run `PYTHONDONTWRITEBYTECODE=1 python3 -m pytest nobility/watcher/tests/test_w2.py -p no:cacheprovider -q` before deploy.

BLOCKING

B1. Remote pull contract is broken against W1 as written (gs-watch-pull.py:232-252 build_ssh_argv vs w1/gsmon-status main() at line 1618). W1 `gsmon-status` takes no arguments and writes only to `/var/lib/gsmon/status.json` — it prints nothing to stdout. The puller's remote argv `/usr/local/lib/gsmon/gsmon-status --json --required required_units=<u>...` therefore yields empty stdout with rc=0 → every live pull fails `ssh_failed/empty_output`. Worse, ssh concatenates remote argv into a shell string unquoted: any future config-supplied `required_units` string containing spaces/`;` is command injection on AMDServer as gsmon. Fix both: make the remote command a fixed literal (or `cat` the pinned file per W-R contract), and pattern-validate required_units (UNIT_NAME_RE) in load_config. The `--json/--required`/`required_units=` args are dead even today — W1 ignores argv — so tests pass only because the fake ssh ignores them.

SHOULD-FIX

S1. gs-watch-pull build_ssh_argv lacks `-F /dev/null`. System ssh_config (or gs-watch-writable state, if ever relaxed) could inject ProxyCommand/extra options into the puller. Low privilege impact today (STATE_ROOT 0750 root-owned blocks ~/.ssh creation) but cheap hardening, and -p 22 is passed positionally after options, fine.
S2. `ssh_timeout_s` config bounds 1..30 vs SPEC's fixed 20 s hard budget (W-R8). Spec deviation; also systemd TimeoutStartSec=60s still backstops, but a 30 s config value plus drain slack erodes the "20s" guarantee the tests assert.
S3. Liveness silence on fresh install / pull-never-ran: `check_pull_missed` returns None when pull_state.json lacks both `last_accepted_pull_at` and `first_started_at` (gs-watch-pull.py:365-379; liveness:47-63). If the pull timer is stopped/disabled before the first pull execution, liveness logs `liveness_ok` forever — a gap in the "kill pull timer → pull_missed in 60 min" property. Installer should seed pull_state.json with `first_started_at`, or liveness should track its own first-seen time.
S4. w2_install.sh cfg_tmp/kh_tmp use fixed PID-suffixed names without unlinking stale files first; a leftover `.config.json.tmp.<pid>` from a crashed apply makes O_EXCL fail → ERR trap → full rollback of a re-apply (violates the project atomic-write contract's "unlink stale fixed-name tmp" rule).
S5. W2 test suite never asserts the ssh argv hardening flags (BatchMode/IdentitiesOnly/StrictHostKeyChecking/ControlPath=none/etc.), the oversize boundary at exactly 16384 accepted, non-zero-ssh-rc/`ssh_failed` path, empty-output path, or load_config negative cases — the exact attack surface B1 sits in. Add these.

NITS

N1. `loads_strict_json` returns `status_schema_invalid` for NaN/Infinity even on the config path (should be `config_invalid`) — cosmetic code drift only; no remote text ever reaches logs (verified: ValidationError carries fixed strings; remote stderr is DEVNULL; uncaught OSErrors produce local-only tracebacks).
N2. Freshness uses `int()` truncation, so 900.9 s old passes the "≤900" rule; sub-second, harmless.
N3. Pre-W4 validator accepts any hashes.categories subset containing `p_egress_live`; SPEC says "only p_egress_live" before W4 — slightly more permissive than spec (intentional flexibility? document it).
N4. Liveness returns exit 1 when missed → systemd marks the oneshot "failed" every 10 min; fine for W2 journal-only alerting, but W3 should not gate on unit state.
N5. Installer `do_check`'s `getent passwd | cut` under `pipefail` exits the whole check mid-way if the user is missing (fails loudly, just uncleanly).
N6. Rollback intentionally preserves user/group and dirs (not documented in NOTES §3 — add one line).
