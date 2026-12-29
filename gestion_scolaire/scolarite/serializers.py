from decimal import Decimal, ROUND_HALF_UP

from rest_framework import serializers

from .calculs import calculer_moyenne_matiere
from .models import Absence, Bulletin, Classe, Cours, Eleve, Matiere, Note, Observation


class ClasseSerializer(serializers.ModelSerializer):
    titulaire_nom = serializers.SerializerMethodField()

    class Meta:
        model = Classe
        fields = ["id", "nom", "niveau", "annee_scolaire", "titulaire", "titulaire_nom"]

    def get_titulaire_nom(self, classe) -> str:
        titulaire = classe.titulaire
        return (titulaire.get_full_name() or titulaire.username) if titulaire else ""


class MatiereSerializer(serializers.ModelSerializer):
    class Meta:
        model = Matiere
        fields = ["id", "nom", "coefficient"]


class EleveSerializer(serializers.ModelSerializer):
    # SerializerMethodField plutot que CharField(source="classe.__str__") :
    # Eleve.classe est nullable (un eleve peut ne pas encore etre affecte a
    # une classe). Avec source="classe.__str__" sur un eleve sans classe,
    # DRF resout getattr(None, "__str__") - qui existe (tout objet Python a
    # un __str__) - et serialise donc la representation de cette methode
    # bound elle-meme (ex: "<method-wrapper '__str__' of NoneType object at
    # 0x...>") au lieu de lever une erreur claire. Ce texte technique
    # remontait tel quel jusque dans l'interface (ex: graphique de
    # repartition par classe du tableau de bord).
    classe_nom = serializers.SerializerMethodField()
    parents_details = serializers.SerializerMethodField()
    enseignants_details = serializers.SerializerMethodField()
    moyenne_actuelle = serializers.SerializerMethodField()
    solde_restant = serializers.SerializerMethodField()
    absences_count = serializers.SerializerMethodField()

    class Meta:
        model = Eleve
        fields = [
            "id", "matricule", "nom", "prenom", "date_naissance", "sexe",
            "classe", "classe_nom", "photo", "parents_details", "enseignants_details",
            "moyenne_actuelle", "solde_restant", "absences_count",
        ]

    def get_absences_count(self, eleve) -> int:
        return len(eleve.absences.all())

    def get_moyenne_actuelle(self, eleve) -> float | None:
        bulletin = max(eleve.bulletins.all(), key=lambda b: b.date_generation, default=None)
        if bulletin and bulletin.moyenne_generale is not None:
            return float(bulletin.moyenne_generale)
        # Pas encore de bulletin : meme calcul que lui, sur le dernier trimestre note.
        notes = list(eleve.notes.all())
        if not notes:
            return None
        trimestre = max(n.trimestre for n in notes)
        par_matiere = {}
        for n in notes:
            if n.trimestre == trimestre:
                par_matiere.setdefault(n.matiere, []).append(n)
        points = total_coef = Decimal("0")
        for matiere, notes_matiere in par_matiere.items():
            coef = Decimal(str(matiere.coefficient))
            points += calculer_moyenne_matiere(notes_matiere) * coef
            total_coef += coef
        if not total_coef:
            return None
        return float((points / total_coef).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    def get_solde_restant(self, eleve) -> int | None:
        # Donnee financiere : jamais communiquee aux enseignants.
        request = self.context.get("request")
        if request is not None and hasattr(request.user, "enseignant"):
            return None
        if not eleve.classe:
            return 0
        total_du = sum(f.montant_du for f in eleve.classe.frais_scolarite.all())
        total_paye = sum(p.montant for p in eleve.paiements.all())
        reste = max(0, total_du - total_paye)
        return int(reste)

    def get_classe_nom(self, eleve) -> str | None:
        return str(eleve.classe) if eleve.classe else None

    def get_parents_details(self, eleve) -> list[dict]:
        details = []
        for p in eleve.parents.all():
            nom = (f"{p.first_name} {p.last_name}").strip() or p.username
            tel = p.telephone or ""
            details.append({"id": p.id, "nom": nom, "telephone": tel, "email": p.email or ""})
        return details

    def get_enseignants_details(self, eleve) -> list[dict]:
        details = []
        if eleve.classe:
            for prof in eleve.classe.enseignants.all():
                nom = (f"{prof.first_name} {prof.last_name}").strip() or prof.username
                tel = getattr(prof, "telephone", "") or ""
                mats = [m.nom for m in prof.matieres.all()]
                spec = getattr(prof, "specialite", "") or (mats[0] if mats else "Enseignant")
                details.append({
                    "id": prof.id,
                    "nom": nom,
                    "telephone": tel,
                    "specialite": spec,
                    "matieres": mats,
                })
        return details


class NoteSerializer(serializers.ModelSerializer):
    # SerializerMethodField plutot que CharField(source="eleve.__str__") :
    # voir le commentaire de EleveSerializer.classe_nom ci-dessus. Note.eleve
    # est en CASCADE (jamais nul tant que la ligne existe), mais ce pattern
    # reste dangereux en cas d'evolution future du schema - on l'evite donc
    # systematiquement plutot que de compter sur la non-nullabilite actuelle.
    eleve_nom = serializers.SerializerMethodField()
    matiere_nom = serializers.CharField(source="matiere.nom", read_only=True)

    class Meta:
        model = Note
        fields = [
            "id", "eleve", "eleve_nom", "matiere", "matiere_nom", "enseignant",
            "type_evaluation", "valeur", "trimestre", "date_saisie",
        ]
        read_only_fields = ["enseignant", "date_saisie"]

    def get_eleve_nom(self, note) -> str | None:
        return str(note.eleve) if note.eleve_id else None


class BulletinSerializer(serializers.ModelSerializer):
    fichier_pdf = serializers.SerializerMethodField()
    eleve_nom = serializers.SerializerMethodField()

    class Meta:
        model = Bulletin
        fields = [
            "id", "eleve", "eleve_nom", "trimestre", "moyenne_generale", "rang", "effectif_classe",
            "decision_conseil", "date_generation", "fichier_pdf",
        ]
        read_only_fields = ["date_generation"]

    def get_fichier_pdf(self, bulletin) -> str | None:
        """
        Renvoie l'URL de telechargement PROTEGEE (/api/bulletins/<id>/telecharger/).
        Le endpoint regenere le PDF a la volee si besoin.
        """
        request = self.context.get("request")
        chemin = "/api/bulletins/{}/telecharger/".format(bulletin.pk)
        return request.build_absolute_uri(chemin) if request else chemin

    def get_eleve_nom(self, bulletin) -> str | None:
        return str(bulletin.eleve) if bulletin.eleve_id else None


class AbsenceSerializer(serializers.ModelSerializer):
    eleve_nom = serializers.SerializerMethodField()

    class Meta:
        model = Absence
        fields = ["id", "eleve", "eleve_nom", "date", "justifiee", "motif", "enregistree_par"]
        read_only_fields = ["enregistree_par"]

    def get_eleve_nom(self, absence) -> str | None:
        return str(absence.eleve) if absence.eleve_id else None


class ObservationSerializer(serializers.ModelSerializer):
    eleve_nom = serializers.SerializerMethodField()
    enseignant_nom = serializers.SerializerMethodField()

    class Meta:
        model = Observation
        fields = [
            "id", "eleve", "eleve_nom", "enseignant", "enseignant_nom",
            "type_observation", "contenu", "visible_parent", "date_observation",
        ]
        read_only_fields = ["enseignant", "date_observation"]

    def get_eleve_nom(self, observation) -> str | None:
        return str(observation.eleve) if observation.eleve_id else None

    def get_enseignant_nom(self, obj) -> str | None:
        if not obj.enseignant:
            return None
        return obj.enseignant.get_full_name() or obj.enseignant.username


class CoursSerializer(serializers.ModelSerializer):
    """
    Serialiseur pour l'emploi du temps (API, utilisee par React). Ajoute
    les noms lisibles (classe/matiere/enseignant) pour eviter des allers-
    retours supplementaires cote frontend.
    """

    classe_nom = serializers.SerializerMethodField()
    matiere_nom = serializers.CharField(source="matiere.nom", read_only=True)
    enseignant_nom = serializers.CharField(source="enseignant.get_full_name", read_only=True)

    class Meta:
        model = Cours
        fields = [
            "id", "classe", "classe_nom", "matiere", "matiere_nom",
            "enseignant", "enseignant_nom", "jour", "heure_debut", "heure_fin", "salle",
        ]

    def get_classe_nom(self, cours) -> str | None:
        return str(cours.classe) if cours.classe_id else None

    def validate(self, attrs):
        debut = attrs.get("heure_debut") or (self.instance.heure_debut if self.instance else None)
        fin = attrs.get("heure_fin") or (self.instance.heure_fin if self.instance else None)
        jour = attrs.get("jour") or (self.instance.jour if self.instance else None)
        classe = attrs.get("classe") or (self.instance.classe if self.instance else None)
        enseignant = attrs.get("enseignant") or (self.instance.enseignant if self.instance else None)
        salle = attrs.get("salle", self.instance.salle if self.instance else "")

        if debut and fin and debut >= fin:
            raise serializers.ValidationError("L'heure de fin doit être postérieure à l'heure de début.")

        if debut and fin and jour:
            # Vérification de conflit pour la classe
            conflits_classe = Cours.objects.filter(
                classe=classe, jour=jour,
                heure_debut__lt=fin, heure_fin__gt=debut
            )
            if self.instance:
                conflits_classe = conflits_classe.exclude(pk=self.instance.pk)
            if conflits_classe.exists():
                c = conflits_classe.first()
                h_deb = c.heure_debut.strftime("%H:%M") if hasattr(c.heure_debut, "strftime") else str(c.heure_debut)[:5]
                h_fin = c.heure_fin.strftime("%H:%M") if hasattr(c.heure_fin, "strftime") else str(c.heure_fin)[:5]
                nom_classe = getattr(c.classe, "nom", str(c.classe))
                raise serializers.ValidationError(
                    f"Conflit d'horaire : La classe {nom_classe} a déjà un cours de {c.matiere.nom} le {jour} de {h_deb} à {h_fin}."
                )

            # Vérification de conflit pour l'enseignant
            conflits_ens = Cours.objects.filter(
                enseignant=enseignant, jour=jour,
                heure_debut__lt=fin, heure_fin__gt=debut
            )
            if self.instance:
                conflits_ens = conflits_ens.exclude(pk=self.instance.pk)
            if conflits_ens.exists():
                c = conflits_ens.first()
                h_deb = c.heure_debut.strftime("%H:%M") if hasattr(c.heure_debut, "strftime") else str(c.heure_debut)[:5]
                h_fin = c.heure_fin.strftime("%H:%M") if hasattr(c.heure_fin, "strftime") else str(c.heure_fin)[:5]
                nom_ens = c.enseignant.get_full_name() or c.enseignant.username
                nom_classe = getattr(c.classe, "nom", str(c.classe))
                raise serializers.ValidationError(
                    f"Conflit d'horaire : L'enseignant {nom_ens} a déjà un cours de {c.matiere.nom} ({nom_classe}) le {jour} de {h_deb} à {h_fin}."
                )

            # Vérification de conflit pour la salle
            if salle and str(salle).strip():
                salle_clean = str(salle).strip()
                conflits_salle = Cours.objects.filter(
                    salle__iexact=salle_clean, jour=jour,
                    heure_debut__lt=fin, heure_fin__gt=debut
                )
                if self.instance:
                    conflits_salle = conflits_salle.exclude(pk=self.instance.pk)
                if conflits_salle.exists():
                    c = conflits_salle.first()
                    h_deb = c.heure_debut.strftime("%H:%M") if hasattr(c.heure_debut, "strftime") else str(c.heure_debut)[:5]
                    h_fin = c.heure_fin.strftime("%H:%M") if hasattr(c.heure_fin, "strftime") else str(c.heure_fin)[:5]
                    nom_classe = getattr(c.classe, "nom", str(c.classe))
                    raise serializers.ValidationError(
                        f"Conflit de salle : La salle {salle_clean} est déjà occupée par {nom_classe} ({c.matiere.nom}) le {jour} de {h_deb} à {h_fin}."
                    )

        return attrs
