from datetime import timedelta

from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated, IsAuthenticatedOrReadOnly
from rest_framework.response import Response
from rest_framework import serializers
from drf_spectacular.utils import extend_schema, inline_serializer

from comptes.models import Enseignant
from scolarite.permissions import EstAdministrateurOuLectureSeule
from .models import Annonce, Evenement, Message
from .serializers import AnnonceSerializer, EvenementSerializer, MessageSerializer
from .views import _nom, contacts_possibles, peut_ecrire


class AnnonceViewSet(viewsets.ModelViewSet):
    """
    Tout utilisateur connecte voit les annonces qui le concernent
    (tous / enseignants / parents selon son role).
    Les visiteurs publics (WordPress vitrine) voient les annonces publiques ("tous").
    Seul un Administrateur peut creer/modifier/supprimer une annonce.
    """

    serializer_class = AnnonceSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def get_queryset(self):
        utilisateur = self.request.user
        if hasattr(utilisateur, "administrateur"):
            return Annonce.objects.select_related("auteur")
        if hasattr(utilisateur, "enseignant"):
            return Annonce.objects.select_related("auteur").filter(destinataires__in=["tous", "enseignants"])
        if hasattr(utilisateur, "parent"):
            return Annonce.objects.select_related("auteur").filter(destinataires__in=["tous", "parents"])
        return Annonce.objects.select_related("auteur").filter(destinataires="tous")

    def perform_create(self, serializer):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut publier une annonce.")
        serializer.save(auteur=self.request.user)

    def perform_update(self, serializer):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut modifier une annonce.")
        serializer.save()

    def perform_destroy(self, instance):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut supprimer une annonce.")
        instance.delete()


class EvenementViewSet(viewsets.ModelViewSet):
    """
    Calendrier scolaire officiel (vacances, rentrées, examens, congés).
    Lecture publique : accessible aux visiteurs WordPress, parents et enseignants.
    Écriture : réservée aux Administrateurs.
    """

    queryset = Evenement.objects.all().order_by("date_debut")
    serializer_class = EvenementSerializer
    permission_classes = [IsAuthenticatedOrReadOnly]

    def perform_create(self, serializer):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut ajouter un événement.")
        serializer.save(cree_par=self.request.user)

    def perform_update(self, serializer):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut modifier un événement.")
        serializer.save()

    def perform_destroy(self, instance):
        if not hasattr(self.request.user, "administrateur"):
            raise PermissionDenied("Seul un administrateur peut supprimer un événement.")
        instance.delete()


DELAI_SUPPRESSION = timedelta(days=2)


class MessageViewSet(viewsets.ModelViewSet):
    """
    Messagerie Parent <-> Enseignant. Chaque utilisateur ne voit que les
    messages ou il est expediteur ou destinataire.
    """

    queryset = Message.objects.none()
    serializer_class = MessageSerializer

    def get_queryset(self):
        utilisateur = self.request.user
        return Message.objects.select_related("expediteur", "destinataire", "eleve__classe").filter(Q(expediteur=utilisateur) | Q(destinataire=utilisateur))

    def perform_create(self, serializer):
        utilisateur = self.request.user
        if not (hasattr(utilisateur, "parent") or hasattr(utilisateur, "enseignant")):
            raise PermissionDenied("La messagerie est réservée aux enseignants et aux parents.")
        donnees = serializer.validated_data
        if not peut_ecrire(utilisateur, donnees["destinataire"].pk, donnees["eleve"].pk):
            raise PermissionDenied("Cette personne n'est pas rattachée à cet élève.")
        cite = donnees.get("reponse_a")
        if cite and (
            cite.supprime or cite.eleve_id != donnees["eleve"].pk
            or {cite.expediteur_id, cite.destinataire_id} != {utilisateur.pk, donnees["destinataire"].pk}
        ):
            raise ValidationError({"reponse_a": "Ce message ne fait pas partie de la discussion."})
        serializer.save(expediteur=utilisateur, lu=False)

    def perform_update(self, serializer):
        """Un message envoye est definitif : seul son destinataire peut le marquer comme lu."""
        if serializer.instance.destinataire_id != self.request.user.pk:
            raise PermissionDenied("Un message envoyé ne peut plus être modifié.")
        if set(serializer.validated_data) - {"lu"}:
            raise PermissionDenied("Vous pouvez seulement marquer ce message comme lu.")
        serializer.save()

    def perform_destroy(self, instance):
        if instance.expediteur_id != self.request.user.pk:
            raise PermissionDenied("Seul l'expéditeur peut supprimer ce message.")
        if instance.date_envoi < timezone.now() - DELAI_SUPPRESSION:
            raise PermissionDenied("Ce message date de plus de deux jours : il ne peut plus être supprimé.")
        instance.contenu = ""
        instance.supprime = True
        instance.save(update_fields=["contenu", "supprime"])


