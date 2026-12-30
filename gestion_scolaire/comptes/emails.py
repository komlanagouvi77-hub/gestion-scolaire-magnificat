"""
Emails envoyes aux demandeurs d'acces (comptes/models.py: DemandeInscription)
lorsque leur demande est approuvee ou refusee par un Administrateur.

Emails HTML (avec le logo de l'etablissement integre en piece jointe
"inline", visible meme sans connexion active du client de messagerie au
serveur) avec repli en texte brut pour les clients qui ne rendent pas le
HTML. L'envoi ne doit jamais faire echouer l'approbation/le refus
elle-meme (le compte doit rester cree meme si l'email ne part pas, ex:
SMTP mal configure) : toute erreur est capturee et journalisee (voir
LOGGING dans config/settings.py), jamais remontee a l'appelant.
"""
import logging
from email.mime.image import MIMEImage

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

logger = logging.getLogger(__name__)


class EmailAvecImagesIncorporees(EmailMultiAlternatives):
    """
    EmailMultiAlternatives dont les pieces jointes sont des images "inline"
    (referencees via cid: dans le HTML), pas des pieces jointes classiques.
    Django construit toujours un conteneur multipart/mixed des qu'il y a des
    pieces jointes (EmailMessage._add_attachments) ; l'ancien attribut
    mixed_subtype qui permettait de le forcer en multipart/related a ete
    retire (RemovedInDjango70Warning : "no longer supports the undocumented
    mixed_subtype attribute"). On obtient le meme resultat en reetiquetant
    le conteneur une fois construit : la structure (alternative texte/HTML
    en premiere partie, image ensuite) est deja celle qu'attend
    multipart/related, seul le sous-type de l'en-tete Content-Type doit
    changer.
    """

    def message(self, *args, **kwargs):
        msg = super().message(*args, **kwargs)
        if self.attachments and msg.get_content_type() == "multipart/mixed":
            msg.set_type("multipart/related")
        return msg

COULEUR_APPROUVEE = "#1F7A4D"
COULEUR_REFUSEE = "#A32424"


def _logo_embarque(parametres):
    """
    Renvoie (cid, MIMEImage) pour le logo de l'etablissement, ou (None, None)
    si aucun logo n'est configure ou que le fichier est illisible. Repli
    automatique sur le logo par defaut si necessaire.
    """
    if parametres and parametres.logo:
        try:
            parametres.logo.open("rb")
            donnees = parametres.logo.read()
            parametres.logo.close()
            image = MIMEImage(donnees)
            image.add_header("Content-ID", "<logo_ecole>")
            image.add_header("Content-Disposition", "inline", filename="logo.png")
            return "logo_ecole", image
        except Exception:
            logger.exception("Impossible de lire le logo de l'établissement pour l'email")

    # Repli automatique sur le logo par defaut de l'etablissement
    for chemin in [
        settings.BASE_DIR / "static" / "frontend" / "logo-ecole-defaut.png",
        settings.BASE_DIR / "static" / "img" / "logo-ecole-defaut.png",
    ]:
        if chemin.exists():
            try:
                with open(chemin, "rb") as f:
                    donnees = f.read()
                image = MIMEImage(donnees)
                image.add_header("Content-ID", "<logo_ecole>")
                image.add_header("Content-Disposition", "inline", filename="logo.png")
                return "logo_ecole", image
            except Exception:
                pass

    return None, None


