from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import Http404
from django.shortcuts import redirect, render

from .models import Evenement, Message


@login_required
def liste_evenements_view(request):
    """Calendrier scolaire (jours feries, vacances, evenements) - visible par tous les roles."""
    evenements = Evenement.objects.all()
    return render(request, "communication/liste_evenements.html", {"evenements": evenements})


def _nom(personne):
    return personne.get_full_name() or personne.username


def contacts_possibles(utilisateur):
    """
    Pour chaque eleve concerne, les seules personnes a qui l'on peut ecrire A SON SUJET :
    - un Parent ecrit aux enseignants de la classe de cet enfant ;
    - un Enseignant ecrit aux parents de cet eleve, jamais a ceux d'un autre.
    Renvoie [(eleve, [personnes])], y compris les eleves sans personne rattachee.
    """
    from scolarite.models import Eleve

    if hasattr(utilisateur, "parent"):
        eleves = utilisateur.parent.eleves.select_related("classe").prefetch_related("classe__enseignants__matieres")
        return [
            (e, [p for p in e.classe.enseignants.all() if p.is_active] if e.classe else [])
            for e in eleves.order_by("nom", "prenom")
        ]
    if hasattr(utilisateur, "enseignant"):
        eleves = Eleve.objects.filter(classe__enseignants=utilisateur.enseignant)
        eleves = eleves.select_related("classe").prefetch_related("parents").order_by("nom", "prenom")
        return [(e, [p for p in e.parents.all() if p.is_active]) for e in eleves]
    return []


def peut_ecrire(utilisateur, destinataire_id, eleve_id):
    """Meme regle que contacts_possibles, pour un seul message."""
    from scolarite.models import Eleve

    eleve = Eleve.objects.filter(pk=eleve_id)
    if hasattr(utilisateur, "parent"):
        return eleve.filter(
            parents=utilisateur.parent, classe__enseignants__pk=destinataire_id, classe__enseignants__is_active=True,
        ).exists()
    if hasattr(utilisateur, "enseignant"):
        return eleve.filter(
            classe__enseignants=utilisateur.enseignant, parents__pk=destinataire_id, parents__is_active=True,
        ).exists()
    return False


@login_required
def messagerie_view(request):
    """Boite de reception/envoi des messages Parent <-> Enseignant."""
    utilisateur = request.user
    if not (hasattr(utilisateur, "parent") or hasattr(utilisateur, "enseignant")):
        raise PermissionDenied("La messagerie est reservee aux enseignants et aux parents.")

    if request.method == "POST":
        # Un seul choix « eleve + personne » : impossible de se tromper de parent.
        destinataire_id, _, eleve_id = request.POST.get("contact", "").partition(":")
        destinataire_id = request.POST.get("destinataire", destinataire_id)
        eleve_id = request.POST.get("eleve", eleve_id)
        contenu = request.POST.get("contenu", "").strip()

        if not (destinataire_id.isdecimal() and eleve_id.isdecimal()
                and peut_ecrire(utilisateur, destinataire_id, eleve_id)):
            raise Http404("Cette personne n'est pas rattachée à cet élève.")
        if not contenu:
            messages.error(request, "Le message ne peut pas être vide.")
        else:
            Message.objects.create(
                expediteur=utilisateur, destinataire_id=destinataire_id, eleve_id=eleve_id, contenu=contenu,
            )
            messages.success(request, "Message envoyé.")
        return redirect("communication:messagerie")

    messages_recus = Message.objects.filter(destinataire=utilisateur).select_related("expediteur", "eleve")
    messages_envoyes = Message.objects.filter(expediteur=utilisateur).select_related("destinataire", "eleve")

    contexte = {
        "contacts": [(e, p) for e, personnes in contacts_possibles(utilisateur) for p in personnes],
        "messages_recus": messages_recus,
        "messages_envoyes": messages_envoyes,
    }
    return render(request, "communication/messagerie.html", contexte)