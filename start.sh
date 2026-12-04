#!/usr/bin/env bash
set -euo pipefail

mkdir -p /var/data/uploads
ln -sfn /var/data/uploads static/images/uploads

exec gunicorn app:app \
  --bind "0.0.0.0:${PORT:-8000}" \
  --workers 2 \
  --threads 4 \
  --timeout 120 \
  --preload
