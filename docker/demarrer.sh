#!/bin/sh
# Un premier calcul au démarrage (conteneur neuf), puis le planning de docker/crontab.
python /app/pipeline/mise_a_jour.py || echo "Mise à jour initiale sans nouveau conseil (code $?)"
exec supercronic /app/crontab
