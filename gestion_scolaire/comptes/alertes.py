"""
Previent le titulaire d'un compte quand son mot de passe ou son adresse e-mail change.

Un seul point de passage (avant l'enregistrement du compte) couvre tous les cas :
« Mon compte », lien « mot de passe oublie », fiche ouverte par l'administration, /admin/.
Quand l'adresse change, le message part a l'ANCIENNE : c'est elle que lit le vrai titulaire.
"""
import threading

from django.db import connection, transaction
from django.db.models.signals import pre_save
from django.utils import timezone

from .emails import envoyer_email_alerte_compte
from .models import Utilisateur

DOMAINE_FICTIF = "@magnificat-scolaire.tg"  # comptes de demonstration : ces adresses n'existent pas


def _envoyer(*message):
    try:
        envoyer_email_alerte_compte(*message)
    finally:
        connection.close()


def _en_arriere_plan(*message):
    threading.Thread(target=_envoyer, args=message).start()


def verifier(sender, instance, raw=False, update_fields=None, **kwargs):
    if raw or not isinstance(instance, Utilisateur) or instance._state.adding:
        return
    # _password n'est rempli que par set_password(), pas par la mise a jour
    # automatique du hachage que Django peut faire a la connexion.
    mot_de_passe = instance._password is not None and (update_fields is None or "password" in update_fields)
    adresse, email = instance.email, False
    if update_fields is None or "email" in update_fields:
        ancienne = Utilisateur.objects.filter(pk=instance.pk).values_list("email", flat=True).first() or ""
        email = bool(ancienne) and ancienne.lower() != (instance.email or "").lower()
        adresse = ancienne if email else adresse
    if not (mot_de_passe or email) or not adresse or adresse.lower().endswith(DOMAINE_FICTIF):
        return
    message = (
        adresse, instance.first_name or instance.username, instance.username,
        mot_de_passe, email, timezone.localtime(),
    )
    # Rien ne part si l'enregistrement est finalement annule.
    transaction.on_commit(lambda: _en_arriere_plan(*message))


def connecter():
    pre_save.connect(verifier, dispatch_uid="alerte_compte")
