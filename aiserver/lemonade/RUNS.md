# aiserver Lemonade restore: run record

## 2027-01-01 09:03: root step `apply` (owner, root route)

- Script: `/root/run/lemonade_restore_upstream.sh`, sha256 `4848ca23…e8247b73a` (commit `51740648`),
  owner hashed the copy.
- Result: the RPM copy matched the GitHub digest; `openssl3-libs 1:3.5.9-1.fc45` installed from
  Fedora `updates`; `lemonade-server` 11.5.2-1.fc45 replaced by 2026.48.3-1 (`@commandline`,
  unsigned, digest-checked); pin `/etc/dnf/libdnf5.conf.d/90-lemonade-pin.conf` written. 9 of 10
  checks passed.
- One check reported `[FAIL]`, falsely: "libssl.so.3 and libcrypto.so.3 in the loader cache". Cause: a
  bug in the check: `ldconfig -p | grep -q …` under `set -o pipefail`. `grep -q` exits at the first
  match, `ldconfig` dies of SIGPIPE (141), and pipefail fails the pipeline. Reproduced as osmon
  (old form rc `141 0`, fixed form passes). The system state was right: `ldconfig -p` lists both
  libraries in `/lib64`, and `ldd` of the cached llama-server (b12233) and kokoro (b21) shows no
  missing libraries. No undo.
- Same pattern on the `rpm -V` check was fail-open (a modified file would have passed); it passed
  honestly this run (as osmon, `rpm -V` prints nothing outside config files). All four pipeline
  `grep -q` uses replaced by `grep … >/dev/null` in the committed script (not re-run; not needed).
- Missed by three Hermes rounds and by the royal chat: lesson for the seed (pipefail + `grep -q`).
