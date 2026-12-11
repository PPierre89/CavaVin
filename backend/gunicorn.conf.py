"""Configuration gunicorn, bakée dans l'image et chargée automatiquement depuis
/app (WORKDIR).

Pourquoi un fichier de conf plutôt que seulement des flags dans la commande :
gunicorn lit ce fichier même quand la commande de lancement ne passe pas les
bons flags — typiquement un ``docker-compose.yml`` obsolète qui surcharge la
commande de l'image. Les valeurs ci-dessous s'appliquent alors quand même, ce
qui évite qu'un appel wineapi lent (identification texte = 2 appels séquentiels,
vision) ne dépasse le ``--timeout`` par défaut de gunicorn (30 s) et fasse tuer
le worker (WORKER TIMEOUT / SIGKILL).

Tout reste surchargeable par variable d'environnement.
"""

import os

bind = os.getenv("GUNICORN_BIND", "0.0.0.0:8000")
workers = int(os.getenv("GUNICORN_WORKERS", "3"))
threads = int(os.getenv("GUNICORN_THREADS", "4"))
# Doit rester > à la somme des timeouts wineapi d'une requête (identification
# texte = identify + detail). 120 s laisse une marge confortable.
timeout = int(os.getenv("GUNICORN_TIMEOUT", "120"))
# Fichier de battement de cœur des workers en mémoire plutôt que sur le disque du
# conteneur : sur un NAS à disques mécaniques (overlayfs), une écriture lente sur
# ce fichier peut faire tuer à tort un worker sain. Recommandation de la doc
# gunicorn pour Docker. Repli sur le défaut hors Linux (pas de /dev/shm).
worker_tmp_dir = os.getenv("GUNICORN_WORKER_TMP_DIR") or ("/dev/shm" if os.path.isdir("/dev/shm") else None)
# Pas de `max_requests` (recyclage périodique des workers) : un worker recyclé
# emporterait le thread d'un chargement de catalogue en cours (TacheImport), qui
# resterait « en cours » pour toujours et bloquerait les imports suivants.
