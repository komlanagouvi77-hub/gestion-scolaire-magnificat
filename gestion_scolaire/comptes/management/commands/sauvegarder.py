"""python manage.py sauvegarder [dossier]"""
from pathlib import Path

from django.core.management.base import BaseCommand
from django.utils import timezone

from config.sauvegarde import ecrire_sauvegarde


class Command(BaseCommand):
    help = "Enregistre toutes les donnees de l'ecole dans un fichier .json.gz (confidentiel)."

    def add_arguments(self, parser):
        parser.add_argument("dossier", nargs="?", default=".")

    def handle(self, *args, **options):
        chemin = Path(options["dossier"]) / f"magnificat_{timezone.localtime():%Y-%m-%d_%Hh%M}.json.gz"
        with open(chemin, "wb") as sortie:
            ecrire_sauvegarde(sortie)
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde enregistree : {chemin}"))