def _verifier_messagerie(utilisateur):
    if not (hasattr(utilisateur, "parent") or hasattr(utilisateur, "enseignant")):
        raise PermissionDenied("Réservé aux enseignants et aux parents.")


@extend_schema(responses=inline_serializer(name="ContactsMessagerie", many=True, fields={
    "eleve": serializers.IntegerField(),
    "eleve_nom": serializers.CharField(),
    "classe": serializers.CharField(),
    "personnes": inline_serializer(name="PersonneMessagerie", many=True, fields={
        "id": serializers.IntegerField(), "nom": serializers.CharField(), "fonction": serializers.CharField(),
        "precision": serializers.CharField(),
    }),
}))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def contacts_messagerie(request):
    """Eleves concernes et, pour chacun, les personnes a qui l'on peut ecrire a son sujet."""
    _verifier_messagerie(request.user)

    def fonction(personne):
        if not isinstance(personne, Enseignant):
            return "Parent"
        return ", ".join(m.nom for m in personne.matieres.all()) or personne.specialite or "Enseignant"

    contacts = contacts_possibles(request.user)
    # Deux comptes au meme nom : on ajoute l'identifiant, sinon on ne sait pas a qui l'on ecrit.
    comptes_par_nom = {}
    for _, personnes in contacts:
        for p in personnes:
            comptes_par_nom.setdefault(_nom(p).lower(), set()).add(p.pk)

    def precision(personne):
        return f"compte {personne.username}" if len(comptes_par_nom[_nom(personne).lower()]) > 1 else ""

    return Response([
        {
            "eleve": eleve.pk,
            "eleve_nom": f"{eleve.nom} {eleve.prenom}",
            "classe": eleve.classe.nom if eleve.classe else "",
            "personnes": [{"id": p.pk, "nom": _nom(p), "fonction": fonction(p), "precision": precision(p)}
                          for p in personnes],
        }
        for eleve, personnes in contacts
    ])


@extend_schema(responses=inline_serializer(name="EtatMessagerie", fields={
    "non_lus": serializers.IntegerField(), "version": serializers.CharField(),
}))
@api_view(["GET"])
@permission_classes([IsAuthenticated])
def etat_messagerie(request):
    """
    Reponse tres legere, demandee regulierement par l'application : nombre de messages
    non lus, et une "version" qui change des qu'un message arrive, est lu ou est supprime.
    """
    _verifier_messagerie(request.user)
    moi = request.user.pk
    etat = Message.objects.filter(Q(expediteur=moi) | Q(destinataire=moi)).aggregate(
        dernier=Max("pk"), total=Count("pk"), lus=Count("pk", filter=Q(lu=True)), supprimes=Count("pk", filter=Q(supprime=True)),
        non_lus=Count("pk", filter=Q(destinataire=moi, lu=False)),
    )
    return Response({
        "non_lus": etat["non_lus"],
        "version": f"{etat['dernier'] or 0}-{etat['total']}-{etat['lus']}-{etat['supprimes']}",
    })


class DiscussionSerializer(serializers.Serializer):
    personne = serializers.IntegerField(min_value=1)
    eleve = serializers.IntegerField(min_value=1)


@extend_schema(request=DiscussionSerializer, responses=inline_serializer(
    name="DiscussionLue", fields={"lus": serializers.IntegerField()},
))
@api_view(["POST"])
@permission_classes([IsAuthenticated])
def marquer_discussion_lue(request):
    """Marque comme lus les messages RECUS de cette personne au sujet de cet eleve."""
    discussion = DiscussionSerializer(data=request.data)
    discussion.is_valid(raise_exception=True)
    lus = Message.objects.filter(
        destinataire=request.user.pk, expediteur=discussion.validated_data["personne"],
        eleve=discussion.validated_data["eleve"], lu=False,
    ).update(lu=True)
    return Response({"lus": lus})
