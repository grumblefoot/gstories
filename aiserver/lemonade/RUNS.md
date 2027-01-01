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

## 2027-01-01 09:12: user step (royal chat, as osmon; owner go)

- First run: moved `~/.cache/lemonade/config.json` (11.5.2's default) to
  `config.json.pre-upstream-20261231`; engines find all libraries; health reports 2026.48.3, no
  model loaded; listens on `127.0.0.1:13305` and `127.0.0.1:9000` only; journal shows `Host:
  127.0.0.1`, so `~/.config/lemonade/config.json` is read again. Two checks failed, falsely: the
  check looked for `user.<name>` IDs, but 2026.48.3 lists user models by bare name (labelled
  `custom`). Checked by hand: all 5 names in `user_models.json` listed and downloaded, including
  `Gemma4-26B-A4B-QAT-Uncensored-Balanced-MTP-GGUF`, which is the name SPM uses.
- Check fixed (reads the names from `user_models.json`, accepts either form). Re-run: all checks
  pass, exit 0; lemond stopped after; gufo-flash stayed up throughout; no model loaded at any point.
- Unchanged from before 12-29 (seen in the 12-22 journal): the LAN discovery broadcast (playbook
  open item: `"broadcast": false`) and two harmless bind warnings (IPv6 for 127.0.0.1, lws
  bind-to-device).
- Lemonade on aiserver is back to its 12-01 state. Next: the playbook update, then SPM's second
  live run through Lemonade under a Gufo pause.

## 2027-01-01 09:16: SPM second live run through Lemonade (Gufo pause), and an FLM finding

- 3 passed, 1 skipped (record in `castle/spm/ANSWERS.md`). HauhauCS Gemma 4 loaded by bare name, MTP
  draft acceptance 0.59–0.94; Gufo back at 09:19:30.
- Skipped embeddings: `embed-gemma-300m-FLM` returns 404, "The FLM backend is not ready: Backend
  update is required before use". Cause: on 2026-12-31 11:11 Fedora's 11.5.2 installed its own FLM
  into `~/.cache/lemonade/bin/flm/npu/` (`version.txt` v0.9.46, binaries dated 2026-07-28),
  replacing v1.0.13. The other backends are unchanged (llama.cpp b12233 12-01, kokoro b21, sd-cpp
  master-957, whisper v1.8.4, openmoss v0.3.0). `lemonade backends` shows
  `flm npu update_required`. Fix (user level, owner's go): `lemonade backends install flm:npu`.
- Fixed 2027-01-01 (owner's go): `lemonade backends install flm:npu` downloaded
  `fastflowlm_1.0.13_linux.tar.gz`; `lemonade backends` shows `flm npu installed v1.0.13`. Probe
  embedding 768 dims; SPM `test_live_lemonade_embed_gemma_768_dims` passed (Gufo stayed up).
  Lemonade and spm-postgres stopped after.
