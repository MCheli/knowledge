#!/bin/sh
set -e

VAULT="${KNOWLEDGE_VAULT_PATH:-/vault}"
DATA="${KNOWLEDGE_DATA_DIR:-/data}"

if [ ! -d "$VAULT" ]; then
  echo "[entrypoint] vault path $VAULT does not exist; mount the notes vault there (read-only)"
  exit 1
fi
if [ ! -w "$DATA" ]; then
  echo "[entrypoint] data dir $DATA is not writable by uid $(id -u); the SQLite index lives there"
  exit 1
fi

echo "[entrypoint] vault: $VAULT ($(find "$VAULT" -name '*.md' -not -path '*/.*' | wc -l) markdown files)"
echo "[entrypoint] starting app: $*"
exec "$@"
