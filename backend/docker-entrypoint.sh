#!/bin/sh
# Point d'entrée du conteneur CavaVin.
#
# 1. En root (premier passage) : aligne l'utilisateur `cavavin` sur PUID/PGID
#    (l'utilisateur du NAS propriétaire du dossier data/), répare la propriété des
#    fichiers du volume, puis se relance SANS privilèges. L'app ne tourne donc
#    jamais en root, et les fichiers créés dans data/ appartiennent à l'utilisateur
#    du NAS (visibles et sauvegardables depuis son gestionnaire de fichiers).
# 2. En `cavavin` : migrations, compte admin éventuel, planificateur de
#    sauvegarde éventuel, puis `exec` de la commande (gunicorn par défaut).
#
# Les statiques sont collectés au build de l'image : le démarrage ne les recopie
# plus (plus rapide, et aucun fichier périmé ne traîne d'une version à l'autre).
set -e

DONNEES="$(dirname "${SQLITE_PATH:-/data/db.sqlite3}")"

if [ "$(id -u)" = "0" ]; then
    PUID="${PUID:-1000}"
    PGID="${PGID:-1000}"
    if [ "$PUID" = "0" ]; then
        echo "PUID=0 refusé : l'app ne tourne pas en root. Indiquez l'uid de l'utilisateur du NAS." >&2
        exit 1
    fi
    [ "$(id -g cavavin)" = "$PGID" ] || groupmod -o -g "$PGID" cavavin
    [ "$(id -u cavavin)" = "$PUID" ] || usermod -o -u "$PUID" cavavin

    mkdir -p "$DONNEES"
    # Seuls les fichiers qui n'ont pas le bon propriétaire sont touchés : quasi
    # instantané en régime établi, et répare ceux créés en root (anciennes
    # versions de l'image, ou un `docker compose exec` lancé sans `-u cavavin`).
    find "$DONNEES" \( \! -user "$PUID" -o \! -group "$PGID" \) -exec chown "$PUID:$PGID" {} + \
        || echo "Avertissement : propriété de $DONNEES non réparée (droits du partage NAS ?)." >&2
    # Ancien docker-compose.yml qui monte encore un volume sur les statiques et
    # relance collectstatic au démarrage : il doit pouvoir y écrire.
    find /app/staticfiles \( \! -user "$PUID" -o \! -group "$PGID" \) -exec chown "$PUID:$PGID" {} + \
        || true

    exec setpriv --reuid="$PUID" --regid="$PGID" --clear-groups \
        env HOME=/home/cavavin "$0" "$@"
fi

python manage.py migrate --noinput
python manage.py ensure_superuser

if [ -n "${CAVAVIN_SAUVEGARDE_HEURE:-}" ]; then
    python planificateur_sauvegarde.py &
fi

exec "$@"
