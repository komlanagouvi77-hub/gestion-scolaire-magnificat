from django.urls import include, path
from django.utils.csp import CSP
from django.views.decorators.csp import csp_override
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from rest_framework import routers

from comptes.mot_de_passe_oublie import choisir, demander, modifier_mon_email
from comptes.views_api import (
    DemandeCongeViewSet,
    DemandeInscriptionViewSet,
    EnseignantViewSet,
    ParentViewSet,
    changer_mot_de_passe,
    connexion_securisee_view,
    deconnexion,
    identite_publique_ecole,
    parametres_ecole,
    qui_suis_je,
    telecharger_sauvegarde,
    tester_envoi_email,
)
from communication.views_api import (
    AnnonceViewSet, EvenementViewSet, MessageViewSet, contacts_messagerie, etat_messagerie, marquer_discussion_lue,
)
from paiements.views_api import (
    FraisScolariteViewSet,
    PaiementViewSet,
    initier_paiement_mobile_money,
    situation_financiere,
    valider_paiement_mobile_money,
    webhook_fedapay,
)
from scolarite.views_api import (
    AbsenceViewSet,
    BulletinViewSet,
    ClasseViewSet,
    CoursViewSet,
    EleveViewSet,
    MatiereViewSet,
    NoteViewSet,
    ObservationViewSet,
    exporter_classe_csv,
    importer_eleves_csv,
    statistiques_globales_view,
    suivi_saisie_notes,
)

router = routers.DefaultRouter()
router.register(r"classes", ClasseViewSet, basename="classe")
router.register(r"matieres", MatiereViewSet, basename="matiere")
router.register(r"eleves", EleveViewSet, basename="eleve")
router.register(r"notes", NoteViewSet, basename="note")
router.register(r"absences", AbsenceViewSet, basename="absence")
router.register(r"bulletins", BulletinViewSet, basename="bulletin")
router.register(r"cours", CoursViewSet, basename="cours")
router.register(r"observations", ObservationViewSet, basename="observation")
router.register(r"paiements", PaiementViewSet, basename="paiement")
router.register(r"frais-scolarite", FraisScolariteViewSet, basename="frais-scolarite")
router.register(r"annonces", AnnonceViewSet, basename="annonce")
router.register(r"evenements", EvenementViewSet, basename="evenement")
router.register(r"messages", MessageViewSet, basename="message")
router.register(r"enseignants", EnseignantViewSet, basename="enseignant")
router.register(r"parents", ParentViewSet, basename="parent")
router.register(r"demandes-acces", DemandeInscriptionViewSet, basename="demande-acces")
router.register(r"conges", DemandeCongeViewSet, basename="conge")

# Ces deux pages techniques chargent leur outil depuis cdn.jsdelivr.net.
documentation = csp_override({
    "default-src": [CSP.SELF],
    "script-src": [CSP.SELF, CSP.UNSAFE_INLINE, "https://cdn.jsdelivr.net"],
    "style-src": [CSP.SELF, CSP.UNSAFE_INLINE, "https://cdn.jsdelivr.net", "https://fonts.googleapis.com"],
    "font-src": [CSP.SELF, "https://fonts.gstatic.com"],
    "img-src": [CSP.SELF, "data:", "https://cdn.jsdelivr.net", "https://cdn.redoc.ly"],
    "worker-src": [CSP.SELF, "blob:"],
    "object-src": [CSP.NONE],
    "base-uri": [CSP.SELF],
    "frame-ancestors": [CSP.NONE],
})

