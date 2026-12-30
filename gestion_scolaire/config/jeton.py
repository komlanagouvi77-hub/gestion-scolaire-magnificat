"""
Jeton de connexion.

Dans le navigateur, le jeton vit dans un cookie HttpOnly : aucun code
JavaScript ne peut le lire, meme injecte par une faille XSS. L'application
envoie alors l'en-tete "Authorization: Token cookie", et le serveur prend le
vrai jeton dans le cookie. Cet en-tete est obligatoire : un autre site ne peut
pas l'ajouter, le cookie seul n'autorise donc rien (protection CSRF).

Les outils sans navigateur continuent d'envoyer "Authorization: Token <cle>".
"""
from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from rest_framework.authentication import TokenAuthentication, get_authorization_header
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import AuthenticationFailed

COOKIE = "magnificat_jeton"
MARQUEUR = "cookie"
DUREE = timedelta(days=7)


def _expire(jeton):
    return jeton.created < timezone.now() - DUREE


class JetonAuthentication(TokenAuthentication):
    def authenticate(self, request):
        entete = get_authorization_header(request).split()
        if len(entete) == 2 and entete[0].lower() == b"token" and entete[1] == MARQUEUR.encode():
            cle = request.COOKIES.get(COOKIE)
            if not cle:
                raise AuthenticationFailed("Session expirée, merci de vous reconnecter.")
            return self.authenticate_credentials(cle)
        return super().authenticate(request)

    def authenticate_credentials(self, key):
        utilisateur, jeton = super().authenticate_credentials(key)
        if _expire(jeton):
            jeton.delete()
            raise AuthenticationFailed("Session expirée, merci de vous reconnecter.")
        return utilisateur, jeton


def ouvrir_session(utilisateur):
    """Jeton valable 7 jours a partir de maintenant ; un jeton perime n'est jamais reutilise."""
    jeton, nouveau = Token.objects.get_or_create(user=utilisateur)
    if not nouveau:
        if _expire(jeton):
            jeton.delete()
            return Token.objects.create(user=utilisateur)
        Token.objects.filter(pk=jeton.pk).update(created=timezone.now())
    return jeton


def fermer_session(utilisateur):
    Token.objects.filter(user=utilisateur).delete()


def veut_cookie(request):
    entete = get_authorization_header(request).split()
    return request.headers.get("X-Session") == MARQUEUR or entete[-1:] == [MARQUEUR.encode()]


def remettre_jeton(request, reponse, jeton):
    """Place le jeton dans le cookie protege (navigateur) ou dans la reponse (autres outils)."""
    if veut_cookie(request):
        reponse.data["token"] = MARQUEUR
        reponse.set_cookie(
            COOKIE, jeton.key, max_age=DUREE, path="/",
            httponly=True, secure=not settings.DEBUG, samesite="Strict",
        )
    else:
        reponse.data["token"] = jeton.key
    return reponse
