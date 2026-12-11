"""Planificateur de la sauvegarde quotidienne (``manage.py sauvegarder``).

Lancé en arrière-plan par ``docker-entrypoint.sh`` quand ``CAVAVIN_SAUVEGARDE_HEURE``
vaut une heure ``HH:MM`` (heure locale du conteneur, cf. ``TZ``). Vide = désactivé.

Pourquoi dans le conteneur : un NAS grand public n'offre pas toujours de
planificateur capable de lancer ``docker exec`` ; l'app se suffit ainsi à
elle-même, et la sauvegarde du NAS n'a plus qu'à copier ``data/sauvegardes/``.

Volontairement en bibliothèque standard seule, sans importer Django : le
processus dort 23 h 59 sur 24, inutile qu'il porte en mémoire toute l'app.
Chaque sauvegarde s'exécute dans un sous-processus ``manage.py`` éphémère.
Arrêté avec le conteneur (gunicorn, PID 1, en récolte la fin).
"""

import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

ICI = Path(__file__).resolve().parent
_FORMAT = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)$")


def lire_heure(valeur: str) -> tuple[int, int] | None:
    """``"03:30"`` -> ``(3, 30)`` ; ``None`` si vide ou mal formé."""
    correspondance = _FORMAT.match((valeur or "").strip())
    if not correspondance:
        return None
    return int(correspondance.group(1)), int(correspondance.group(2))


def prochaine_echeance(maintenant: datetime, heure: int, minute: int) -> datetime:
    """Prochaine occurrence de ``heure:minute`` strictement après ``maintenant``."""
    echeance = maintenant.replace(hour=heure, minute=minute, second=0, microsecond=0)
    if echeance <= maintenant:
        echeance += timedelta(days=1)
    return echeance


def journal(message: str) -> None:
    print(f"[sauvegarde] {message}", flush=True)


def boucle(heure: int, minute: int) -> None:
    while True:
        echeance = prochaine_echeance(datetime.now(), heure, minute)
        journal(f"prochaine sauvegarde le {echeance:%d/%m/%Y à %H:%M}")
        # Sommeil par tranches : une mise en veille de l'hôte ou un changement
        # d'heure ne fait pas manquer l'échéance (on recalcule à chaque réveil).
        while (reste := (echeance - datetime.now()).total_seconds()) > 0:
            time.sleep(min(reste, 300))
        try:
            fin = subprocess.run(
                [sys.executable, str(ICI / "manage.py"), "sauvegarder"],
                cwd=ICI,
                timeout=3600,
            )
            if fin.returncode:
                journal(f"échec (code {fin.returncode}) — nouvel essai demain")
        except subprocess.TimeoutExpired:
            journal("abandon après 1 h — nouvel essai demain")


def main() -> int:
    brut = os.getenv("CAVAVIN_SAUVEGARDE_HEURE", "")
    horaire = lire_heure(brut)
    if horaire is None:
        if brut.strip():
            journal(f"CAVAVIN_SAUVEGARDE_HEURE={brut!r} illisible (attendu HH:MM) — désactivée")
        return 0
    boucle(*horaire)
    return 0


if __name__ == "__main__":
    sys.exit(main())