urlpatterns = [
    # POST username/password ici -> recoit un token avec protection anti-brute-force
    path("token/", connexion_securisee_view, name="api_token_auth"),
    # Identite et role de l'utilisateur connecte (pour adapter le frontend)
    path("whoami/", qui_suis_je, name="qui_suis_je"),
    # Annule le jeton sur le serveur
    path("deconnexion/", deconnexion, name="api_deconnexion"),
    # Mot de passe oublie (sans connexion), et adresse e-mail qui recoit le lien
    path("mot-de-passe-oublie/", demander, name="mot_de_passe_oublie"),
    path("nouveau-mot-de-passe/", choisir, name="nouveau_mot_de_passe"),
    path("mon-email/", modifier_mon_email, name="mon_email"),
    # Changement de son propre mot de passe (tous les roles)
    path("mot-de-passe/", changer_mot_de_passe, name="changer_mot_de_passe"),
    # Copie complete des donnees de l'ecole (Administrateur)
    path("sauvegarde/", telecharger_sauvegarde, name="telecharger_sauvegarde"),
    # Configuration de l'etablissement (nom, logo, annee scolaire active...)
    path("parametres/", parametres_ecole, name="parametres_ecole"),
    # Nom + logo de l'ecole, accessible SANS connexion (ecran de connexion)
    path("identite-publique/", identite_publique_ecole, name="identite_publique_ecole"),
    # Suivi de la saisie des notes par enseignant/classe/matiere (Administrateur)
    path("suivi-saisie/", suivi_saisie_notes, name="suivi_saisie_notes"),
    # Diagnostic d'envoi d'e-mail officiel (Administrateur)
    path("tester-email/", tester_envoi_email, name="tester_email"),
    # Import en masse d'eleves depuis un fichier CSV (Administrateur)
    path("eleves/importer-csv/", importer_eleves_csv, name="importer_eleves_csv"),
    # Correspondants valides pour la messagerie (Enseignant <-> Parent)
    path("messagerie/contacts/", contacts_messagerie, name="contacts_messagerie"),
    path("messagerie/etat/", etat_messagerie, name="etat_messagerie"),
    path("messagerie/lue/", marquer_discussion_lue, name="marquer_discussion_lue"),
    # Situation financiere (du/paye/reste par eleve et par tranche) d'une classe
    path("paiements/situation/<int:classe_id>/", situation_financiere, name="situation_financiere"),
    # Paiements en ligne Mobile Money (T-Money / Flooz)
    path("paiements/mobile-money/initier/", initier_paiement_mobile_money, name="initier_mobile_money"),
    path("paiements/mobile-money/valider/", valider_paiement_mobile_money, name="valider_mobile_money"),
    path("paiements/mobile-money/webhook/", webhook_fedapay, name="webhook_fedapay"),
    # Statistiques globales de l'etablissement (KPIs, effectifs, finances, absences)
    path("statistiques/globales/", statistiques_globales_view, name="statistiques_globales"),
    # Export CSV d'une classe (liste des eleves et contacts parents pour Excel)
    path("classes/<int:classe_id>/exporter-csv/", exporter_classe_csv, name="exporter_classe_csv"),
    # Documentation interactive de l'API
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", documentation(SpectacularSwaggerView.as_view(url_name="schema")), name="swagger-ui"),
    path("redoc/", documentation(SpectacularRedocView.as_view(url_name="schema")), name="redoc"),
    path("", include(router.urls)),
]


def custom_api_exception_handler(exc, context):
    """
    Gestionnaire global d'exceptions pour l'API REST :
    Garantit que TOUTE exception (y compris 500 inattendue) renvoie toujours
    du JSON structure plutot qu'une page HTML brute, pour eviter le crash
    'Unexpected token < is not valid JSON' dans le frontend React.
    """
    from rest_framework.views import exception_handler
    from rest_framework.response import Response
    import logging
    import uuid

    response = exception_handler(exc, context)
    if response is None:
        # Le detail technique va dans les journaux du serveur, jamais au client.
        # Le code permet a l'administrateur de retrouver l'erreur correspondante.
        code = uuid.uuid4().hex[:8].upper()
        logging.getLogger("django.request").error("Exception API non capturee [%s]", code, exc_info=exc)
        return Response(
            {
                "detail": f"Une erreur interne est survenue. Reessayez plus tard ou communiquez ce code a l'administration : {code}.",
                "code_erreur": code,
            },
            status=500,
        )
    return response