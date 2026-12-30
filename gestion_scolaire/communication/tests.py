"""Tests du module communication : visibilite des annonces selon le destinataire et le role."""
from django.test import TestCase
from django.urls import reverse

from comptes.models import Administrateur, Enseignant, Parent
from .models import Annonce, Evenement, Message


class VisibiliteAnnonceTests(TestCase):
    def setUp(self):
        self.admin = Administrateur.objects.create_user(username="admin1", password="Test2026!")
        self.prof = Enseignant.objects.create_user(username="prof1", password="Test2026!")
        self.parent = Parent.objects.create_user(username="parent1", password="Test2026!")

        Annonce.objects.create(titre="Reunion parents", contenu="...", auteur=self.admin, destinataires="parents")
        Annonce.objects.create(titre="Formation profs", contenu="...", auteur=self.admin, destinataires="enseignants")
        Annonce.objects.create(titre="Rentree scolaire", contenu="...", auteur=self.admin, destinataires="tous")

    def _obtenir_token(self, username):
        resp = self.client.post(reverse("api_token_auth"), {"username": username, "password": "Test2026!"})
        return resp.json()["token"]

    def test_parent_voit_annonces_parents_et_tous_mais_pas_enseignants(self):
        token = self._obtenir_token("parent1")
        resp = self.client.get("/api/annonces/", HTTP_AUTHORIZATION=f"Token {token}")
        titres = {a["titre"] for a in resp.json()["results"]}
        self.assertEqual(titres, {"Reunion parents", "Rentree scolaire"})

    def test_enseignant_ne_peut_pas_publier_une_annonce(self):
        token = self._obtenir_token("prof1")
        resp = self.client.post(
            "/api/annonces/",
            {"titre": "Test", "contenu": "...", "destinataires": "tous"},
            HTTP_AUTHORIZATION=f"Token {token}",
        )
        self.assertEqual(resp.status_code, 403)


class EvenementTests(TestCase):
    """Le calendrier scolaire (jours feries/vacances/evenements) est visible par tout utilisateur connecte."""

    def setUp(self):
        self.admin = Administrateur.objects.create_user(username="admin1", password="Test2026!")
        Evenement.objects.create(
            titre="Vacances de Noel", type_evenement=Evenement.TYPE_VACANCES,
            date_debut="2026-12-20", date_fin="2027-01-05",
        )

    def test_evenement_visible_sur_la_page_calendrier(self):
        self.client.login(username="admin1", password="Test2026!")
        resp = self.client.get(reverse("communication:liste_evenements"))
        self.assertContains(resp, "Vacances de Noel")

    def test_anonyme_ne_peut_pas_voir_le_calendrier(self):
        resp = self.client.get(reverse("communication:liste_evenements"))
        self.assertEqual(resp.status_code, 302)


