web: gunicorn fresh_orange.wsgi:application --bind 0.0.0.0:$PORT --workers 2 --timeout 120
release: python scripts/restore_assets.py && python manage.py migrate --noinput && python manage.py ensure_superuser
