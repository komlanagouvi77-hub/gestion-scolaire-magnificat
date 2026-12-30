"""
Blocage apres trop de mots de passe faux.

La regle est branchee sur l'authentification de Django : elle vaut donc pour
toutes les pages de connexion (application, administration technique, anciennes
pages), et non pour une seule d'entre elles.
"""
import logging
import time

from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.core.cache import cache
from django.core.exceptions import PermissionDenied

MAX_ECHECS = 5
DUREE_BLOCAGE = 300  # 5 minutes


def _cle(genre, identifiant):
    return f"auth_{genre}_{str(identifiant).strip().lower()}"


def secondes_de_blocage(identifiant):
    """Temps restant avant de pouvoir reessayer, 0 si le compte n'est pas bloque."""
    fin = cache.get(_cle("lock", identifiant))
    return max(1, int(fin - time.time())) if fin else 0


def essais_restants(identifiant):
    return MAX_ECHECS - cache.get(_cle("tentatives", identifiant), 0)


def remettre_a_zero(identifiant):
    cache.delete_many([_cle("lock", identifiant), _cle("tentatives", identifiant)])


class BlocageBackend(ModelBackend):
    """Verification habituelle de Django, sauf que pendant le blocage, meme le bon mot de passe est refuse."""

    def authenticate(self, request, username=None, password=None, **autres):
        if username and secondes_de_blocage(username):
            raise PermissionDenied
        return super().authenticate(request, username=username, password=password, **autres)


def _noter_echec(sender, credentials, **autres):
    identifiant = credentials.get("username")
    if not identifiant or secondes_de_blocage(identifiant):
        return
    cle = _cle("tentatives", identifiant)
    cache.add(cle, 0, timeout=DUREE_BLOCAGE)
    try:
        echecs = cache.incr(cle)
    except ValueError:  # compteur expire entre les deux lignes
        echecs = 1
        cache.set(cle, 1, timeout=DUREE_BLOCAGE)
    if echecs >= MAX_ECHECS:
        cache.set(_cle("lock", identifiant), time.time() + DUREE_BLOCAGE, timeout=DUREE_BLOCAGE)
        cache.delete(cle)
        logging.getLogger("django.security").warning(
            "Connexion bloquee 5 minutes apres %s mots de passe faux : %r", MAX_ECHECS, str(identifiant)[:150]
        )


def _noter_succes(sender, user, **autres):
    remettre_a_zero(user.get_username())


def connecter():
    user_login_failed.connect(_noter_echec, dispatch_uid="tentatives_echec")
    user_logged_in.connect(_noter_succes, dispatch_uid="tentatives_succes")
