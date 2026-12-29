"""
Stockage des fichiers (photos, logo, cachet, signatures, bulletins PDF) dans
la base de donnees.

Le disque d'un hebergeur comme Render est efface a chaque redemarrage : les
fichiers y seraient perdus. En base, ils sont conserves et sauvegardes avec
le reste des donnees de l'ecole.
"""
import hashlib
import io
import os
import tempfile
from pathlib import Path

from django.conf import settings
from django.core import signing
from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible
from django.utils.encoding import filepath_to_uri
from PIL import Image, ImageOps

DOSSIER_PUBLIC = "logo_ecole/"  # visible sans connexion (ecran de connexion, site vitrine)
DUREE_LIEN = 12 * 3600
COTE_MAX = 1000
_signataire = signing.TimestampSigner(salt="magnificat.fichiers")


def _reduire_image(nom, donnees, cote_max=COTE_MAX):
    """Ramene une photo de telephone (plusieurs Mo) a une taille raisonnable pour la base."""
    if not nom.lower().endswith((".jpg", ".jpeg", ".png", ".webp")):
        return donnees
    try:
        image = Image.open(io.BytesIO(donnees))
        format_image = image.format
        if max(image.size) <= cote_max:
            return donnees
        image = ImageOps.exif_transpose(image)
        image.thumbnail((cote_max, cote_max))
        tampon = io.BytesIO()
        image.save(tampon, format=format_image, quality=85)
        return tampon.getvalue()
    except Exception:
        return donnees  # image illisible : la validation du formulaire s'en charge


def lien_valide(nom, signature):
    """Vrai si le lien vient de l'application et date de moins de 12 heures."""
    try:
        _signataire.unsign(f"{nom}:{signature}", max_age=DUREE_LIEN)
        return True
    except signing.BadSignature:
        return False


@deconstructible
class StockageBase(Storage):
    def _modele(self):
        from comptes.models import FichierStocke
        return FichierStocke

    def _sur_disque(self, nom):
        """Fichiers d'avant ce stockage, et logo livre avec l'application."""
        racine = Path(settings.MEDIA_ROOT).resolve()
        chemin = (racine / nom).resolve()
        return chemin if chemin.is_relative_to(racine) and chemin.is_file() else None

    def _open(self, name, mode="rb"):
        contenu = self._modele().objects.filter(nom=name).values_list("contenu", flat=True).first()
        if contenu is None:
            chemin = self._sur_disque(name)
            if chemin is None:
                raise FileNotFoundError(name)
            contenu = chemin.read_bytes()
        return ContentFile(bytes(contenu), name=name)

    def _save(self, name, content):
        name = name.replace("\\", "/")
        content.seek(0)
        donnees = _reduire_image(name, content.read())
        self._modele().objects.update_or_create(nom=name, defaults={"contenu": donnees, "taille": len(donnees)})
        return name

    def exists(self, name):
        return self._modele().objects.filter(nom=name).exists() or self._sur_disque(name) is not None

    def delete(self, name):
        self._modele().objects.filter(nom=name).delete()

    def size(self, name):
        taille = self._modele().objects.filter(nom=name).values_list("taille", flat=True).first()
        if taille is None:
            chemin = self._sur_disque(name)
            if chemin is None:
                raise FileNotFoundError(name)
            return chemin.stat().st_size
        return taille

    def url(self, name):
        adresse = "/" + settings.MEDIA_URL.strip("/") + "/" + filepath_to_uri(name)
        if name.startswith(DOSSIER_PUBLIC):
            return adresse
        signature = _signataire.sign(name)[len(name) + 1:]
        return f"{adresse}?s={signature}"


def copie_locale(champ):
    """Chemin d'une copie temporaire du fichier (ReportLab lit un chemin), ou None s'il manque."""
    if not champ:
        return None
    try:
        with champ.storage.open(champ.name, "rb") as fichier:
            # 300 pixels suffisent pour 2 a 3 cm imprimes, et gardent des PDF legers.
            donnees = _reduire_image(champ.name, fichier.read(), cote_max=300)
    except (OSError, ValueError):
        return None
    dossier = Path(tempfile.gettempdir()) / "magnificat_fichiers"
    dossier.mkdir(exist_ok=True)
    # Nom tire du contenu : la meme image reutilise la meme copie.
    chemin = dossier / (hashlib.sha256(donnees).hexdigest() + os.path.splitext(champ.name)[1].lower())
    if not chemin.exists():
        provisoire = chemin.with_suffix(f".{os.getpid()}.tmp")
        provisoire.write_bytes(donnees)
        os.replace(provisoire, chemin)
    return str(chemin)
