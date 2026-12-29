"""Arrete le deploiement avec un message clair si la base est injoignable (voir build.sh)."""
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.utils import OperationalError


class Command(BaseCommand):
    help = "Verifie que la base de donnees repond."
    requires_system_checks = []

    def handle(self, *args, **options):
        try:
            connection.ensure_connection()
        except OperationalError as erreur:
            raise CommandError(
                "Deploiement arrete : la base de donnees ne repond pas. Une base gratuite Render expire "
                "apres 30 jours : verifiez magnificat-db dans le tableau de bord, puis DATABASE_URL."
            ) from erreur
        self.stdout.write(self.style.SUCCESS(f"Base de donnees joignable ({connection.vendor})."))
