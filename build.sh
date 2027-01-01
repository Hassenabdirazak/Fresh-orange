#!/usr/bin/env bash
set -o errexit
set -o pipefail

pip install -r requirements.txt
python scripts/restore_assets.py
python manage.py collectstatic --noinput
python manage.py migrate --noinput
python manage.py ensure_superuser
