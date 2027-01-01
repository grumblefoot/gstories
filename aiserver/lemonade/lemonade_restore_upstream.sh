#!/usr/bin/env bash
# lemonade_restore_upstream.sh: aiserver root step (root route; never calls sudo).
#
# Why: on 2026-12-29 the Fedora 45 upgrade replaced the upstream Lemonade RPM (v2026.48.3) with
# Fedora's own lemonade-server 11.5.2, which reads ~/.cache/lemonade/ and so misses the user models
# in ~/.config/lemonade/. Fedora 45 also moved to OpenSSL 4, so Lemonade's downloaded engines
# (llama.cpp Vulkan, kokoro) can't find libssl.so.3. Diagnosis: castle/spm/HANDOFF.md, 2026-12-31.
#
# apply (default):
#   1. refuses to run unless root, lemond is stopped, and lemonade-server is 11.5.2-1.fc45 or
#      already 2026.48.3-1;
#   2. copies the upstream RPM from osmon's Downloads into a root-only folder and checks the COPY's
#      sha256 and size (GitHub release digest), then installs the copy;
#   3. installs openssl3-libs from Fedora's signed repo (side by side with OpenSSL 4);
#   4. writes /etc/dnf/libdnf5.conf.d/90-lemonade-pin.conf (excludepkgs=lemonade-server), only
#      after the install, so a later dnf upgrade or distro-sync can't swap Fedora's build back in;
#   5. checks the result.
# undo:
#   removes the pin, downgrades lemonade-server to Fedora's 11.5.2, removes openssl3-libs if
#   nothing needs it.
#
# Run (owner, as osmonadmin):
#   sudo install -D -m 0700 -o root -g root /tmp/lemonade_restore_upstream.sh /root/run/lemonade_restore_upstream.sh
#   sudo sha256sum /root/run/lemonade_restore_upstream.sh
#   sudo bash /root/run/lemonade_restore_upstream.sh            # or: ... undo
# Then paste back the output. The user-side step (aiserver/lemonade/lemonade_after_restore.sh)
# runs as osmon afterwards.
set -euo pipefail
umask 077

MODE="${1:-apply}"
SRC_RPM="/home/osmon/Downloads/lemonade-2026.48.3/lemonade-server-2026.48.3-fc44.x86_64.rpm"
RPM_SHA256="d0f46c6c5deb6af638ba1b883635fab6e42fad65ff0af675b00d90f9cb2c34e8"
RPM_SIZE=9222800
UP_EVR="2026.48.3-1"
FEDORA_EVR="11.5.2-1.fc45"
WORK="/root/run/lemonade-restore"
PIN="/etc/dnf/libdnf5.conf.d/90-lemonade-pin.conf"

die() { echo "[FAIL] $*" >&2; exit 1; }
ok()  { echo "[PASS] $*"; }
info(){ echo "[INFO] $*"; }

[ "$(id -u)" -eq 0 ] || die "run as root (sudo bash /root/run/lemonade_restore_upstream.sh)"
case "$MODE" in apply|undo) ;; *) die "usage: $0 [apply|undo]";; esac

install -d -m 0700 -o root -g root "$WORK"
LOG="$WORK/run-$MODE-$(date +%Y%m%d-%H%M%S).log"
exec > >(tee -a "$LOG") 2>&1
info "mode=$MODE log=$LOG"

installed_evr() { rpm -q --qf '%{VERSION}-%{RELEASE}' lemonade-server 2>/dev/null || echo none; }

# lemond must be stopped: the package swap replaces its binary and unit.
if pgrep -x lemond >/dev/null; then
    die "lemond is running; as osmon: systemctl --user stop lemond, then run this again"
fi
ok "lemond is not running"

CUR="$(installed_evr)"
info "lemonade-server installed: $CUR"
info "openssl3-libs installed: $(rpm -q openssl3-libs 2>/dev/null || echo none)"

