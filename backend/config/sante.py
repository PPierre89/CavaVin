"""Sonde de santé du conteneur (``/api/sante/``).

Pourquoi un middleware et pas une vue : en production, ``DJANGO_ALLOWED_HOSTS``
ne contient souvent que le domaine public (``cave.example.duckdns.org``) ou l'IP
du NAS. Le ``HEALTHCHECK`` Docker interroge ``127.0.0.1`` : passé par une vue
ordinaire, ``CommonMiddleware`` rejette ce ``Host`` (400) et le conteneur est
déclaré « unhealthy » alors que l'app tourne. Placé en tête de ``MIDDLEWARE``,
ce middleware répond avant toute validation du ``Host``.

Ce contournement est sans risque : la réponse est constante, ne dépend ni du
``Host`` ni d'aucune entrée du client, et ne révèle rien (ni version ni détail
d'erreur). Elle vérifie en revanche que la base répond — un conteneur dont le
volume SQLite est devenu illisible n'est pas « sain ».
"""

from django.db import connection
from django.http import HttpResponse

CHEMIN_SANTE = "/api/sante/"


class SanteMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path != CHEMIN_SANTE or request.method not in ("GET", "HEAD"):
            return self.get_response(request)
        try:
            with connection.cursor() as curseur:
                curseur.execute("SELECT 1")
        except Exception:
            reponse = HttpResponse("indisponible", status=503, content_type="text/plain")
        else:
            reponse = HttpResponse("ok", content_type="text/plain")
        # Jamais mise en cache par un proxy : une sonde doit refléter l'instant.
        reponse["Cache-Control"] = "no-store"
        return reponse
