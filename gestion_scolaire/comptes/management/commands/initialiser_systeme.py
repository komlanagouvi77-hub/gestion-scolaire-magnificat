"""
Commande lancee a chaque deploiement (voir build.sh).

Par defaut, elle ne touche JAMAIS aux donnees saisies par l'ecole : elle
complete les parametres vides et refuse que des comptes gardent le mot de
passe de demonstration publie sur GitHub.

Les donnees et comptes fictifs ne sont crees que sur demande explicite :
option --avec-demo, ou variable d'environnement DEMO_DATA=True.
"""
import shutil

from decouple import config
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from rest_framework.authtoken.models import Token

from comptes.comptes_demo import COMPTES_DEMO, MOT_DE_PASSE_PUBLIC
from comptes.models import Administrateur, Parametres, Utilisateur


class Command(BaseCommand):
    help = "Prepare le systeme au deploiement, sans modifier les donnees existantes."

    def add_arguments(self, parser):
        parser.add_argument(
            "--avec-demo",
            action="store_true",
            help="Cree ou reinitialise les comptes et donnees de demonstration.",
        )

    def handle(self, *args, **options):
        self._completer_parametres()

        if options.get("avec_demo") or config("DEMO_DATA", default="False") == "True":
            from enrichir_comptes_demo import enrichir

            enrichir()
            self.stdout.write(self.style.WARNING("Donnees de DEMONSTRATION en place."))
            return

        self._securiser_comptes()
        self.stdout.write(self.style.SUCCESS("Systeme pret. Aucune donnee existante n'a ete modifiee."))

    def _completer_parametres(self):
        """Renseigne uniquement les champs encore vides."""
        parametres = Parametres.charger()
        parametres.nom_ecole = parametres.nom_ecole or "Complexe Scolaire Magnificat"
        if parametres.adresse == "Adidogome, Lome, Togo":  # valeur technique par defaut
            parametres.adresse = ""
        parametres.adresse = parametres.adresse or "Adidogomé - Cacaveli, 08 BP 80213 Lomé 08, Togo"
        parametres.telephone = parametres.telephone or "(+228) 92 19 02 56 / 92 63 55 85 / 99 48 88 21"
        parametres.email = parametres.email or "collegemagnificat2024@gmail.com"
        parametres.annee_scolaire_active = parametres.annee_scolaire_active or "2026-2027"

        if not parametres.logo:
            logo = settings.BASE_DIR / "media" / "logo_ecole" / "logo_magnificat.png"
            logo_defaut = settings.BASE_DIR / "static" / "frontend" / "logo-ecole-defaut.png"
            if not logo.exists() and logo_defaut.exists():
                logo.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(logo_defaut, logo)
            if logo.exists():
                parametres.logo = "logo_ecole/logo_magnificat.png"
        parametres.save()

    @transaction.atomic
    def _securiser_comptes(self):
        exposes = [
            u for u in Utilisateur.objects.filter(username__in=COMPTES_DEMO)
            if u.check_password(MOT_DE_PASSE_PUBLIC)
        ]
        admin_expose = next((u for u in exposes if u.username == "admin"), None)
        aucun_admin = not Administrateur.objects.exists()

        if config("REINITIALISER_ADMIN", default="False") == "True":
            self._secourir_admin()
        elif admin_expose:
            admin_expose.set_password(self._mot_de_passe_admin(obligatoire=True))
            admin_expose.save()
            self.stdout.write(self.style.SUCCESS("Compte admin : mot de passe public remplace par ADMIN_PASSWORD."))
        elif aucun_admin:
            mot_de_passe = self._mot_de_passe_admin(obligatoire=False)
            if mot_de_passe:
                Administrateur.objects.create_superuser(username="admin", email="", password=mot_de_passe)
                self.stdout.write(self.style.SUCCESS("Premier compte administrateur cree : admin."))
            else:
                self.stdout.write(self.style.WARNING(
                    "Aucun administrateur : definissez ADMIN_PASSWORD puis redeployez."
                ))

        for utilisateur in exposes:
            if utilisateur != admin_expose:
                utilisateur.set_unusable_password()
                utilisateur.save()
                self.stdout.write(self.style.WARNING(
                    f"Compte {utilisateur.username} bloque (mot de passe public). "
                    "Un administrateur peut lui en definir un nouveau."
                ))
        # Coupe aussi les sessions deja ouvertes avec ces comptes.
        Token.objects.filter(user__in=exposes).delete()

    def _secourir_admin(self):
        """Dernier recours : l'administrateur a perdu son mot de passe et n'a pas acces a son e-mail."""
        mot_de_passe = self._mot_de_passe_admin(obligatoire=True)
        admin = Administrateur.objects.filter(username="admin").first()
        if admin is None:
            admin = Administrateur(username="admin", is_staff=True, is_superuser=True)
        admin.is_active = True
        admin.set_password(mot_de_passe)
        admin.save()
        Token.objects.filter(user=admin).delete()
        self.stdout.write(self.style.WARNING(
            "Compte admin : mot de passe remplace par ADMIN_PASSWORD. "
            "Supprimez maintenant REINITIALISER_ADMIN, sinon il sera remplace a chaque deploiement."
        ))

    def _mot_de_passe_admin(self, obligatoire):
        mot_de_passe = config("ADMIN_PASSWORD", default="").strip()
        if not mot_de_passe:
            if obligatoire:
                raise CommandError(
                    "Deploiement arrete : le compte admin a besoin d'un nouveau mot de passe. "
                    "Ajoutez la variable ADMIN_PASSWORD (Render > Environment) puis redeployez."
                )
            return ""
        if mot_de_passe == MOT_DE_PASSE_PUBLIC:
            raise CommandError("ADMIN_PASSWORD ne peut pas etre l'ancien mot de passe de demonstration, qui est public.")
        try:
            validate_password(mot_de_passe)
        except ValidationError as erreur:
            raise CommandError("ADMIN_PASSWORD trop faible : " + " ".join(erreur.messages))
        return mot_de_passe
