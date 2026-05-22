#!/bin/bash
git pull origin main

export DJANGO_READ_DOT_ENV_FILE=True
source /home/ubuntu/apps/praccel-backend-new/.env

source virtualenvs/praccel_env/bin/activate
python -m pip install --upgrade pip
pip3 install -r requirements/production.txt
python3 manage.py migrate --settings=${DJANGO_SETTINGS_MODULE}
python3 manage.py collectstatic --settings=${DJANGO_SETTINGS_MODULE}
deactivate

sudo systemctl restart nginx
sudo systemctl restart gunicorn
