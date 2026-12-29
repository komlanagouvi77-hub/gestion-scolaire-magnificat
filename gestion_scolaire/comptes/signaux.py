"""Supprime de la base les fichiers remplaces ou dont le proprietaire (eleve, enseignant...) est supprime."""
from django.apps import apps
from django.db.models import FileField
from django.db.models.signals import post_delete, pre_save


def _champs(modele):
    return [champ for champ in modele._meta.local_fields if isinstance(champ, FileField)]


def supprimer_ancien_fichier(sender, instance, raw=False, **kwargs):
    if raw or not instance.pk:
        return
    champs = _champs(sender)
    ancien = sender._default_manager.filter(pk=instance.pk).only(*[c.name for c in champs]).first()
    if not ancien:
        return
    for champ in champs:
        avant, apres = getattr(ancien, champ.name), getattr(instance, champ.name)
        if avant and avant.name != (apres.name if apres else None):
            avant.storage.delete(avant.name)


def supprimer_fichiers(sender, instance, **kwargs):
    for champ in _champs(sender):
        fichier = getattr(instance, champ.name)
        if fichier:
            fichier.storage.delete(fichier.name)


def connecter():
    for modele in apps.get_models():
        if _champs(modele):
            pre_save.connect(supprimer_ancien_fichier, sender=modele, dispatch_uid=f"ancien_fichier_{modele._meta.label}")
            post_delete.connect(supprimer_fichiers, sender=modele, dispatch_uid=f"fichiers_{modele._meta.label}")
