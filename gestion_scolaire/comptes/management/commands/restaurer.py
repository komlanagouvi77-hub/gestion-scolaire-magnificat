"""python manage.py restaurer fichier.json.gz --confirmer"""
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from config.sauvegarde import restaurer_sauvegarde


class Command(BaseCommand):
    help = "Remplace TOUTES les donnees actuelles par celles d'une sauvegarde."

    def add_arguments(self, parser):
        parser.add_argument("fichier")
        parser.add_argument("--confirmer", action="store_true", help="Obligatoire : les donnees actuelles sont effacees.")

    def handle(self, *args, **options):
        fichier = Path(options["fichier"])
        if not fichier.is_file():
            raise CommandError(f"Fichier introuvable : {fichier}")
        if not options["confirmer"]:
            raise CommandError("Les donnees actuelles seront remplacees. Relancez avec --confirmer pour continuer.")
        restaurer_sauvegarde(fichier.resolve())
        self.stdout.write(self.style.SUCCESS("Donnees restaurees."))
