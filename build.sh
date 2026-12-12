
#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
pip install -r requirements.txt

python manage.py collectstatic --no-input

python manage.py showmigrations
python manage.py migrate --no-input

python manage.py setup_gym
python manage.py bootstrap_admin