def _envoyer_email_html(gabarit, contexte, sujet, texte_brut, destinataire):
    if not destinataire:
        return False, "Aucun destinataire fourni"
    import datetime
    from .models import Parametres

    parametres = Parametres.charger()
    logo_cid, image_logo = _logo_embarque(parametres)

    nom_ecole = parametres.nom_ecole or "Complexe Scolaire Magnificat"
    adresse = parametres.adresse or "Adidogomé - Cacaveli, 08 BP 80213 Lomé 08, Togo"
    telephone = parametres.telephone or "(+228) 92 19 02 56 / 92 63 55 85 / 99 48 88 21"
    email_ecole = parametres.email or "collegemagnificat2024@gmail.com"
    platform_url = getattr(settings, "PLATFORM_URL", "https://gestion-scolaire-magnificat-vcov.onrender.com/app/")

    contexte_enrichi = {
        "nom_ecole": nom_ecole,
        "devise": "Discipline • Travail • Succès",
        "cycles": "Maternelle • Primaire • Collège • Lycée",
        "description_ecole": (
            "Établissement d'enseignement général d'excellence dédié à la formation intégrale, "
            "à la réussite scolaire et à l'innovation pédagogique moderne au Togo."
        ),
        "adresse": adresse,
        "telephone": telephone,
        "email_ecole": email_ecole,
        "platform_url": platform_url,
        "logo_cid": logo_cid,
        "annee_en_cours": datetime.datetime.now().year,
    }
    contexte_enrichi.update(contexte)

    try:
        html = render_to_string(gabarit, contexte_enrichi)

        # Passerelle HTTPS automatique pour contourner le blocage du port 587 sur Render Gratuit
        from decouple import config
        resend_key = config("RESEND_API_KEY", default="").strip()
        brevo_key = config("BREVO_API_KEY", default="").strip()

        if resend_key:
            import json, urllib.request
            req = urllib.request.Request(
                "https://api.resend.com/emails",
                headers={
                    "Authorization": f"Bearer {resend_key}",
                    "Content-Type": "application/json",
                    "User-Agent": "Magnificat-App/1.0",
                },
                data=json.dumps({
                    "from": "Complexe Scolaire Magnificat <onboarding@resend.dev>",
                    "to": [destinataire],
                    "subject": sujet,
                    "html": html,
                    "text": texte_brut,
                }).encode("utf-8"),
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                return True, None

        if brevo_key:
            import json, urllib.request
            sender_email = getattr(settings, "EMAIL_HOST_USER", "")
            req = urllib.request.Request(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "api-key": brevo_key,
                    "Content-Type": "application/json",
                    "User-Agent": "Magnificat-App/1.0",
                },
                data=json.dumps({
                    "sender": {"name": nom_ecole, "email": sender_email},
                    "to": [{"email": destinataire}],
                    "subject": sujet,
                    "htmlContent": html,
                    "textContent": texte_brut,
                }).encode("utf-8"),
            )
            with urllib.request.urlopen(req, timeout=15) as r:
                return True, None

        # Mode SMTP standard (port 587 / 465) ou console
        email = EmailAvecImagesIncorporees(sujet, texte_brut, settings.DEFAULT_FROM_EMAIL, [destinataire])
        email.attach_alternative(html, "text/html")
        if image_logo is not None:
            email.attach(image_logo)
        email.send(fail_silently=False)
        return True, None
    except Exception as e:
        msg_err = str(e)
        if "Network is unreachable" in msg_err or "101" in msg_err:
            msg_err = (
                "Le plan gratuit de Render bloque les connexions SMTP sortantes (port 587). "
                "L'envoi direct fonctionne en local sur votre PC ou via une clé API gratuite Brevo/Resend en HTTPS."
            )
        logger.exception("Échec de l'envoi d'un email à %s : %s", destinataire, msg_err)
        return False, msg_err


def envoyer_email_demande_approuvee(demande):
    prenom = demande.first_name or demande.username_souhaite
    type_compte_label = demande.get_type_compte_display()
    platform_url = getattr(settings, "PLATFORM_URL", "https://gestion-scolaire-magnificat-vcov.onrender.com/app/")
    texte_brut = (
        f"Bonjour {prenom},\n\n"
        f"Votre demande d'accès à l'espace {type_compte_label} du Complexe Scolaire Magnificat a été approuvée par l'administration.\n"
        f"Votre compte est desormais actif. Connectez-vous avec le nom d'utilisateur et le "
        f"mot de passe que vous avez choisis lors de votre demande.\n\n"
        f"Nom d'utilisateur : {demande.username_souhaite}\n"
        f"Accéder à la plateforme : {platform_url}\n\n"
        f"Contacts : (+228) 92 19 02 56 / 92 63 55 85 / 99 48 88 21\n"
        f"Email : collegemagnificat2024@gmail.com\n\n"
        f"Cordialement,\nComplexe Scolaire Magnificat"
    )
    return _envoyer_email_html(
        "comptes/emails/demande_approuvee.html",
        {"prenom": prenom, "type_compte_label": type_compte_label, "username": demande.username_souhaite, "couleur_bandeau": COULEUR_APPROUVEE},
        "Votre compte a été créé - Complexe Scolaire Magnificat",
        texte_brut,
        demande.email,
    )


