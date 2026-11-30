#!/bin/sh
set -eu

# Seed an empty Docker volume from the existing project database once.
# The source folder is mounted read-only and is never changed by this copy.
if [ ! -f /app/instance/inventory.db ] && [ -f /initial-data/inventory.db ]; then
    cp -p /initial-data/inventory.db /app/instance/inventory.db
fi

exec python app.py
