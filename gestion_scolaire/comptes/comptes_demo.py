"""
Mot de passe des comptes de demonstration.

MOT_DE_PASSE_PUBLIC a ete publie dans le depot GitHub : il est considere comme
connu de tous. Il n'est accepte qu'en developpement local (DEBUG=True).
"""
from decouple import config
from django.conf import settings
from django.core.management.base import CommandError

MOT_DE_PASSE_PUBLIC = "DemoMagnificat2026!"

# Tous les comptes que les scripts de demonstration ont pu creer.
COMPTES_DEMO = [
    "admin", "demo_admin", "demo_prof", "prof_math", "prof_francais", "prof_anglais",
    "prof_sciences", "demo_parent", "parent1", "parent_sossou",
]


def mot_de_passe_demo():
    mot_de_passe = config("DEMO_PASSWORD", default="").strip()
    if mot_de_passe and (settings.DEBUG or mot_de_passe != MOT_DE_PASSE_PUBLIC):
        return mot_de_passe
    if settings.DEBUG:
        return MOT_DE_PASSE_PUBLIC
    raise CommandError(
        "Mode demonstration en ligne : definissez la variable DEMO_PASSWORD avec un mot de passe "
        "que vous seul connaissez (l'ancien est public sur GitHub)."
    )
