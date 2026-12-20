# Démo « Semer ou attendre ? » : deux images construites depuis ce fichier.
#   web         : nginx (sans root) qui sert site/ ; fichiers du jour lus dans /srv/jour
#   mise-a-jour : Python + supercronic, calcule le conseil à 11, 14 et 18 h UTC dans /srv/jour

FROM nginxinc/nginx-unprivileged:1.30-alpine-slim AS web
USER root
RUN mkdir -p /srv/jour && chown 10001:10001 /srv/jour
USER nginx
COPY docker/nginx.conf /etc/nginx/conf.d/default.conf
COPY site/ /usr/share/nginx/html/
EXPOSE 8080
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD wget -q -O /dev/null http://127.0.0.1:8080/ || exit 1


FROM python:3.13-slim AS mise-a-jour
ARG TARGETARCH
ARG SUPERCRONIC_VERSION=v0.2.52
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    TZ=UTC \
    DOSSIER_JOUR=/srv/jour

# supercronic : cron pour conteneur, journaux sur la sortie standard (somme SHA1 de la version)
ADD https://github.com/aptible/supercronic/releases/download/${SUPERCRONIC_VERSION}/supercronic-linux-${TARGETARCH} /usr/local/bin/supercronic
RUN case "${TARGETARCH}" in \
      amd64) somme=ceb24d8f00dd413eae87e7ff0b3b10d065acbf98 ;; \
      arm64) somme=142ec4bf0bbea1aef833ff03a2e720734d3e6d3f ;; \
      *) echo "architecture non prévue : ${TARGETARCH}" && exit 1 ;; \
    esac \
 && echo "${somme}  /usr/local/bin/supercronic" | sha1sum -c - \
 && chmod 755 /usr/local/bin/supercronic

WORKDIR /app
COPY pipeline/requirements.txt pipeline/
COPY docker/versions.txt docker/
RUN pip install -r pipeline/requirements.txt -c docker/versions.txt

COPY pipeline/calcul.py pipeline/sources.py pipeline/grib2.py pipeline/mise_a_jour.py pipeline/parametres.json pipeline/
COPY site/donnees/foret.js site/donnees/
COPY docker/crontab docker/demarrer.sh ./
RUN useradd --uid 10001 --no-create-home --home-dir /app app \
 && mkdir -p pipeline/cache /srv/jour \
 && chown app:app pipeline/cache /srv/jour \
 && chmod 755 demarrer.sh
USER app
CMD ["./demarrer.sh"]
