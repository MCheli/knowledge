#!/bin/sh
set -e

VAULT="${KNOWLEDGE_VAULT_PATH:-/vault}"
DATA="${KNOWLEDGE_DATA_DIR:-/data}"

if [ ! -w "$DATA" ]; then
  echo "[entrypoint] data dir $DATA is not writable by uid $(id -u); the SQLite index lives there"
  exit 1
fi

# The public demo rebuilds its generated vault (and forgets every visitor's edit) on each start;
# the nightly restart is its reset. It refuses to run unless the settings are demo-only.
case "$KNOWLEDGE_DEMO_MODE" in
  1|true|TRUE|True|yes)
    echo "[entrypoint] demo mode: rebuilding the demo vault in $VAULT"
    python -m app.services.demo_seed --reset
    ;;
esac

if [ ! -d "$VAULT" ]; then
  echo "[entrypoint] vault path $VAULT does not exist; mount the notes vault there (read-only)"
  exit 1
fi

echo "[entrypoint] vault: $VAULT ($(find "$VAULT" -name '*.md' -not -path '*/.*' | wc -l) markdown files)"
echo "[entrypoint] starting app: $*"
exec "$@"
