# Contexte de build = racine du repo (pour inclure frontend/ ET backend/).

# Version de l'app (tag semver), calculée par la CI et passée en --build-arg.
# Bakée dans le front (__APP_VERSION__) ET le back (APP_VERSION) pour un affichage
# et un schéma d'API cohérents. Défaut de dev si build manuel sans arg.
ARG APP_VERSION=0.0.0-dev

# --- Étape 1 : build du SPA React (Vite) ---
FROM node:22-alpine AS frontend
ARG APP_VERSION
ENV APP_VERSION=$APP_VERSION
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# --- Étape 2 : runtime Django ---
FROM python:3.12-slim

ARG APP_VERSION
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_VERSION=$APP_VERSION \
    TZ=Europe/Paris

WORKDIR /app

# OCR local (repli d'identification gratuit, provider 'lwin') : binaire tesseract
# + pack français, appelé en sous-processus par le backend.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-fra \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Utilisateur non privilégié qui fait tourner l'app. Son uid/gid est réaligné au
# démarrage sur PUID/PGID (utilisateur du NAS) par docker-entrypoint.sh.
RUN groupadd --gid 1000 cavavin \
    && useradd --uid 1000 --gid cavavin --create-home --shell /usr/sbin/nologin cavavin

COPY backend/ ./

# SPA buildé servi par WhiteNoise (WHITENOISE_ROOT) ; l'index view renvoie spa/index.html.
COPY --from=frontend /frontend/dist ./spa

# Statiques (admin, Swagger, DRF) collectés et compressés une fois pour toutes au
# build, plutôt qu'à chaque démarrage du conteneur : plus de compression gzip/brotli
# de ~450 fichiers à chaque redémarrage, plus de volume en écriture pour eux, et
# plus de fichiers périmés d'une version à l'autre. DEBUG ne sert qu'à importer les
# settings sans clé secrète ; rien de cette commande ne persiste en ENV.
# Le build Vite (spa/) est précompressé de la même façon : WhiteNoise ne compresse
# jamais à la volée, et sans .gz à côté le bundle partait en clair (~800 Ko).
RUN DJANGO_DEBUG=True python manage.py collectstatic --noinput \
    && python -m whitenoise.compress --quiet spa \
    && chmod +x docker-entrypoint.sh

EXPOSE 8000

# Sonde dédiée (config/sante.py) : répond avant la validation du Host, donc reste
# verte même quand DJANGO_ALLOWED_HOSTS ne contient que le domaine public — ce
# qui faisait passer l'ancienne sonde sur `/` en 400 et le conteneur en « unhealthy ».
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/sante/', timeout=4)"

# Root au démarrage uniquement le temps d'aligner PUID/PGID et la propriété du
# volume, puis l'entrypoint se relance en `cavavin` (voir docker-entrypoint.sh).
ENTRYPOINT ["/app/docker-entrypoint.sh"]

# Réglages (bind, workers, threads, timeout 120) dans gunicorn.conf.py, chargé
# automatiquement depuis /app. Avantage : ils s'appliquent même si la commande de
# lancement est surchargée par un docker-compose.yml obsolète (sinon le worker,
# retombé au timeout 30 s par défaut, est tué pendant un appel wineapi lent).
CMD ["gunicorn", "config.wsgi:application", "-c", "gunicorn.conf.py"]
