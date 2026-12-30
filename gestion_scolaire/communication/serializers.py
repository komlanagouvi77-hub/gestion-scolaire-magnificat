from rest_framework import serializers

from .models import Annonce, Evenement, Message


class AnnonceSerializer(serializers.ModelSerializer):
    auteur_nom = serializers.CharField(source="auteur.get_full_name", read_only=True)

    class Meta:
        model = Annonce
        fields = ["id", "titre", "contenu", "auteur", "auteur_nom", "destinataires", "date_publication"]
        read_only_fields = ["auteur", "date_publication"]


class EvenementSerializer(serializers.ModelSerializer):
    class Meta:
        model = Evenement
        fields = ["id", "titre", "type_evenement", "date_debut", "date_fin", "description", "cree_par"]
        read_only_fields = ["cree_par"]


class MessageSerializer(serializers.ModelSerializer):
    expediteur_nom = serializers.SerializerMethodField()
    destinataire_nom = serializers.SerializerMethodField()
    eleve_nom = serializers.SerializerMethodField()
    classe = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id", "expediteur", "expediteur_nom", "destinataire", "destinataire_nom",
            "eleve", "eleve_nom", "classe", "contenu", "date_envoi", "lu", "reponse_a", "supprime",
        ]
        read_only_fields = ["expediteur", "date_envoi", "supprime"]
        extra_kwargs = {"contenu": {"max_length": 3000}}

    def get_expediteur_nom(self, obj) -> str:
        return obj.expediteur.get_full_name() or obj.expediteur.username

    def get_destinataire_nom(self, obj) -> str:
        return obj.destinataire.get_full_name() or obj.destinataire.username

    def get_eleve_nom(self, obj) -> str:
        return f"{obj.eleve.nom} {obj.eleve.prenom}"

    def get_classe(self, obj) -> str:
        return obj.eleve.classe.nom if obj.eleve.classe else ""
