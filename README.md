# Semer ou attendre ?

Conseil de semis du jour pour le maïs et le riz pluvial, à Bouaké et à Korhogo, tiré du mémoire de
master de Kouassi Moiyé Othniel Josué (UVCI, 2025-2026). Le modèle est la forêt aléatoire de l'essai
final du mémoire, figée telle quelle : pluie tombée, état du sol et pluie annoncée par GFS donnent
la probabilité que le jour soit favorable au semis. Le site montre aussi les saisons 2021-2025,
où le conseil du matin est comparé à ce qui s'est passé un mois plus tard.

Code et données du mémoire : https://github.com/moiyeuvci/calendrier-cultural-dynamique-ci

## Organisation

| Dossier | Contenu |
|---|---|
| `site/` | page statique (HTML, CSS, JavaScript), forêt aléatoire exportée et saisons 2021-2025 dans `site/donnees/` |
| `pipeline/mise_a_jour.py` | calcul du conseil du jour, écrit `site/donnees/aujourdhui.json` |
| `pipeline/calcul.py`, `sources.py`, `grib2.py` | variables du modèle, téléchargement des sources, lecture des fichiers GFS |
| `pipeline/parametres.json` | paramètres figés (seuils, saisons, climatologies, bilan hydrique) |
| `pipeline/exporter.py` | export de la forêt aléatoire et des saisons depuis le dépôt du mémoire |
| `pipeline/controles/` | contrôles : variables, forêt aléatoire en Python et en JavaScript, sources de remplacement 2026 |
| `Dockerfile`, `docker-compose.yml`, `docker/` | mise en ligne : site nginx et mise à jour planifiée (voir plus bas) |

## Mise à jour quotidienne

```
python3 -m venv .venv && .venv/bin/pip install -r pipeline/requirements.txt && mkdir -p pipeline/cache
.venv/bin/python pipeline/mise_a_jour.py
```

La pluie TAMSAT de la veille paraît d'habitude vers 10 h UTC. Le script ne refait rien si le jour est
déjà calculé, et garde le dernier conseil valide si une source manque. Ligne de cron (serveur en
UTC, heure d'Abidjan) :

```
0 11,14,18 * * * cd /chemin/culture-calendar && .venv/bin/python pipeline/mise_a_jour.py >> pipeline/cache/mise_a_jour.log 2>&1
```

Rejeu de test d'une date passée : `.venv/bin/python pipeline/mise_a_jour.py --date 2026-04-15`,
puis ouvrir `site/index.html?essai`.

Le conseil du jour utilise des sources de remplacement, disponibles le matin même mais non validées
dans le mémoire : TAMSAT v3.2 pour la pluie tombée, Open-Meteo (modèle ECMWF IFS) pour le sol, les
températures et l'évaporation. La pluie annoncée vient des fichiers GFS de la NOAA, traités comme
pour l'apprentissage. Hors des saisons de semis du mémoire, aucune probabilité n'est calculée.

## Mise en ligne avec Docker

| Service | Contenu |
|---|---|
| `web` | nginx sans root, sert `site/` ; fichiers du jour lus dans le volume `jour`, jamais mis en cache |
| `mise-a-jour` | Python et supercronic : un calcul au démarrage, puis à 11 h, 14 h et 18 h UTC (`docker/crontab`) |

```
docker compose up -d --build                                            # lancer, ou relancer après un git pull
docker compose logs -f mise-a-jour                                      # voir les journaux
docker compose exec mise-a-jour python pipeline/mise_a_jour.py --force  # forcer le calcul du jour
```

Le site écoute sur `127.0.0.1:8090` (variable `PORT_WEB` dans un fichier `.env` pour changer). Le
reverse proxy du serveur renvoie `culture-calendar.jk-labs.tech` vers cette adresse et gère le HTTPS.
Le cache des sources reste dans le volume `cache` entre deux redémarrages.