if [ "$MODE" = apply ]; then
    case "$CUR" in
        "$FEDORA_EVR"|"$UP_EVR") ;;
        *) die "unexpected lemonade-server version $CUR (expected $FEDORA_EVR or $UP_EVR); stopping" ;;
    esac

    # Before state, for the record and for undo.
    { echo "# before apply $(date -Is)"; rpm -q lemonade-server openssl3-libs openssl-libs 2>&1 || true
      ls -la /etc/dnf/libdnf5.conf.d/ 2>&1 || true; } > "$WORK/before-apply.txt"

    # 1. Copy the RPM into root's folder, then check the copy (no swap window).
    RPM="$WORK/$(basename "$SRC_RPM")"
    [ -f "$SRC_RPM" ] && [ ! -L "$SRC_RPM" ] || die "missing or symlinked $SRC_RPM"
    # Bounded, timed read: a swapped-in FIFO or huge file can't hang the run or fill /root.
    rm -f "$RPM"
    timeout 60 head -c "$((RPM_SIZE + 1))" -- "$SRC_RPM" > "$RPM" || { rm -f "$RPM"; die "copy failed"; }
    chmod 0600 "$RPM"
    GOT_SHA="$(sha256sum "$RPM" | cut -d' ' -f1)"
    GOT_SIZE="$(stat -c %s "$RPM")"
    [ "$GOT_SHA" = "$RPM_SHA256" ] || { rm -f "$RPM"; die "sha256 mismatch on the copy: $GOT_SHA"; }
    [ "$GOT_SIZE" = "$RPM_SIZE" ] || { rm -f "$RPM"; die "size mismatch on the copy: $GOT_SIZE"; }
    ok "RPM copy matches the GitHub digest ($RPM_SHA256, $RPM_SIZE bytes)"
    [ "$(rpm -qp --qf '%{NAME} %{VERSION}-%{RELEASE}' "$RPM" 2>/dev/null)" = "lemonade-server $UP_EVR" ] \
        || die "RPM header is not lemonade-server $UP_EVR"

    # 2. OpenSSL 3 runtime from Fedora's signed repo.
    if rpm -q openssl3-libs.x86_64 >/dev/null 2>&1; then
        info "openssl3-libs.x86_64 already installed"
    else
        dnf -y install openssl3-libs.x86_64
    fi

    # 3. Upstream Lemonade (before the pin exists, so the exclude can't hide it).
    if [ "$CUR" = "$UP_EVR" ]; then
        info "lemonade-server $UP_EVR already installed"
    else
        [ ! -e "$PIN" ] || die "$PIN already exists before install; look before going on"
        dnf -y install "$RPM"
    fi

    # 4. Pin: hide Fedora's lemonade-server from dnf.
    install -d -m 0755 /etc/dnf/libdnf5.conf.d
    printf '%s\n' \
        '# Keep the upstream Lemonade RPM (GitHub lemonade-sdk/lemonade); Fedora ships an older' \
        '# lemonade-server that reads ~/.cache/lemonade. Written by lemonade_restore_upstream.sh.' \
        "# Upgrading to a newer upstream RPM: dnf install '--setopt=disable_excludes=*' <rpm>" \
        '[main]' \
        'excludepkgs=lemonade-server' > "$PIN.tmp"
    chmod 0644 "$PIN.tmp"
    mv -f "$PIN.tmp" "$PIN"
    ok "wrote $PIN"

    # 5. Checks.
    FAIL=0
    chk() { if eval "$2"; then ok "$1"; else echo "[FAIL] $1"; FAIL=1; fi; }
    chk "lemonade-server is $UP_EVR" '[ "$(installed_evr)" = "$UP_EVR" ]'
    chk "rpm -V lemonade-server is clean (config files may differ)" \
        '! rpm -V lemonade-server | grep -vE "^.{9}  c " | grep . >/dev/null'
    chk "/opt/bin/lemond present" '[ -x /opt/bin/lemond ]'
    chk "user unit points at the upstream unit" \
        '[ "$(readlink -f /usr/lib/systemd/user/lemond.service)" = /opt/lib/systemd/user/lemond.service ]'
    chk "openssl3-libs installed" 'rpm -q openssl3-libs.x86_64 >/dev/null'
    chk "libssl.so.3 and libcrypto.so.3 in the loader cache" \
        'ldconfig -p | grep -F "libssl.so.3 (libc6,x86-64)" >/dev/null && ldconfig -p | grep -F "libcrypto.so.3 (libc6,x86-64)" >/dev/null'
    chk "OpenSSL 4 still installed" 'rpm -q openssl-libs.x86_64 | grep "^openssl-libs-4\." >/dev/null'
    chk "Fedora's lemonade-server hidden by the pin" \
        '[ -z "$(dnf -q repoquery --available lemonade-server 2>/dev/null)" ]'
    chk "without the pin dnf would see Fedora's $FEDORA_EVR (the pin is what holds it)" \
        'dnf -q repoquery --available --setopt=disable_excludes="*" lemonade-server 2>/dev/null | grep "11\.5\.2" >/dev/null'
    rpm -q lemonade-server openssl3-libs openssl-libs
    [ "$FAIL" -eq 0 ] || die "some checks failed; undo with: sudo bash /root/run/lemonade_restore_upstream.sh undo"
    ok "apply done; next, as osmon: bash aiserver/lemonade/lemonade_after_restore.sh"
    exit 0
fi

# ---- undo ----
# Downgrade first; the pin goes only once Fedora's build is back (a failed downgrade keeps the pin).
# While the pin is in place Fedora's build is hidden, so the downgrade bypasses it for this one call.
if [ "$CUR" = "$UP_EVR" ]; then
    dnf -y downgrade '--setopt=disable_excludes=*' "lemonade-server-$FEDORA_EVR"
elif [ "$CUR" = none ]; then
    dnf -y install '--setopt=disable_excludes=*' "lemonade-server-$FEDORA_EVR"
else
    info "lemonade-server is $CUR; left as is"
fi
[ "$(installed_evr)" = "$FEDORA_EVR" ] || die "lemonade-server is $(installed_evr), not $FEDORA_EVR; pin left in place"
rm -f "$PIN"
ok "lemonade-server is $FEDORA_EVR; removed $PIN"

# openssl3-libs goes only if no installed package needs it (by name or by soname). Fail closed:
# if the query itself fails, keep it. Lemonade's downloaded engines under ~/.cache/lemonade/bin
# need it too but aren't packages; removing it breaks them again, as before apply.
if rpm -q openssl3-libs.x86_64 >/dev/null 2>&1; then
    if NEED="$(dnf -q repoquery --installed --whatrequires openssl3-libs)"; then
        NEED="$(printf '%s\n' "$NEED" | grep -v '^openssl3-libs' | grep . || true)"
        if [ -n "$NEED" ]; then
            info "openssl3-libs kept; needed by: $(echo $NEED)"
        else
            dnf -y remove openssl3-libs.x86_64
        fi
    else
        info "dependents query failed; openssl3-libs kept"
    fi
fi
rpm -q lemonade-server openssl3-libs 2>&1 || true
ok "undo done; as osmon, put back ~/.cache/lemonade/config.json from its .pre-upstream copy if wanted"