class MessagerieTests(TestCase):
    """Verifie que la messagerie relie bien un parent aux enseignants de la classe de son enfant, et personne d'autre."""

    def setUp(self):
        from scolarite.models import Classe, Eleve, Matiere

        self.classe = Classe.objects.create(nom="3e A", niveau="3e", annee_scolaire="2026-2027")
        self.eleve = Eleve.objects.create(
            matricule="EL001", nom="Kodjo", prenom="Ama",
            date_naissance="2012-05-10", sexe="F", classe=self.classe,
        )
        self.prof = Enseignant.objects.create_user(username="prof1", password="Test2026!")
        self.prof.classes.add(self.classe)
        self.parent = Parent.objects.create_user(username="parent1", password="Test2026!")
        self.parent.eleves.add(self.eleve)

        self.autre_prof = Enseignant.objects.create_user(username="prof2", password="Test2026!")

    def test_parent_peut_envoyer_un_message_a_l_enseignant_de_son_enfant(self):
        self.client.login(username="parent1", password="Test2026!")
        resp = self.client.post(reverse("communication:messagerie"), {
            "destinataire": self.prof.id,
            "eleve": self.eleve.id,
            "contenu": "Bonjour, question sur les devoirs.",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Message.objects.count(), 1)

    def test_parent_ne_peut_pas_ecrire_a_un_enseignant_hors_de_la_classe(self):
        self.client.login(username="parent1", password="Test2026!")
        resp = self.client.post(reverse("communication:messagerie"), {
            "destinataire": self.autre_prof.id,
            "eleve": self.eleve.id,
            "contenu": "Test",
        })
        self.assertEqual(resp.status_code, 404)

    def test_administrateur_n_a_pas_acces_a_la_messagerie(self):
        admin = Administrateur.objects.create_user(username="admin1", password="Test2026!")
        self.client.login(username="admin1", password="Test2026!")
        resp = self.client.get(reverse("communication:messagerie"))
        self.assertEqual(resp.status_code, 403)


class ApiMessagerieTests(TestCase):
    """
    Verifie l'envoi de message via /api/messages/ (utilisee par le
    frontend React - MessagerieTests ci-dessus ne couvre que l'ancienne
    vue Django classique, /messagerie/, qui repose sur une logique
    differente et ne detecte donc pas les regressions sur l'API REST).
    """

    def setUp(self):
        from scolarite.models import Classe, Eleve

        self.classe = Classe.objects.create(nom="3e A", niveau="3e", annee_scolaire="2026-2027")
        self.eleve = Eleve.objects.create(
            matricule="EL001", nom="Kodjo", prenom="Ama",
            date_naissance="2012-05-10", sexe="F", classe=self.classe,
        )
        self.prof = Enseignant.objects.create_user(username="prof1", password="Test2026!")
        self.prof.classes.add(self.classe)
        self.parent = Parent.objects.create_user(username="parent1", password="Test2026!")
        self.parent.eleves.add(self.eleve)

    def _obtenir_token(self, username):
        resp = self.client.post(reverse("api_token_auth"), {"username": username, "password": "Test2026!"})
        return resp.json()["token"]

    def test_enseignant_peut_envoyer_un_message_au_parent_via_l_api(self):
        """
        Regression : MessageViewSet.perform_create comparait le
        destinataire (resolu par le serializer comme un comptes.Utilisateur,
        la classe ciblee par le ForeignKey) a un queryset de Parent/
        Enseignant (sous-classes en heritage multi-tables) avec "in", qui
        s'appuie sur l'egalite d'instance Django - laquelle compare aussi
        le concrete_model. Utilisateur et Parent etant des concrete_model
        differents, la comparaison echouait TOUJOURS, meme pour le bon
        destinataire : l'envoi de message via l'API (donc depuis React)
        etait entierement casse, silencieusement (200 attendu, 403 obtenu).
        """
        token = self._obtenir_token("prof1")
        resp = self.client.post(
            "/api/messages/",
            {"destinataire": self.parent.id, "eleve": self.eleve.id, "contenu": "Bonjour, question sur les devoirs."},
            content_type="application/json",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(Message.objects.count(), 1)
        self.assertEqual(Message.objects.first().destinataire_id, self.parent.id)

    def test_parent_peut_envoyer_un_message_a_l_enseignant_via_l_api(self):
        token = self._obtenir_token("parent1")
        resp = self.client.post(
            "/api/messages/",
            {"destinataire": self.prof.id, "eleve": self.eleve.id, "contenu": "Bonjour, question sur les devoirs."},
            content_type="application/json",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(Message.objects.count(), 1)

    def test_enseignant_ne_peut_pas_ecrire_hors_de_son_perimetre_via_l_api(self):
        autre_prof = Enseignant.objects.create_user(username="prof2", password="Test2026!")
        token = self._obtenir_token("prof1")
        resp = self.client.post(
            "/api/messages/",
            {"destinataire": autre_prof.id, "eleve": self.eleve.id, "contenu": "Test"},
            content_type="application/json",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 403)
        self.assertEqual(Message.objects.count(), 0)

    def test_anonyme_ne_peut_pas_consulter_les_messages_api(self):
        resp = self.client.get("/api/messages/")
        self.assertEqual(resp.status_code, 401)

    def test_parent_ne_peut_pas_supprimer_les_annonces_administrateur(self):
        admin = Administrateur.objects.create_user(username="admin_comm", password="Test2026!")
        annonce = Annonce.objects.create(titre="Avis important", contenu="Texte", auteur=admin, destinataires="tous")
        token = self._obtenir_token("parent1")
        resp = self.client.delete(f"/api/annonces/{annonce.id}/", HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(resp.status_code, 403)

    def test_evenement_champs_titre_et_type_sont_enregistres(self):
        evt = Evenement.objects.create(
            titre="Examen Blanc", type_evenement=Evenement.TYPE_EVENEMENT,
            date_debut="2027-02-10", date_fin="2027-02-15",
        )
        self.assertEqual(evt.type_evenement, Evenement.TYPE_EVENEMENT)
        self.assertEqual(evt.titre, "Examen Blanc")

    def test_message_association_avec_eleve_est_persiste(self):
        msg = Message.objects.create(
            expediteur=self.prof, destinataire=self.parent, eleve=self.eleve,
            contenu="Suivi des devoirs",
        )
        self.assertEqual(msg.eleve.matricule, "EL001")
        self.assertFalse(msg.lu)


class MessageAuBonParentTests(TestCase):
    """Un enseignant n'ecrit au sujet d'un eleve qu'aux parents DE CET ELEVE."""

    def setUp(self):
        from rest_framework.test import APIClient
        from scolarite.models import Classe, Eleve

        self.classe = Classe.objects.create(nom="5e A", niveau="5e", annee_scolaire="2026-2027")
        self.ama, self.koffi, self.seul = [
            Eleve.objects.create(
                matricule=f"E{i}", nom=nom, prenom="X", date_naissance="2012-05-10", sexe="F", classe=self.classe)
            for i, nom in enumerate(("Ama", "Koffi", "Seul"))
        ]
        self.prof = Enseignant.objects.create_user(username="prof", password="Test2026!", first_name="Yao", last_name="K")
        self.prof.classes.add(self.classe)
        self.parent_ama = Parent.objects.create_user(username="pama", password="Test2026!")
        self.parent_ama.eleves.add(self.ama)
        self.parent_koffi = Parent.objects.create_user(username="pkoffi", password="Test2026!")
        self.parent_koffi.eleves.add(self.koffi)
        self.api = APIClient()

    def _envoyer(self, auteur, destinataire, eleve, **plus):
        self.api.force_authenticate(auteur)
        return self.api.post("/api/messages/", {
            "destinataire": destinataire.pk, "eleve": eleve.pk, "contenu": "Bonjour", **plus}, format="json").status_code

    def _etat(self, utilisateur):
        self.api.force_authenticate(utilisateur)
        return self.api.get("/api/messagerie/etat/").json()

    def test_jamais_au_parent_d_un_autre_eleve(self):
        self.assertEqual(self._envoyer(self.prof, self.parent_ama, self.ama), 201)
        for parent, eleve in ((self.parent_koffi, self.ama), (self.parent_ama, self.koffi), (self.parent_ama, self.seul)):
            self.assertEqual(self._envoyer(self.prof, parent, eleve), 403)
        self.assertEqual(self._envoyer(self.parent_ama, self.prof, self.koffi), 403)
        self.client.login(username="prof", password="Test2026!")
        adresse = reverse("communication:messagerie")
        for contact, attendu in ((f"{self.parent_koffi.pk}:{self.ama.pk}", 404), ("x:y", 404), ("", 404),
                                 (f"{self.parent_koffi.pk}:{self.koffi.pk}", 302)):
            self.assertEqual(self.client.post(adresse, {"contact": contact, "contenu": "B"}).status_code, attendu)
        self.assertEqual(Message.objects.count(), 2)

    def test_contacts_proposes(self):
        self.api.force_authenticate(self.prof)
        contacts = {c["eleve"]: [p["id"] for p in c["personnes"]] for c in self.api.get("/api/messagerie/contacts/").json()}
        self.assertEqual(contacts, {self.ama.pk: [self.parent_ama.pk], self.koffi.pk: [self.parent_koffi.pk], self.seul.pk: []})
        self.api.force_authenticate(self.parent_ama)
        contacts = self.api.get("/api/messagerie/contacts/").json()
        self.assertEqual([(c["eleve"], c["classe"], c["personnes"][0]["nom"]) for c in contacts], [(self.ama.pk, "5e A", "Yao K")])

    def test_homonymes_distingues(self):
        for parent in (self.parent_ama, self.parent_koffi):
            parent.first_name, parent.last_name = "Ablavi", "AGOUVI"
            parent.save()
        self.api.force_authenticate(self.prof)
        lire = lambda: [p["precision"] for c in self.api.get("/api/messagerie/contacts/").json() for p in c["personnes"]]
        self.assertEqual(lire(), ["compte pama", "compte pkoffi"])
        self.parent_koffi.first_name = "Kossi"
        self.parent_koffi.save()
        self.assertEqual(lire(), ["", ""])

    def test_compte_desactive_ne_recoit_plus_rien(self):
        self.parent_ama.is_active = False
        self.parent_ama.save()
        self.assertEqual(self._envoyer(self.prof, self.parent_ama, self.ama), 403)

    def test_non_lus_puis_lus(self):
        self.assertEqual(self._envoyer(self.prof, self.parent_ama, self.ama, lu=True), 201)  # "lu" impose a non
        self._envoyer(self.prof, self.parent_ama, self.ama)
        avant = self._etat(self.prof)
        self.assertEqual((avant["non_lus"], self._etat(self.parent_ama)["non_lus"]), (0, 2))
        discussion = {"personne": self.parent_ama.pk, "eleve": self.ama.pk}
        self.api.force_authenticate(self.prof)  # l'expediteur ne peut pas les marquer lus
        self.assertEqual(self.api.post("/api/messagerie/lue/", discussion, format="json").json(), {"lus": 0})
        self.api.force_authenticate(self.parent_ama)
        self.assertEqual(self.api.post("/api/messagerie/lue/", {"personne": "x"}, format="json").status_code, 400)
        self.assertEqual(self.api.post(
            "/api/messagerie/lue/", {"personne": self.prof.pk, "eleve": self.ama.pk}, format="json").json(), {"lus": 2})
        self.assertEqual(self._etat(self.parent_ama)["non_lus"], 0)
        self.assertNotEqual(self._etat(self.prof)["version"], avant["version"])  # l'enseignant voit « Lu »

    def test_repondre_seulement_dans_la_meme_discussion(self):
        self._envoyer(self.prof, self.parent_ama, self.ama)
        cite = Message.objects.get()
        self.assertEqual(self._envoyer(self.parent_ama, self.prof, self.ama, reponse_a=cite.pk), 201)
        self.assertEqual(self._envoyer(self.prof, self.parent_koffi, self.koffi, reponse_a=cite.pk), 400)

    def test_suppression_laisse_une_trace(self):
        from datetime import timedelta
        from django.utils import timezone

        self._envoyer(self.prof, self.parent_ama, self.ama)
        self._envoyer(self.prof, self.parent_ama, self.ama)
        ancien, recent = Message.objects.order_by("pk")
        Message.objects.filter(pk=ancien.pk).update(date_envoi=timezone.now() - timedelta(days=3))
        version = self._etat(self.parent_ama)["version"]
        self.assertEqual(self.api.delete(f"/api/messages/{recent.pk}/").status_code, 403)  # le destinataire
        self.api.force_authenticate(self.prof)
        self.assertEqual(self.api.delete(f"/api/messages/{ancien.pk}/").status_code, 403)  # trop tard
        self.assertEqual(self.api.delete(f"/api/messages/{recent.pk}/").status_code, 204)
        recent.refresh_from_db()
        self.assertEqual((recent.contenu, recent.supprime), ("", True))
        self.assertNotEqual(self._etat(self.parent_ama)["version"], version)

    def test_reserve_aux_enseignants_et_parents(self):
        admin = Administrateur.objects.create_user(username="chef", password="Test2026!")
        self.api.force_authenticate(admin)
        for adresse in ("contacts", "etat"):
            self.assertEqual(self.api.get(f"/api/messagerie/{adresse}/").status_code, 403)

    def test_nombre_de_requetes_stable(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        def compter():
            with CaptureQueriesContext(connection) as requetes:
                self.api.get("/api/messagerie/contacts/")
                self.api.get("/api/messages/")
            return len(requetes)

        self._envoyer(self.prof, self.parent_ama, self.ama)
        avant = compter()
        for _ in range(5):
            self._envoyer(self.prof, self.parent_koffi, self.koffi)
        self.assertEqual(compter(), avant)
