# Plan E step 7a — SPM & SillyTavern install notes (F2 hand-off)

Records every gap in SPM's and the SillyTavern extension's install instructions encountered during
the clean offline build on AMDServer, for hand-off to the SPM repo (plan E7a follow-up F2).

## P0 (Staging on aiserver)

1. **`requirements.lock` targets Python 3.13 (`python:3.13-slim`), not Python 3.14.**
   - *Docs said:* `requirements.txt` notes Python 3.13 and 3.14 are tested, while `requirements.lock`
     is built for `python:3.13-slim`.
   - *What was needed:* On Fedora 45 (`python3.14`, with system `python3` at 3.15.2), `requirements.lock`
     could not be used directly for an offline `--require-hashes` install. Generated a fresh
     `requirements-py314.lock` with `uv pip compile --python-version 3.14 --python-platform x86_64-manylinux_2_28 --generate-hashes`
     from `requirements.txt` and downloaded all 24 `cp314` / `cp310-abi3` / `py3-none-any` wheels
     using `python3.14 -m pip download --platform manylinux_2_28_x86_64 --platform manylinux_2_17_x86_64 --platform manylinux2014_x86_64 --implementation cp --only-binary=:all: --require-hashes`.
   - *Fix / F2 item:* Provide or document a per-Python-version hashed lock / offline wheel staging
     path for bare-metal installs on newer distros (Python 3.14).

2. **`SPM-Chat-ID` extension offline / multi-user install path.**
   - *Docs said:* `docs/st_extension_setup.md` Method A uses SillyTavern's in-app installer
     (`git clone`, which fails offline and requires a public repo); Method B copies
     `st_extension/SPM-Chat-ID/` into `<SillyTavern>/data/<user-handle>/extensions/SPM-Chat-ID/`
     per user.
   - *What was needed:* For an offline multi-user install where user extension directories are
     read-only, staged `st_extension/SPM-Chat-ID/` into SillyTavern's
     `public/scripts/extensions/third-party/SPM-Chat-ID/` from the pinned SPM commit (to be
     verified in P4, or copied per-user by the account setup script).
   - *Fix / F2 item:* Document offline multi-user extension placement.
