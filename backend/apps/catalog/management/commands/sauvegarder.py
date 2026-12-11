"""Instantané cohérent de la base SQLite, à chaud.

Pourquoi une commande plutôt que « copier le dossier data/ » : la base tourne en
WAL. Une copie de fichier pendant que l'app écrit peut saisir ``db.sqlite3`` et
``db.sqlite3-wal`` à deux instants différents — la sauvegarde d'un NAS (ou un
simple ``cp``) donne alors une base incohérente, voire illisible, qu'on ne
découvre qu'au moment de restaurer.

``VACUUM INTO`` produit au contraire une copie transactionnelle (une seule
transaction de lecture, les écritures de l'app continuent dans le WAL), déjà
compactée, sans fichier ``-wal`` à emporter. La copie est ensuite relue
(``PRAGMA quick_check``) : une sauvegarde jamais vérifiée n'en est pas une.

Les photos d'étiquette (``<data>/media/``) sont des fichiers écrits une fois :
la sauvegarde du NAS les copie sans risque, elles ne passent donc pas par ici.

Usage :
    python manage.py sauvegarder                      # -> <data>/sauvegardes/
    python manage.py sauvegarder --garder 3
    python manage.py sauvegarder --dossier /autre/chemin
"""

import os
import sqlite3
from datetime import datetime
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

PREFIXE = "cavavin-"
SUFFIXE = ".sqlite3"


def dossier_par_defaut() -> Path:
    """``sauvegardes/`` à côté de la base : même volume, emporté par la sauvegarde du NAS."""
    return Path(settings.DATABASES["default"]["NAME"]).parent / "sauvegardes"


def instantanes(dossier: Path) -> list[Path]:
    """Sauvegardes existantes, de la plus ancienne à la plus récente (horodatage dans le nom)."""
    return sorted(dossier.glob(f"{PREFIXE}*{SUFFIXE}"))


class Command(BaseCommand):
    help = "Écrit un instantané cohérent de la base SQLite (VACUUM INTO) et fait tourner les anciens."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dossier",
            default=os.getenv("CAVAVIN_SAUVEGARDE_DOSSIER") or None,
            help="Dossier de destination (défaut : <dossier de la base>/sauvegardes).",
        )
        parser.add_argument(
            "--garder",
            type=int,
            default=int(os.getenv("CAVAVIN_SAUVEGARDE_GARDER", "7")),
            help="Nombre d'instantanés conservés (défaut 7 ; 0 = ne rien supprimer).",
        )

    def handle(self, *args, **options):
        if connection.vendor != "sqlite":
            raise CommandError("Sauvegarde prévue pour SQLite uniquement.")
        if options["garder"] < 0:
            raise CommandError("--garder doit être positif ou nul.")

        dossier = Path(options["dossier"]) if options["dossier"] else dossier_par_defaut()
        dossier.mkdir(parents=True, exist_ok=True)

        horodatage = datetime.now().strftime("%Y%m%d-%H%M%S")
        cible = dossier / f"{PREFIXE}{horodatage}{SUFFIXE}"
        # Écrite sous un nom temporaire puis renommée : un instantané interrompu
        # (conteneur arrêté en plein VACUUM) ne prend jamais la place d'un bon.
        temporaire = cible.with_name(cible.name + ".partiel")
        temporaire.unlink(missing_ok=True)

        with connection.cursor() as curseur:
            curseur.execute("VACUUM INTO %s", [str(temporaire)])

        verification = sqlite3.connect(f"file:{temporaire}?mode=ro", uri=True)
        try:
            resultat = verification.execute("PRAGMA quick_check").fetchone()[0]
        finally:
            verification.close()
        if resultat != "ok":
            temporaire.unlink(missing_ok=True)
            raise CommandError(f"Instantané invalide ({resultat}) — supprimé, rien n'a été remplacé.")

        temporaire.replace(cible)
        taille_mo = cible.stat().st_size / 1_000_000
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde écrite : {cible} ({taille_mo:.1f} Mo)"))

        garder = options["garder"]
        if garder:
            for ancien in instantanes(dossier)[:-garder]:
                ancien.unlink(missing_ok=True)
                self.stdout.write(f"Ancienne sauvegarde supprimée : {ancien.name}")
