# SillyTavern 1.20.2 container image for Bailey (Plan E7b step G2, B0).
# Built on aiserver only (E-D8) from the SHA-256-verified staged release archive
# SillyTavern-1.20.2-built-node26.tar.gz (includes SPM-Chat-ID from SPM v0.6.0).
# Base image: docker.io/library/node:26-slim (Node v26.15.1), pinned by digest.
FROM docker.io/library/node@sha256:a266399daba0040fc86e4be2b4f076df939265fe7f924814e71542bba94f9c9c

WORKDIR /app

ENV NODE_ENV=production \
    NO_PROXY=127.0.0.1,localhost,::1 \
    no_proxy=127.0.0.1,localhost,::1

# Dedicated unprivileged user (UID/GID 10002). Code in /app stays owned by root:root
# (read-only at runtime with ReadOnly=true); only /var/lib/st/data is writable via volume.
RUN groupadd --gid 10002 st \
    && useradd --uid 10002 --gid st --home-dir /app --no-create-home --shell /usr/sbin/nologin st \
    && rm -rf /usr/local/bin/npm /usr/local/bin/npx /usr/local/bin/corepack \
              /usr/local/lib/node_modules/npm /usr/local/lib/node_modules/corepack \
              /opt/yarn*

# Build context is the extracted `build/` directory from SillyTavern-1.20.2-built-node26.tar.gz.
COPY --chown=root:root . /app

# Pre-create /var/lib/st/data owned 10002:10002 so Podman's initial named-volume copy
# preserves ownership, and pre-seed _errors/ and _css/ so migratePublicOverrides()
# never tries to mutate read-only /app/public/.
RUN chmod -R a+rX,go-w,a-s /app \
    && install -d -o 10002 -g 10002 -m 0750 /var/lib/st/data /var/lib/st/data/_errors /var/lib/st/data/_css \
    && install -o 10002 -g 10002 -m 0644 /app/default/content/errors/*.html /var/lib/st/data/_errors/ \
    && install -o 10002 -g 10002 -m 0644 /app/default/content/user.css /var/lib/st/data/_css/user.css \
    && rm -rf /app/data /app/backups

USER 10002:10002

ENTRYPOINT ["node", "server.js"]

