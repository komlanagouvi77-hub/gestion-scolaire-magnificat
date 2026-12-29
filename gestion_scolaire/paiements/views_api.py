import uuid
from decimal import Decimal

from rest_framework import viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework import serializers
from drf_spectacular.utils import extend_schema, inline_serializer
from django.conf import settings
from django.db import transaction as transaction_bdd
from django.shortcuts import get_object_or_404
from django.http import HttpResponse

from comptes.models import Parametres
from scolarite.models import Classe, Eleve
from .models import FraisScolarite, Paiement, TransactionEnLigne
from .serializers import FraisScolariteSerializer, PaiementSerializer
from .passerelles import STATUT_APPROUVE, STATUT_ECHOUE, obtenir_gestionnaire_paiement


class PaiementViewSet(viewsets.ModelViewSet):
    """
    Un Administrateur voit et gere tous les paiements (creation, modification,
    suppression). Un Parent voit uniquement les paiements de ses propres
    enfants, en LECTURE SEULE (il ne doit jamais pouvoir enregistrer ou
    modifier un paiement lui-meme, ce serait une faille de securite : un
    parent pourrait sinon se declarer "a jour" sans avoir reellement paye).
    Un Enseignant n'a pas acces aux paiements (donnee sensible hors de son role).
    """

    serializer_class = PaiementSerializer

    def get_queryset(self):
        utilisateur = self.request.user
        if hasattr(utilisateur, "administrateur"):
            return Paiement.objects.select_related("eleve")
        if hasattr(utilisateur, "parent"):
            return Paiement.objects.select_related("eleve").filter(eleve__in=utilisateur.parent.eleves.all())
        return Paiement.objects.none()

    def _verifier_administrateur(self):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut enregistrer ou modifier un paiement.")

    def create(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().destroy(request, *args, **kwargs)

    def perform_create(self, serializer):
        self._verifier_administrateur()
        serializer.save(enregistre_par=self.request.user)

    def perform_update(self, serializer):
        self._verifier_administrateur()
        serializer.save()

    def perform_destroy(self, instance):
        self._verifier_administrateur()
        instance.delete()

    @action(detail=True, methods=["get"], url_path="recu-pdf")
    def recu_pdf(self, request, pk=None):
        """
        Telecharge le recu officiel du paiement genere par ReportLab au format PDF.
        Accessible a l'Administrateur et au Parent concerne.
        """
        paiement = self.get_object()
        from .pdf import generer_pdf_recu_paiement
        pdf_bytes = generer_pdf_recu_paiement(paiement)
        nom_eleve = (str(paiement.eleve.nom) if paiement.eleve else "recu").replace(" ", "_")
        nom_fichier = f"recu_paiement_{nom_eleve}_{paiement.id}.pdf"
        reponse = HttpResponse(pdf_bytes, content_type="application/pdf")
        reponse["Content-Disposition"] = f'attachment; filename="{nom_fichier}"'
        return reponse



class FraisScolariteViewSet(viewsets.ModelViewSet):
    """
    Montant du par classe et par tranche. Lecture et ecriture reservees a
    l'Administrateur (un enseignant ou un parent n'a pas a definir ou
    consulter isolement les frais fixes par l'etablissement ; la situation
    de son propre enfant est deja accessible via l'endpoint /situation/).
    """

    queryset = FraisScolarite.objects.select_related("classe").all()
    serializer_class = FraisScolariteSerializer
    permission_classes = [IsAuthenticated]

    def _verifier_administrateur(self):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut gérer les frais de scolarité.")

    def list(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().list(request, *args, **kwargs)

    def create(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().create(request, *args, **kwargs)

    def update(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().update(request, *args, **kwargs)

    def partial_update(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().partial_update(request, *args, **kwargs)

    def destroy(self, request, *args, **kwargs):
        self._verifier_administrateur()
        return super().destroy(request, *args, **kwargs)


@extend_schema(responses=inline_serializer(name="SituationFinanciere", fields={
    "classe": inline_serializer(name="ClasseSituationFinanciere", fields={
        "id": serializers.IntegerField(), "nom": serializers.CharField(),
    }),
    "tranche_choices": serializers.ListField(child=inline_serializer(
        name="ChoixTrancheFinanciere", fields={
            "valeur": serializers.CharField(), "libelle": serializers.CharField(),
        },
    )),
    "lignes": serializers.ListField(child=inline_serializer(
        name="LigneSituationFinanciere", fields={
            "eleve_id": serializers.IntegerField(), "eleve_nom": serializers.CharField(),
            "tranches": serializers.ListField(child=inline_serializer(
                name="DetailTrancheFinanciere", fields={
                    "tranche": serializers.CharField(), "libelle": serializers.CharField(),
                    "du": serializers.CharField(), "paye": serializers.CharField(),
                    "reste": serializers.CharField(),
                },
            )),
            "total_du": serializers.CharField(), "total_paye": serializers.CharField(),
            "total_reste": serializers.CharField(),
        },
    )),
}))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def situation_financiere(request, classe_id):
    """
    Pour une classe donnee : pour chaque eleve et chaque tranche, le
    montant du, le montant deja paye et le reste a payer. Reserve a
    l'Administrateur - reprend exactement la meme logique de calcul que
    l'ancienne vue Django (paiements.views.situation_financiere_view),
    afin qu'aucun ecart de calcul n'existe entre les deux interfaces.
    """
    if not hasattr(request.user, "administrateur"):
        return Response({"detail": "Seul un administrateur peut consulter la situation financière."}, status=403)

    classe = get_object_or_404(Classe, pk=classe_id)
    frais_par_tranche = {f.tranche: f.montant_du for f in FraisScolarite.objects.filter(classe=classe)}
    eleves = Eleve.objects.filter(classe=classe).order_by("nom", "prenom").prefetch_related("paiements")

    lignes = []
    for eleve in eleves:
        paiements_eleve = eleve.paiements.all()
        detail_tranches = []
        total_du = Decimal("0")
        total_paye = Decimal("0")
        for tranche, libelle in FraisScolarite.TRANCHE_CHOICES:
            du = frais_par_tranche.get(tranche, Decimal("0"))
            paye = sum((p.montant for p in paiements_eleve if p.tranche == tranche), Decimal("0"))
            total_du += du
            total_paye += paye
            detail_tranches.append({
                "tranche": tranche, "libelle": libelle,
                "du": str(du), "paye": str(paye), "reste": str(du - paye),
            })
        lignes.append({
            "eleve_id": eleve.id, "eleve_nom": str(eleve),
            "tranches": detail_tranches,
            "total_du": str(total_du), "total_paye": str(total_paye), "total_reste": str(total_du - total_paye),
        })

    return Response({
        "classe": {"id": classe.id, "nom": str(classe)},
        "tranche_choices": [{"valeur": v, "libelle": l} for v, l in FraisScolarite.TRANCHE_CHOICES],
        "lignes": lignes,
    })


def _enregistrer_paiement(transaction_id, prefixe):
    """
    Cree le Paiement officiel d'une transaction confirmee, une seule fois :
    la ligne est verrouillee pour que le parent et le webhook, arrivant en
    meme temps, ne puissent pas generer deux paiements.
    """
    with transaction_bdd.atomic():
        tx = TransactionEnLigne.objects.select_for_update().get(pk=transaction_id)
        if tx.paiement_genere_id is None and tx.statut != TransactionEnLigne.STATUT_APPROUVEE:
            tx.paiement_genere = Paiement.objects.create(
                eleve=tx.eleve,
                tranche=tx.tranche,
                montant=tx.montant,
                mode_paiement="mobile_money",
                reference=f"{prefixe}-{tx.reference_interne}",
                annee_scolaire=Parametres.charger().annee_scolaire_active,
                enregistre_par=tx.initie_par,
            )
            tx.statut = TransactionEnLigne.STATUT_APPROUVEE
            tx.save()
        return tx


@extend_schema(
    request=inline_serializer(
        name="InitierPaiementMobileMoneyRequest",
        fields={
            "eleve_id": serializers.IntegerField(),
            "tranche": serializers.IntegerField(),
            "montant": serializers.CharField(),
            "operateur": serializers.ChoiceField(choices=["tmoney", "flooz"]),
            "telephone": serializers.CharField(),
        },
    ),
    responses=inline_serializer(
        name="InitierPaiementMobileMoneyResponse",
        fields={
            "succes": serializers.BooleanField(),
            "reference": serializers.CharField(),
            "montant": serializers.CharField(),
            "operateur": serializers.CharField(),
            "operateur_nom": serializers.CharField(),
            "telephone": serializers.CharField(),
            "fedapay_url": serializers.CharField(allow_null=True),
            "mode_demo": serializers.BooleanField(),
            "instructions": serializers.CharField(),
        },
    ),
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def initier_paiement_mobile_money(request):
    """
    Initie un paiement Mobile Money (T-Money ou Flooz).
    Accessible a l'Administrateur et aux Parents (pour leurs enfants).
    Transmet la demande a la passerelle configuree. Sans passerelle, seul le
    mode demonstration explicite (PAIEMENT_MODE_DEMO) permet de continuer.
    """
    utilisateur = request.user
    donnees = request.data

    eleve_id = donnees.get("eleve_id")
    tranche = donnees.get("tranche")
    montant_str = donnees.get("montant")
    operateur = str(donnees.get("operateur", "tmoney")).lower().strip()
    telephone = str(donnees.get("telephone", "")).strip().replace(" ", "").replace("-", "")

    if not eleve_id or not tranche or not montant_str:
        return Response({"detail": "Élève, tranche et montant sont requis."}, status=400)

    try:
        montant = Decimal(str(montant_str))
        if montant <= 0:
            return Response({"detail": "Le montant doit être supérieur à 0 FCFA."}, status=400)
        if montant != montant.to_integral_value() or montant > Decimal("99999999"):
            return Response({"detail": "Le montant doit être un nombre entier de FCFA."}, status=400)
    except Exception:
        return Response({"detail": "Montant invalide."}, status=400)

    try:
        tranche = int(tranche)
    except (TypeError, ValueError):
        tranche = None
    if tranche not in dict(FraisScolarite.TRANCHE_CHOICES):
        return Response({"detail": "Tranche invalide : choisissez 1, 2 ou 3."}, status=400)
    if operateur not in dict(TransactionEnLigne.OPERATEUR_CHOICES):
        return Response({"detail": "Opérateur invalide : choisissez T-Money ou Flooz."}, status=400)

    eleve = get_object_or_404(Eleve, pk=eleve_id)

    # Verification de securite : un parent ne peut payer que pour ses propres enfants
    if hasattr(utilisateur, "parent"):
        if not utilisateur.parent.eleves.filter(pk=eleve.pk).exists():
            raise PermissionDenied("Vous ne pouvez initier de paiement que pour vos propres enfants.")
    elif not hasattr(utilisateur, "administrateur"):
        raise PermissionDenied("Seul un parent ou un administrateur peut initier un paiement.")

    # Validation du numero togolais (+228 ou 8 chiffres)
    if not telephone:
        return Response({"detail": "Le numéro de téléphone Mobile Money est obligatoire."}, status=400)

    clean_tel = telephone
    if clean_tel.startswith("+228"):
        clean_tel = clean_tel[4:]
    elif clean_tel.startswith("00228"):
        clean_tel = clean_tel[5:]
    if len(clean_tel) != 8 or not clean_tel.isdigit():
        return Response({"detail": "Le numéro de téléphone doit comporter 8 chiffres togolais (ex: 90123456)."}, status=400)

    # Generation de la reference unique de transaction
    code_alea = uuid.uuid4().hex[:12].upper()
    prefixe_op = "TM" if operateur == "tmoney" else "FL"
    ref_interne = f"TX-{prefixe_op}-{code_alea}"

    passerelle = obtenir_gestionnaire_paiement()
    fedapay_url = None
    ref_passerelle = ""
    mode_demo = passerelle is None and settings.PAIEMENT_MODE_DEMO

    if passerelle is None and not mode_demo:
        return Response(
            {"detail": "Le paiement en ligne n'est pas encore activé. Merci de régler auprès de l'établissement."},
            status=503,
        )

    if passerelle:
        description_tx = f"Scolarite {eleve.nom} {eleve.prenom} - T{tranche}"
        reponse = passerelle.initier_paiement(
            reference=ref_interne,
            montant=montant,
            operateur=operateur,
            telephone=clean_tel,
            description=description_tx,
        )
        if not reponse.succes:
            return Response(
                {"detail": "L'opérateur n'a pas accepté la demande. Aucun paiement n'a été enregistré."},
                status=502,
            )
        ref_passerelle = reponse.reference_passerelle or ""
        fedapay_url = reponse.url_paiement

    TransactionEnLigne.objects.create(
        reference_interne=ref_interne,
        reference_passerelle=ref_passerelle,
        eleve=eleve,
        tranche=tranche,
        montant=montant,
        operateur=operateur,
        telephone=telephone,
        statut=TransactionEnLigne.STATUT_EN_ATTENTE,
        initie_par=utilisateur,
    )

    nom_op = "Togocom T-Money" if operateur == "tmoney" else "Moov Africa Flooz"
    return Response({
        "succes": True,
        "reference": ref_interne,
        "montant": str(montant),
        "operateur": operateur,
        "operateur_nom": nom_op,
        "telephone": telephone,
        "fedapay_url": fedapay_url,
        "mode_demo": mode_demo,
        "instructions": f"Demande transmise au +228 {clean_tel}. Veuillez valider la transaction de {int(montant):,} FCFA avec votre code secret {nom_op}.",
    })


@extend_schema(
    request=inline_serializer(
        name="ValiderPaiementMobileMoneyRequest",
        fields={"reference": serializers.CharField()},
    ),
    responses=inline_serializer(
        name="ValiderPaiementMobileMoneyResponse",
        fields={
            "succes": serializers.BooleanField(),
            "statut": serializers.CharField(),
            "message": serializers.CharField(),
            "paiement_id": serializers.IntegerField(required=False),
            "reference": serializers.CharField(),
            "eleve_nom": serializers.CharField(required=False),
            "montant": serializers.CharField(required=False),
            "tranche": serializers.IntegerField(required=False),
        },
    ),
)
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def valider_paiement_mobile_money(request):
    """
    Demande au serveur de verifier un paiement Mobile Money. Le Paiement
    officiel (et donc le recu) n'est cree que si l'operateur confirme : la
    seule parole du navigateur ne suffit jamais. Reserve au parent de l'eleve
    et a l'Administrateur.
    """
    reference = request.data.get("reference")
    if not reference:
        return Response({"detail": "Référence de transaction requise."}, status=400)

    transaction = get_object_or_404(TransactionEnLigne, reference_interne=reference)

    utilisateur = request.user
    if hasattr(utilisateur, "parent"):
        if not utilisateur.parent.eleves.filter(pk=transaction.eleve_id).exists():
            raise PermissionDenied("Cette transaction ne concerne pas l'un de vos enfants.")
    elif not hasattr(utilisateur, "administrateur"):
        raise PermissionDenied("Seul un parent ou un administrateur peut valider un paiement.")

    if transaction.statut != TransactionEnLigne.STATUT_APPROUVEE:
        passerelle = obtenir_gestionnaire_paiement()
        if passerelle is not None:
            statut = passerelle.verifier_statut(transaction)
            prefixe = transaction.operateur.upper()
        elif settings.PAIEMENT_MODE_DEMO:
            statut = STATUT_APPROUVE
            prefixe = f"DEMO-{transaction.operateur.upper()}"
        else:
            return Response({"detail": "Le paiement en ligne n'est pas encore activé."}, status=503)

        if statut == STATUT_ECHOUE:
            transaction.statut = TransactionEnLigne.STATUT_ECHOUEE
            transaction.save(update_fields=["statut", "date_mise_a_jour"])
            return Response({"detail": "Le paiement a été refusé, annulé ou a expiré. Aucun montant n'a été enregistré."}, status=400)
        if statut != STATUT_APPROUVE:
            return Response({
                "succes": False,
                "statut": "en_attente",
                "message": "L'opérateur n'a pas encore confirmé ce paiement. Validez-le sur votre téléphone, puis réessayez.",
                "reference": transaction.reference_interne,
            }, status=202)
        transaction = _enregistrer_paiement(transaction.pk, prefixe)

    return Response({
        "succes": True,
        "statut": "approuvee",
        "message": f"Paiement de {int(transaction.montant):,} FCFA confirme par {transaction.get_operateur_display()} !",
        "paiement_id": transaction.paiement_genere_id,
        "reference": transaction.reference_interne,
        "eleve_nom": str(transaction.eleve),
        "montant": str(transaction.montant),
        "tranche": transaction.tranche,
    })


@extend_schema(
    request=inline_serializer(
        name="WebhookPaiementRequest",
        fields={"identifier": serializers.CharField(required=False), "status": serializers.CharField(required=False)},
    ),
    responses=inline_serializer(
        name="WebhookPaiementResponse",
        fields={"succes": serializers.BooleanField(), "statut": serializers.CharField()},
    ),
)
@api_view(["POST"])
@permission_classes([AllowAny])
def webhook_fedapay(request):
    """
    Webhook public appele par les agregateurs :
    - PayGate Global Togo (identifier, tx_reference)
    - FedaPay UEMOA (entity.id)

    N'importe qui peut appeler cette adresse : son contenu sert UNIQUEMENT a
    retrouver la transaction. Le serveur interroge ensuite lui-meme
    l'operateur, et n'enregistre le paiement que si celui-ci le confirme.
    """
    corps = request.data if isinstance(request.data, dict) else {}
    entite = corps.get("entity") if isinstance(corps.get("entity"), dict) else {}

    transaction = None
    if corps.get("identifier"):
        transaction = TransactionEnLigne.objects.filter(reference_interne=str(corps["identifier"])).first()
    elif entite.get("id"):
        transaction = TransactionEnLigne.objects.filter(reference_passerelle=str(entite["id"])).first()

    passerelle = obtenir_gestionnaire_paiement()
    if (
        transaction is not None
        and passerelle is not None
        and transaction.statut != TransactionEnLigne.STATUT_APPROUVEE
        and passerelle.verifier_statut(transaction) == STATUT_APPROUVE
    ):
        _enregistrer_paiement(transaction.pk, transaction.operateur.upper())
        return Response({"succes": True, "statut": "approuvee"})

    return Response({"succes": True, "statut": "recu"})
