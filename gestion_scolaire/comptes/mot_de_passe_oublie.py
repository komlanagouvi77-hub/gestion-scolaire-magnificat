"""
Mot de passe oublie : chacun (enseignant, parent, administrateur) choisit un
nouveau mot de passe grace a un lien envoye a son adresse e-mail.

- Le lien est valable une heure et ne sert qu'une fois.
- La reponse est toujours la meme : elle ne dit pas si un compte existe.
- Trois demandes par heure et par compte au maximum.
"""
import logging
import threading

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import connection
from django.db.models import Q
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from config.jeton import fermer_session

from .emails import envoyer_email_mot_de_passe_oublie
from .models import Utilisateur
from .tentatives import remettre_a_zero

DEMANDES_PAR_HEURE = 3
ENVOIS_PAR_HEURE = 60  # toute l'ecole : protege le quota d'e-mails
REPONSE = (
    "Si ce compte existe et possède une adresse e-mail, un lien vient d'y être envoyé. "
    "Il est valable une heure. Pensez à regarder dans les courriers indésirables."
)
LIEN_INVALIDE = "Ce lien n'est plus valable. Demandez-en un nouveau."


def _depasse(cle, maximum):
    cle = f"oubli_{cle}"
    cache.add(cle, 0, timeout=3600)
    try:
        return cache.incr(cle) > maximum
    except ValueError:
        return False


def _adresse_application(request):
    # En ligne, jamais l'adresse annoncee par la requete : elle peut etre falsifiee
    # pour envoyer un lien qui mene chez un pirate.
    return request.build_absolute_uri("/app/") if settings.DEBUG else settings.PLATFORM_URL


def _lien(utilisateur, adresse):
    uid = urlsafe_base64_encode(force_bytes(utilisateur.pk))
    # Apres le "#", le jeton n'est jamais transmis au serveur ni garde dans ses journaux.
    return f"{adresse.split('#')[0]}#/nouveau-mot-de-passe/{uid}/{default_token_generator.make_token(utilisateur)}"


def _envoyer(messages):
    try:
        for destinataire in messages:
            envoyer_email_mot_de_passe_oublie(*destinataire)
    finally:
        connection.close()


def _en_arriere_plan(messages):
    # La reponse part tout de suite, avec ou sans compte : sa duree ne revele rien.
    threading.Thread(target=_envoyer, args=(messages,)).start()


@extend_schema(
    request=inline_serializer(name="MotDePasseOublie", fields={"identifiant": serializers.CharField()}),
    responses=inline_serializer(name="MotDePasseOublieReponse", fields={"detail": serializers.CharField()}),
)
@api_view(["POST"])
@permission_classes([AllowAny])
def demander(request):
    identifiant = str(request.data.get("identifiant", "")).strip().lower()[:254]
    if not identifiant:
        return Response({"detail": "Indiquez votre nom d'utilisateur ou votre adresse e-mail."}, status=400)
    if not _depasse(identifiant, DEMANDES_PAR_HEURE):
        comptes = Utilisateur.objects.filter(
            Q(username__iexact=identifiant) | Q(email__iexact=identifiant), is_active=True,
        ).exclude(email="")[:5]
        adresse = _adresse_application(request)
        # Deuxieme limite par compte : le nom et l'e-mail designent la meme personne.
        messages = [
            (compte, _lien(compte, adresse)) for compte in comptes
            if not _depasse(f"compte_{compte.pk}", DEMANDES_PAR_HEURE)
        ]
        if messages:
            if _depasse("ecole", ENVOIS_PAR_HEURE):
                logging.getLogger("django.security").warning("Trop de demandes de mot de passe oublie : envoi suspendu.")
            else:
                _en_arriere_plan(messages)
    return Response({"detail": REPONSE})


@extend_schema(
    request=inline_serializer(name="NouveauMotDePasse", fields={
        "uid": serializers.CharField(), "jeton": serializers.CharField(), "nouveau": serializers.CharField(),
    }),
    responses=inline_serializer(name="NouveauMotDePasseReponse", fields={"detail": serializers.CharField()}),
)
@api_view(["POST"])
@permission_classes([AllowAny])
def choisir(request):
    try:
        pk = force_str(urlsafe_base64_decode(str(request.data.get("uid", ""))))
        utilisateur = Utilisateur.objects.get(pk=pk, is_active=True)
    except (ValueError, OverflowError, Utilisateur.DoesNotExist):
        utilisateur = None
    if not utilisateur or not default_token_generator.check_token(utilisateur, str(request.data.get("jeton", ""))):
        return Response({"detail": LIEN_INVALIDE}, status=400)
    nouveau = str(request.data.get("nouveau", ""))
    try:
        validate_password(nouveau, user=utilisateur)
    except ValidationError as erreur:
        return Response({"detail": " ".join(erreur.messages)}, status=400)
    utilisateur.set_password(nouveau)  # rend aussi le lien inutilisable
    utilisateur.save(update_fields=["password"])
    fermer_session(utilisateur)
    remettre_a_zero(utilisateur.username)
    return Response({"detail": "Mot de passe modifié. Vous pouvez vous connecter.", "username": utilisateur.username})


@extend_schema(
    request=inline_serializer(name="MonEmail", fields={
        "email": serializers.EmailField(), "mot_de_passe": serializers.CharField(),
    }),
    responses=inline_serializer(name="MonEmailReponse", fields={"email": serializers.CharField()}),
)
@api_view(["PUT"])
@permission_classes([IsAuthenticated])
def modifier_mon_email(request):
    """Le mot de passe est exige : qui change l'adresse peut ensuite changer le mot de passe."""
    utilisateur = request.user
    cle = f"mdp_tentatives_{utilisateur.pk}"
    if cache.get(cle, 0) >= 5:
        return Response({"detail": "Trop de tentatives. Réessayez dans 5 minutes."}, status=429)
    if not utilisateur.check_password(str(request.data.get("mot_de_passe", ""))):
        cache.set(cle, cache.get(cle, 0) + 1, timeout=300)
        return Response({"detail": "Le mot de passe actuel est incorrect."}, status=400)
    email = str(request.data.get("email", "")).strip()
    try:
        validate_email(email)
    except ValidationError:
        return Response({"detail": "Cette adresse e-mail n'est pas valide."}, status=400)
    utilisateur.email = email
    utilisateur.save(update_fields=["email"])
    cache.delete(cle)
    return Response({"email": email})