def envoyer_email_demande_refusee(demande):
    prenom = demande.first_name or demande.username_souhaite
    type_compte_label = demande.get_type_compte_display()
    motif_ligne = ("\n\nMotif indique par l'administration : " + demande.motif_refus) if demande.motif_refus else ""
    texte_brut = (
        f"Bonjour {prenom},\n\n"
        f"Nous vous informons que votre demande d'accès à l'espace {type_compte_label} "
        f"n'a pas été retenue par l'administration.{motif_ligne}\n\n"
        f"Pour toute question, veuillez contacter directement l'établissement :\n"
        f"Téléphone : (+228) 92 19 02 56 / 92 63 55 85 / 99 48 88 21\n"
        f"Email : collegemagnificat2024@gmail.com\n\n"
        f"Cordialement,\nComplexe Scolaire Magnificat"
    )
    return _envoyer_email_html(
        "comptes/emails/demande_refusee.html",
        {"prenom": prenom, "type_compte_label": type_compte_label, "motif": demande.motif_refus, "couleur_bandeau": COULEUR_REFUSEE},
        "Votre demande d'accès - Complexe Scolaire Magnificat",
        texte_brut,
        demande.email,
    )


def envoyer_email_mot_de_passe_oublie(utilisateur, lien):
    prenom = utilisateur.first_name or utilisateur.username
    texte_brut = (
        f"Bonjour {prenom},\n\n"
        f"Vous avez demandé un nouveau mot de passe pour le compte {utilisateur.username}.\n"
        f"Ouvrez ce lien pour le choisir (valable une heure, une seule fois) :\n{lien}\n\n"
        f"Si vous n'avez rien demandé, ignorez ce message : votre mot de passe reste le même."
    )
    return _envoyer_email_html(
        "comptes/emails/mot_de_passe_oublie.html",
        {"prenom": prenom, "username": utilisateur.username, "lien": lien, "couleur_bandeau": "#1E3A8A"},
        "Choisir un nouveau mot de passe",
        texte_brut,
        utilisateur.email,
    )


def envoyer_email_alerte_compte(adresse, prenom, username, mot_de_passe, email, moment):
    if mot_de_passe and email:
        sujet, quoi = "Votre compte a été modifié", "Le mot de passe et l'adresse e-mail ont été modifiés"
    elif email:
        sujet, quoi = "Votre adresse e-mail a été modifiée", "L'adresse e-mail a été remplacée par une autre"
    else:
        sujet, quoi = "Votre mot de passe a été modifié", "Le mot de passe a été modifié"
    conseil = "appelez l'école tout de suite : quelqu'un utilise peut-être votre compte."
    if not email:  # si l'adresse a change, le lien partirait a la nouvelle
        conseil = "choisissez vite un autre mot de passe avec « Mot de passe oublié ? », puis appelez l'école."
    quand = f"{moment:%d/%m/%Y à %H:%M}"
    return _envoyer_email_html(
        "comptes/emails/alerte_compte.html",
        {
            "prenom": prenom, "username": username, "quoi": quoi, "quand": quand,
            "conseil": conseil, "sujet": sujet, "couleur_bandeau": "#1E3A8A",
        },
        sujet,
        f"Bonjour {prenom},\n\nCompte : {username}\n{quoi} le {quand} (heure de Lomé).\n\n"
        f"Si c'est bien vous, ou si vous l'avez demandé à l'école, vous n'avez rien à faire.\n"
        f"Sinon, {conseil}",
        adresse,
    )
