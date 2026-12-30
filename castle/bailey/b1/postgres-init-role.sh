#!/usr/bin/env bash
# Copied verbatim from SovereignPersistanceMesh tag v0.6.0 (Q2):
#   Source commit: 6586fa94735f3649463eb731d346b53d6728919e
#   Source path:   config/postgres-init-role.sh
#   Upstream blob SHA-256: 27c3f32ffe3eb098246d43117a1a969a744815f6457ae9bad14bf5aff0381e94
# Installed at /usr/local/share/bailey/postgres-init-role.sh (root:root 0755, container_ro_file_t).
#
# Plan C items 17, 30, 49 & rev 8: bootstrap a least-privilege non-superuser role for SPM,
# install required extensions (vector, uuid-ossp) once as the admin superuser,
# and reject all post-init runtime logins (TCP and local socket) as the superuser in pg_hba.conf.
# Mounted read-only at /docker-entrypoint-initdb.d/01-spm-role.sh.
set -euo pipefail

ADMIN_ROLE="${POSTGRES_USER:-postgres}"
SPM_ROLE="${SPM_DB_USER:-spm_user}"
TARGET_DB="${POSTGRES_DB:-spm}"

if [ -n "${SPM_DB_PASSWORD_FILE:-}" ]; then
  if [ ! -r "$SPM_DB_PASSWORD_FILE" ]; then
    echo "ERROR: SPM_DB_PASSWORD_FILE ($SPM_DB_PASSWORD_FILE) is not readable" >&2
    exit 1
  fi
  SPM_DB_PASSWORD="$(tr -d '\r\n' < "$SPM_DB_PASSWORD_FILE")"
  export SPM_DB_PASSWORD
fi

if [ -z "${SPM_DB_PASSWORD:-}" ]; then
  echo "ERROR: SPM_DB_PASSWORD (or SPM_DB_PASSWORD_FILE) must be set" >&2
  exit 1
fi

if [ "$SPM_ROLE" = "$ADMIN_ROLE" ]; then
  echo "ERROR: SPM_DB_USER ($SPM_ROLE) must not equal the admin role ($ADMIN_ROLE)" >&2
  exit 1
fi

# Pass SPM_DB_PASSWORD via environment + psql \getenv (never on psql's command line).
psql -v ON_ERROR_STOP=1 --username "$ADMIN_ROLE" --dbname "$TARGET_DB" \
  -v spm_role="$SPM_ROLE" -v target_db="$TARGET_DB" <<'EOSQL'
\getenv spm_pw SPM_DB_PASSWORD
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

SELECT format(
  'CREATE ROLE %I LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT PASSWORD %L',
  :'spm_role', :'spm_pw'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :'spm_role')
\gexec

SELECT format('ALTER DATABASE %I OWNER TO %I', :'target_db', :'spm_role')
\gexec
SELECT format('GRANT ALL ON SCHEMA public TO %I', :'spm_role')
\gexec
EOSQL

# Post-init hardening: reject all runtime logins (TCP and local Unix socket) as the
# admin superuser role. Normal SPM traffic and backups use non-superuser SPM_ROLE.
HBA="${PGDATA}/pg_hba.conf"
if [ ! -f "$HBA" ]; then
  echo "ERROR: expected pg_hba.conf missing at $HBA" >&2
  exit 1
fi
TMP_HBA="$(mktemp)"
{
  printf 'host all %s all reject\n' "$ADMIN_ROLE"
  printf 'local all %s reject\n' "$ADMIN_ROLE"
  cat "$HBA"
} > "$TMP_HBA"
cat "$TMP_HBA" > "$HBA"
rm -f "$TMP_HBA"

