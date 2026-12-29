"""Sauvegarde complete des donnees de l'ecole dans un seul fichier, et sa restauration."""
import gzip

from django.apps import apps
from django.core import serializers
from django.core.management import call_command
from django.db import transaction

APPLICATIONS = ("comptes", "scolarite", "paiements", "communication")
# Regenere automatiquement a partir des notes : inutile d'alourdir la sauvegarde.
PREFIXE_BULLETINS = "bulletins/"


def _objets():
    configurations = [(apps.get_app_config(nom), None) for nom in APPLICATIONS]
    for modele in serializers.sort_dependencies(configurations, allow_cycles=True):
        requete = modele._default_manager.order_by("pk")
        if modele._meta.label == "comptes.FichierStocke":
            requete = requete.exclude(nom__startswith=PREFIXE_BULLETINS)
        yield from requete.iterator(chunk_size=500)


def ecrire_sauvegarde(sortie):
    """Ecrit la sauvegarde compressee (JSON) dans le flux binaire donne."""
    with gzip.open(sortie, "wt", encoding="utf-8") as texte:
        serializers.serialize("json", _objets(), stream=texte, use_natural_foreign_keys=True)


def restaurer_sauvegarde(chemin):
    """Remplace TOUTES les donnees par celles du fichier. En cas d'erreur, rien n'est modifie."""
    with transaction.atomic():
        call_command("flush", interactive=False, verbosity=0)
        call_command("loaddata", str(chemin), verbosity=0)
