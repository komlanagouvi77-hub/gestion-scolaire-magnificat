"""
Tests de non-regression de l'audit de securite de decembre 2026.
Le numero de chaque test renvoie au probleme corrige.
"""
import io
import os
import re
from datetime import date
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.utils import OperationalError
from django.test import SimpleTestCase, TestCase, TransactionTestCase, override_settings
from django.test.utils import CaptureQueriesContext
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from config.base_donnees import configurer_base
from communication.models import Message
from comptes.models import (
    Administrateur, DemandeConge, DemandeInscription, Enseignant, FichierStocke, Parametres, Parent, Utilisateur,
)
from paiements.models import Paiement, TransactionEnLigne
from scolarite.models import Bulletin, Classe, Eleve, Matiere, Note

ANCIEN_MOT_DE_PASSE_PUBLIC = "DemoMagnificat2026!"
URL_PAIEMENT = "/api/paiements/mobile-money/"


class FaussePasserelle:
    """Remplace PayGate/FedaPay : aucun appel reseau pendant les tests."""

    def __init__(self, statut="en_attente", accepte=True):
        self.statut, self.accepte = statut, accepte

    def initier_paiement(self, **kwargs):
        return mock.Mock(succes=self.accepte, reference_passerelle="123456", url_paiement=None, message="")

    def verifier_statut(self, transaction):
        return self.statut


class BaseAudit(TestCase):
    def setUp(self):
        self.classe = Classe.objects.create(nom="5e Z", niveau="5e", annee_scolaire="2026-2027")
        self.maths = Matiere.objects.create(nom="Algebre", coefficient=2)
        self.eleves = [
            Eleve.objects.create(matricule=f"AUD{i}", nom=f"Nom{i}", prenom="Test", date_naissance=date(2013, 1, 1),
                                 sexe="F", classe=self.classe)
            for i in range(4)
        ]
        self.admin = Administrateur.objects.create_user(username="directrice", password="Test2026!")
        self.prof = Enseignant.objects.create_user(username="prof_audit", password="Test2026!")
        self.prof.classes.add(self.classe)
        self.prof.matieres.add(self.maths)
        self.parent = Parent.objects.create_user(username="parent_audit", password="Test2026!")
        self.parent.eleves.add(self.eleves[0])

    def api(self, utilisateur=None):
        client = APIClient(raise_request_exception=False)
        if utilisateur:
            client.force_authenticate(Utilisateur.objects.get(pk=utilisateur.pk))
        return client

    def passerelle(self, **kwargs):
        return mock.patch("paiements.views_api.obtenir_gestionnaire_paiement", return_value=FaussePasserelle(**kwargs))

    def initier(self, **modifs):
        donnees = {"eleve_id": self.eleves[0].id, "tranche": 1, "montant": "50000",
                   "operateur": "tmoney", "telephone": "90123456", **modifs}
        return self.api(self.parent).post(URL_PAIEMENT + "initier/", donnees, format="json")

    def valider(self, reference, utilisateur=None):
        return self.api(utilisateur or self.parent).post(URL_PAIEMENT + "valider/", {"reference": reference}, format="json")


class SecretsEtDeploiementTests(BaseAudit):
    def deployer(self, *args, **env):
        variables = {"ADMIN_PASSWORD": "", "DEMO_DATA": "False", "DEMO_PASSWORD": "", **env}
        with mock.patch.dict(os.environ, variables):
            call_command("initialiser_systeme", *args, stdout=io.StringIO())

    def test_01_aucun_mot_de_passe_email_dans_le_code(self):
        source = (Path(settings.BASE_DIR) / "config" / "settings.py").read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"EMAIL_HOST_PASSWORD',\s*default='[^']+'", source))
        self.assertNotIn("_email_pwd ==", source)

    def test_02_le_mot_de_passe_public_de_l_admin_est_remplace(self):
        admin = Administrateur.objects.create_superuser(username="admin", password=ANCIEN_MOT_DE_PASSE_PUBLIC)
        Token.objects.create(user=admin)
        self.deployer(ADMIN_PASSWORD="Baobab-Lagune-4471")
        admin.refresh_from_db()
        self.assertFalse(admin.check_password(ANCIEN_MOT_DE_PASSE_PUBLIC))
        self.assertTrue(admin.check_password("Baobab-Lagune-4471"))
        self.assertFalse(Token.objects.filter(user=admin).exists())

    def test_02_deploiement_arrete_si_admin_public_sans_nouveau_mot_de_passe(self):
        Administrateur.objects.create_superuser(username="admin", password=ANCIEN_MOT_DE_PASSE_PUBLIC)
        with self.assertRaises(CommandError):
            self.deployer()

    def test_02_les_autres_comptes_demo_publics_sont_bloques(self):
        demo = Administrateur.objects.create_superuser(username="demo_admin", password=ANCIEN_MOT_DE_PASSE_PUBLIC)
        self.deployer()
        demo.refresh_from_db()
        self.assertFalse(demo.check_password(ANCIEN_MOT_DE_PASSE_PUBLIC))

    def test_02_le_mot_de_passe_choisi_par_l_admin_est_conserve(self):
        admin = Administrateur.objects.create_superuser(username="admin", password="Mon-Choix-Perso-88")
        self.deployer(ADMIN_PASSWORD="Baobab-Lagune-4471")
        admin.refresh_from_db()
        self.assertTrue(admin.check_password("Mon-Choix-Perso-88"))

    def test_03_le_deploiement_ne_modifie_pas_les_donnees(self):
        parametres = Parametres.charger()
        parametres.nom_ecole = "Nom choisi par l'ecole"
        parametres.notes_verrouillees_t1 = True
        parametres.save()

        def compter():
            return [m.objects.count() for m in (Eleve, Note, Paiement, Classe, Utilisateur, Message)]

        avant = compter()
        self.deployer()
        self.assertEqual(compter(), avant)
        parametres = Parametres.charger()
        self.assertTrue(parametres.notes_verrouillees_t1)
        self.assertEqual(parametres.nom_ecole, "Nom choisi par l'ecole")

    def test_03_la_demonstration_reste_possible_sur_demande(self):
        with mock.patch("builtins.print"):
            self.deployer("--avec-demo", DEMO_PASSWORD="Demo-Privee-5520")
        self.assertTrue(Parent.objects.get(username="demo_parent").check_password("Demo-Privee-5520"))
        self.assertTrue(Eleve.objects.filter(matricule="MAG-2026-3E01").exists())

    def test_03_la_demonstration_en_ligne_refuse_le_mot_de_passe_public(self):
        with self.assertRaises(CommandError):
            self.deployer("--avec-demo", DEMO_PASSWORD=ANCIEN_MOT_DE_PASSE_PUBLIC)

    def test_05_page_diagnostic_supprimee(self):
        self.assertEqual(self.client.get("/diagnostic-status/").status_code, 404)


@override_settings(PAIEMENT_MODE_DEMO=False)
class PaiementsTests(BaseAudit):
    def test_04_sans_passerelle_aucun_paiement_possible(self):
        with mock.patch("paiements.views_api.obtenir_gestionnaire_paiement", return_value=None):
            self.assertEqual(self.initier().status_code, 503)
        self.assertEqual(Paiement.objects.count(), 0)

    def test_04_un_parent_ne_peut_pas_valider_sans_confirmation_de_l_operateur(self):
        with self.passerelle(statut="en_attente"):
            reference = self.initier().data["reference"]
            reponse = self.valider(reference)
        self.assertEqual(reponse.status_code, 202)
        self.assertFalse(reponse.data["succes"])
        self.assertEqual(Paiement.objects.count(), 0)

    def test_04_refus_de_l_operateur(self):
        with self.passerelle(accepte=False):
            self.assertEqual(self.initier().status_code, 502)
        with self.passerelle(statut="echoue"):
            self.assertEqual(self.valider(self.initier().data["reference"]).status_code, 400)
        self.assertEqual(Paiement.objects.count(), 0)

    def test_04_paiement_confirme_enregistre_une_seule_fois(self):
        with self.passerelle(statut="approuve"):
            reference = self.initier().data["reference"]
            self.assertEqual(self.valider(reference).status_code, 200)
            self.assertEqual(self.valider(reference).status_code, 200)
            self.api().post(URL_PAIEMENT + "webhook/", {"identifier": reference, "status": 0}, format="json")
        self.assertEqual(Paiement.objects.count(), 1)

    def test_04_webhook_anonyme_ne_suffit_pas(self):
        with self.passerelle(statut="en_attente"):
            reference = self.initier().data["reference"]
            for corps in ({"identifier": reference, "status": 0},
                          {"name": "transaction.approved", "entity": {"id": 123456, "status": "approved"}}):
                self.api().post(URL_PAIEMENT + "webhook/", corps, format="json")
        self.assertEqual(Paiement.objects.count(), 0)

    def test_04_un_tiers_ne_peut_pas_valider(self):
        autre = Parent.objects.create_user(username="autre_parent_audit", password="Test2026!")
        with self.passerelle(statut="approuve"):
            reference = self.initier().data["reference"]
            self.assertEqual(self.valider(reference, self.prof).status_code, 403)
            self.assertEqual(self.valider(reference, autre).status_code, 403)
        self.assertEqual(Paiement.objects.count(), 0)

    def test_04_donnees_invalides_refusees_proprement(self):
        with self.passerelle():
            for modif in ({"tranche": 9}, {"tranche": "abc"}, {"operateur": "inconnu"}, {"montant": "10.5"}, {"montant": "Infinity"}):
                self.assertEqual(self.initier(**modif).status_code, 400, modif)

    @override_settings(PAIEMENT_MODE_DEMO=True)
    def test_04_mode_demonstration_clairement_identifie(self):
        with mock.patch("paiements.views_api.obtenir_gestionnaire_paiement", return_value=None):
            reponse = self.initier()
            self.assertTrue(reponse.data["mode_demo"])
            self.valider(reponse.data["reference"])
        self.assertTrue(Paiement.objects.get().reference.startswith("DEMO-"))

    def test_04_reponses_reelles_des_passerelles(self):
        """Lecture des statuts : au moindre doute, la transaction reste en attente."""
        from paiements.passerelles import PasserelleFedaPay, PasserellePayGateGlobal

        tx = TransactionEnLigne(reference_interne="TX-1", reference_passerelle="77", montant=50000)
        cas = [
            (PasserellePayGateGlobal("k"), b'{"tx_reference": 77, "status": 0}', "approuve"),
            (PasserellePayGateGlobal("k"), b'{"tx_reference": 77, "status": 2}', "en_attente"),
            (PasserellePayGateGlobal("k"), b'{"tx_reference": 77, "status": 6}', "echoue"),
            (PasserellePayGateGlobal("k"), b'{"tx_reference": 99, "status": 0}', "en_attente"),
            (PasserellePayGateGlobal("k"), b'<html>panne</html>', "en_attente"),
            (PasserelleFedaPay("k"), b'{"v1/transaction": {"status": "approved", "amount": 50000}}', "approuve"),
            (PasserelleFedaPay("k"), b'{"v1/transaction": {"status": "approved", "amount": 100}}', "en_attente"),
            (PasserelleFedaPay("k"), b'{"v1/transaction": {"status": "canceled", "amount": 50000}}', "echoue"),
        ]
        for passerelle, corps, attendu in cas:
            with self.subTest(corps=corps), mock.patch("urllib.request.urlopen") as ouvrir:
                ouvrir.return_value.__enter__.return_value.read.return_value = corps
                self.assertEqual(passerelle.verifier_statut(tx), attendu)


class BugsFonctionnelsTests(BaseAudit):
    def noter(self, valeurs):
        for eleve, valeur in zip(self.eleves, valeurs):
            Note.objects.create(eleve=eleve, matiere=self.maths, valeur=valeur, trimestre=1)

    def test_06_note_verrouillee_non_deplacable(self):
        note = Note.objects.create(eleve=self.eleves[0], matiere=self.maths, valeur=5, trimestre=1)
        parametres = Parametres.charger()
        parametres.notes_verrouillees_t1 = True
        parametres.save()
        reponse = self.api(self.prof).patch(f"/api/notes/{note.id}/", {"trimestre": 2, "valeur": "18"}, format="json")
        self.assertEqual(reponse.status_code, 403)
        note.refresh_from_db()
        self.assertEqual((note.trimestre, note.valeur), (1, 5))

    def test_07_conge_traite_non_modifiable(self):
        conge = DemandeConge.objects.create(demandeur=self.prof, date_debut="2027-01-04", date_fin="2027-01-05",
                                            motif="m", statut="approuvee")
        client = self.api(self.prof)
        self.assertEqual(client.patch(f"/api/conges/{conge.id}/", {"date_fin": "2027-06-30"}, format="json").status_code, 403)
        self.assertEqual(client.delete(f"/api/conges/{conge.id}/").status_code, 403)

    def test_07_conge_en_attente_reste_modifiable(self):
        conge = DemandeConge.objects.create(demandeur=self.prof, date_debut="2027-01-04", date_fin="2027-01-05", motif="m")
        reponse = self.api(self.prof).patch(f"/api/conges/{conge.id}/", {"date_fin": "2027-01-06"}, format="json")
        self.assertEqual(reponse.status_code, 200)

    def test_07_conge_fin_avant_debut_refuse(self):
        reponse = self.api(self.prof).post(
            "/api/conges/", {"date_debut": "2027-02-10", "date_fin": "2027-02-01", "motif": "m"}, format="json")
        self.assertEqual(reponse.status_code, 400)
        self.client.force_login(Utilisateur.objects.get(pk=self.prof.pk))
        from django.urls import reverse
        self.client.post(reverse("comptes:mes_conges"), {"date_debut": "2027-02-10", "date_fin": "2027-02-01", "motif": "m"})
        self.assertEqual(DemandeConge.objects.count(), 0)

    def test_08_message_recu_non_modifiable(self):
        message = Message.objects.create(expediteur=self.prof, destinataire=self.parent, eleve=self.eleves[0], contenu="original")
        url = f"/api/messages/{message.id}/"
        for auteur in (self.parent, self.prof):
            self.assertEqual(self.api(auteur).patch(url, {"contenu": "falsifie"}, format="json").status_code, 403)
        self.assertEqual(self.api(self.parent).delete(url).status_code, 403)
        self.assertEqual(self.api(self.parent).patch(url, {"lu": True}, format="json").status_code, 200)
        message.refresh_from_db()
        self.assertEqual((message.contenu, message.lu), ("original", True))

    def test_09_bulletin_illisible_sans_son_code(self):
        self.noter([12])
        bulletin = Bulletin.objects.create(eleve=self.eleves[0], trimestre=1, moyenne_generale=12)
        sans_code = self.api().get(f"/api/bulletins/{bulletin.id}/verifier/")
        self.assertNotIn("Nom0", sans_code.content.decode())
        self.assertNotIn("moyenne_generale", sans_code.data)
        self.assertNotContains(self.client.get(f"/verifier/bulletin/{bulletin.id}/"), "Nom0")
        self.assertEqual(self.api().get(f"/api/bulletins/{bulletin.id}-FAUXCODE22/verifier/").status_code, 404)
        self.assertEqual(self.client.get(f"/verifier/bulletin/{bulletin.id}/FAUXCODE22/").status_code, 404)

        avec_code = self.api().get(f"/api/bulletins/{bulletin.numero_certifie}/verifier/")
        self.assertTrue(avec_code.data["valide"])
        self.assertIn("Nom0", avec_code.data["eleve_nom"])
        self.assertContains(self.client.get(f"/verifier/bulletin/{bulletin.id}/{bulletin.code_verification}/"), "Nom0")

    def test_10_ex_aequo_ont_le_meme_rang(self):
        self.noter([12, 12, 12, 8])
        self.api(self.admin).post("/api/bulletins/generer-lot/",
                                  {"eleves": [e.id for e in self.eleves], "trimestre": 1}, format="json")
        self.assertEqual(sorted(Bulletin.objects.values_list("rang", flat=True)), [1, 1, 1, 4])

    def test_11_telechargement_ne_regenere_pas_la_classe(self):
        self.noter([12, 14])
        self.api(self.admin).post("/api/bulletins/generer/", {"eleve": self.eleves[0].id, "trimestre": 1}, format="json")
        bulletin = Bulletin.objects.get(eleve=self.eleves[0])
        with mock.patch("scolarite.views_api.generer_bulletin") as regenerer:
            reponse = self.api(self.parent).get(f"/api/bulletins/{bulletin.id}/telecharger/")
            contenu = b"".join(reponse.streaming_content)
        regenerer.assert_not_called()
        self.assertTrue(contenu.startswith(b"%PDF"))
        bulletin.fichier_pdf.delete()

    DEMANDE = {
        "type_compte": "parent", "username_souhaite": "kofi.audit", "password": "Zebre4412x",
        "first_name": "Kofi", "last_name": "Mensah", "email": "", "telephone": "90453312", "matricules_enfants": "AUD0",
    }

    def test_12_administrateur_informe_des_demandes(self):
        self.api().post("/api/demandes-acces/", self.DEMANDE, format="json")
        self.assertEqual(self.api(self.admin).get("/api/statistiques/globales/").data["demandes_acces_en_attente"], 1)

    def test_13_nouvelle_demande_possible_apres_un_refus(self):
        premiere = self.api().post("/api/demandes-acces/", self.DEMANDE, format="json")
        self.assertEqual(self.api().post("/api/demandes-acces/", self.DEMANDE, format="json").status_code, 400)
        self.api(self.admin).post(f"/api/demandes-acces/{premiere.data['id']}/refuser/", {}, format="json")
        seconde = self.api().post("/api/demandes-acces/", self.DEMANDE, format="json")
        self.assertEqual(seconde.status_code, 201)
        reponse = self.api(self.admin).post(f"/api/demandes-acces/{seconde.data['id']}/approuver/", {}, format="json")
        self.assertEqual(reponse.status_code, 200)

    def test_13_approbation_refusee_si_identifiant_deja_pris(self):
        demande = self.api().post("/api/demandes-acces/", self.DEMANDE, format="json")
        Parent.objects.create_user(username="kofi.audit", password="Test2026!")
        reponse = self.api(self.admin).post(f"/api/demandes-acces/{demande.data['id']}/approuver/", {}, format="json")
        self.assertEqual(reponse.status_code, 400)
        self.assertEqual(DemandeInscription.objects.get().statut, "en_attente")


class AmeliorationsTests(BaseAudit):
    def test_14_erreur_500_sans_detail_technique(self):
        with mock.patch("scolarite.views_api.EleveViewSet.get_queryset", side_effect=RuntimeError("secret interne")):
            reponse = self.api(self.admin).get("/api/eleves/")
        self.assertEqual(reponse.status_code, 500)
        self.assertNotIn("secret interne", reponse.content.decode())
        self.assertNotIn("traceback", reponse.data)

    def test_15_requetes_independantes_du_nombre_d_eleves(self):
        client = self.api(self.admin)

        def compter():
            with CaptureQueriesContext(connection) as requetes:
                self.assertEqual(client.get("/api/eleves/").status_code, 200)
            return len(requetes)

        compter()  # premier appel : charge aussi le role de l'utilisateur
        avant = compter()
        for i in range(10):
            Eleve.objects.create(matricule=f"SUP{i}", nom="S", prenom="S", date_naissance=date(2013, 1, 1), sexe="M", classe=self.classe)
        self.assertEqual(compter(), avant)

    def test_16_taux_de_reussite_calcule(self):
        lire = lambda: self.api().get("/api/identite-publique/").data["statistiques"]["taux_reussite"]
        self.assertIsNone(lire())
        for eleve, moyenne in zip(self.eleves, (15, 12, 11, 7)):
            Bulletin.objects.create(eleve=eleve, trimestre=1, moyenne_generale=moyenne)
        self.assertEqual(lire(), "75.0%")

    def test_17_solde_financier_cache_aux_enseignants(self):
        self.assertIsNone(self.api(self.prof).get("/api/eleves/").data["results"][0]["solde_restant"])
        self.assertIsNotNone(self.api(self.parent).get("/api/eleves/").data["results"][0]["solde_restant"])


class BaseDeDonneesTests(SimpleTestCase):
    """La production ne doit jamais basculer en silence sur une base temporaire."""

    def configurer(self, debug, **variables):
        return configurer_base(lambda cle, default="": variables.get(cle, default), debug, Path("dossier"))

    def test_production_sans_base_refusee(self):
        with self.assertRaisesMessage(ImproperlyConfigured, "DATABASE_URL"):
            self.configurer(False)

    def test_production_refuse_sqlite(self):
        with self.assertRaises(ImproperlyConfigured):
            self.configurer(False, DATABASE_URL="sqlite:///db.sqlite3")

    def test_hote_introuvable_reste_sur_postgresql(self):
        base = self.configurer(False, DATABASE_URL="postgres://u:p@hote-supprime.invalid/ecole")
        self.assertEqual(base["ENGINE"], "django.db.backends.postgresql")
        self.assertEqual(base["HOST"], "hote-supprime.invalid")
        self.assertEqual(base["OPTIONS"]["sslmode"], "require")

    def test_sqlite_permis_en_developpement(self):
        self.assertEqual(self.configurer(True)["ENGINE"], "django.db.backends.sqlite3")

    def test_deploiement_arrete_si_base_injoignable(self):
        with mock.patch("comptes.management.commands.verifier_base.connection") as connexion:
            connexion.ensure_connection.side_effect = OperationalError("hote introuvable")
            with self.assertRaisesMessage(CommandError, "la base de donnees ne repond pas"):
                call_command("verifier_base")


def image_test(taille=(60, 60), format_image="PNG"):
    from PIL import Image
    tampon = io.BytesIO()
    Image.new("RGB", taille, (20, 60, 120)).save(tampon, format=format_image)
    return tampon.getvalue()


def texte_pdf(contenu):
    """Texte des flux d'un PDF ReportLab."""
    import base64
    import zlib
    morceaux = []
    for flux in re.findall(rb"stream\r?\n(.*?)endstream", contenu, re.S):
        try:
            morceaux.append(zlib.decompress(base64.a85decode(b"<~" + flux.strip(), adobe=True)))
        except Exception:
            continue
    return b"\n".join(morceaux).decode("latin-1")


class LivraisonEcoleTests(BaseAudit):
    """Points indispensables avant de confier l'application a une ecole."""

    def client_de(self, utilisateur):
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION="Token " + Token.objects.get_or_create(user=utilisateur)[0].key)
        return client

    def ajouter_photo(self, eleve, **options):
        eleve.photo.save("photo.png", ContentFile(image_test(**options)), save=True)
        return eleve.photo

    # --- fichiers
    def test_fichiers_conserves_en_base(self):
        photo = self.ajouter_photo(self.eleves[0])
        self.assertTrue(FichierStocke.objects.filter(nom=photo.name).exists())
        self.assertFalse((Path(settings.MEDIA_ROOT) / photo.name).exists())
        self.assertTrue(Eleve.objects.get(pk=self.eleves[0].pk).photo.read().startswith(b"\x89PNG"))

    def test_grande_photo_reduite(self):
        from PIL import Image
        photo = self.ajouter_photo(self.eleves[0], taille=(3000, 1500))
        self.assertEqual(Image.open(io.BytesIO(photo.storage.open(photo.name).read())).size, (1000, 500))

    def test_photo_inaccessible_sans_lien_signe(self):
        photo = self.ajouter_photo(self.eleves[0])
        autre = self.ajouter_photo(self.eleves[1])
        self.assertEqual(self.client.get("/media/" + photo.name).status_code, 403)
        self.assertEqual(self.client.get("/media/" + photo.name + "?s=" + autre.url.split("?s=")[1]).status_code, 403)
        self.assertEqual(self.client.get("/media/logo_ecole/../" + photo.name).status_code, 404)
        self.assertEqual(self.client.get(photo.url).status_code, 200)
        adresse = photo.url
        with mock.patch("django.core.signing.time.time", return_value=__import__("time").time() + 13 * 3600):
            self.assertEqual(self.client.get(adresse).status_code, 403)

    def test_logo_reste_public(self):
        parametres = Parametres.charger()
        parametres.logo.save("logo.png", ContentFile(image_test()), save=True)
        self.assertEqual(self.client.get(parametres.logo.url).status_code, 200)

    def test_ancienne_photo_supprimee(self):
        ancienne = self.ajouter_photo(self.eleves[0]).name
        nouvelle = self.ajouter_photo(self.eleves[0]).name
        self.assertFalse(FichierStocke.objects.filter(nom=ancienne).exclude(nom=nouvelle).exists())
        self.eleves[0].delete()
        self.assertFalse(FichierStocke.objects.filter(nom=nouvelle).exists())

    def test_cachet_et_signature_reserves_a_l_administrateur(self):
        for utilisateur, visible in ((self.admin, True), (self.prof, False), (self.parent, False)):
            donnees = self.client_de(utilisateur).get("/api/parametres/").json()
            self.assertEqual("cachet" in donnees, visible)
            self.assertEqual("signature" in donnees, visible)

    # --- mots de passe
    def test_changer_son_mot_de_passe(self):
        client = self.client_de(self.parent)
        url = "/api/mot-de-passe/"
        self.assertEqual(client.post(url, {"ancien": "faux", "nouveau": "Baobab-Lagune-4471"}).status_code, 400)
        self.assertEqual(client.post(url, {"ancien": "Test2026!", "nouveau": "12345678"}).status_code, 400)
        reponse = client.post(url, {"ancien": "Test2026!", "nouveau": "Baobab-Lagune-4471"})
        self.assertEqual(reponse.status_code, 200)
        self.parent.refresh_from_db()
        self.assertTrue(self.parent.check_password("Baobab-Lagune-4471"))
        self.assertEqual(client.get("/api/whoami/").status_code, 401)  # ancien jeton coupe
        client.credentials(HTTP_AUTHORIZATION="Token " + reponse.json()["token"])
        self.assertEqual(client.get("/api/whoami/").status_code, 200)

    def test_mot_de_passe_remplace_par_l_administrateur_deconnecte(self):
        client_parent = self.client_de(self.parent)
        reponse = self.client_de(self.admin).patch(f"/api/parents/{self.parent.pk}/", {"password": "Baobab-Lagune-4471"})
        self.assertEqual(reponse.status_code, 200)
        self.assertEqual(client_parent.get("/api/whoami/").status_code, 401)

    def test_enseignant_approuve_sans_classe_attribuee_d_office(self):
        demande = DemandeInscription.objects.create(
            type_compte="enseignant", username_souhaite="nouveau.prof", mot_de_passe_hache="x",
            first_name="Ama", last_name="PROF", specialite="Algebre",
        )
        reponse = self.client_de(self.admin).post(f"/api/demandes-acces/{demande.pk}/approuver/")
        self.assertEqual(reponse.status_code, 200)
        self.assertIn("classes", reponse.json()["detail"])
        self.assertEqual(Enseignant.objects.get(username="nouveau.prof").classes.count(), 0)

    # --- sauvegarde
    def test_sauvegarde_reservee_a_l_administrateur(self):
        self.assertEqual(self.client_de(self.prof).get("/api/sauvegarde/").status_code, 403)
        self.assertEqual(self.client_de(self.parent).get("/api/sauvegarde/").status_code, 403)
        self.assertEqual(APIClient().get("/api/sauvegarde/").status_code, 401)

    # --- bulletin
    def bulletin(self, **note):
        from scolarite.services import generer_bulletin
        Note.objects.create(eleve=self.eleves[0], matiere=self.maths, trimestre=1, type_evaluation="devoir", valeur=12, **note)
        return texte_pdf(generer_bulletin(self.eleves[0], 1).fichier_pdf.read())

    def test_bulletin_n_invente_rien(self):
        Enseignant.objects.create_user(username="autre", password="x", first_name="Mauvais", last_name="PROFESSEUR").matieres.add(self.maths)
        self.prof.matieres.clear()
        texte = self.bulletin()
        self.assertIn("DISCIPLINE", texte)
        for invente in ("DATEY", "HOUESSE", "PROFESSEUR", "Retards : 00", "Punitions : 00"):
            self.assertNotIn(invente, texte)

    def test_note_saisie_par_l_administration(self):
        Administrateur.objects.filter(pk=self.admin.pk).update(first_name="Dir", last_name="SECRETAIRE")
        Enseignant.objects.filter(pk=self.prof.pk).update(first_name="Yao", last_name="PROFMATHS")
        texte = self.bulletin(enseignant=self.admin)
        self.assertNotIn("SECRETAIRE", texte)
        self.assertIn("PROFMATHS", texte)

    def test_bulletin_leger_avec_cachet_et_signature(self):
        from scolarite.services import generer_bulletin
        parametres = Parametres.charger()
        contenu = (Path(settings.BASE_DIR).parent / "logo_officiel_ecole.png").read_bytes()
        for champ in ("logo", "cachet", "signature"):
            getattr(parametres, champ).save(champ + ".png", ContentFile(contenu), save=True)
        self.bulletin()
        self.assertLess(generer_bulletin(self.eleves[0], 1).fichier_pdf.size, 250_000)

    def test_bulletin_affiche_titulaire_et_parametres(self):
        Enseignant.objects.filter(pk=self.prof.pk).update(first_name="Yao", last_name="TITULAIRE")
        self.classe.titulaire = self.prof
        self.classe.save()
        Parametres.charger()
        Parametres.objects.update(telephone="22 00 11 22", nom_signataire="Mme DIRECTRICE")
        texte = self.bulletin()
        for attendu in ("TITULAIRE", "22 00 11 22", "DIRECTRICE"):
            self.assertIn(attendu, texte)


class SauvegardeRestaurationTests(TransactionTestCase):
    def test_sauvegarde_puis_restauration_complete(self):
        import tempfile
        classe = Classe.objects.create(nom="6e S", niveau="6e", annee_scolaire="2026-2027")
        prof = Enseignant.objects.create_user(username="prof_s", password="Test2026!")
        prof.classes.add(classe)
        classe.titulaire = prof
        classe.save()
        eleve = Eleve.objects.create(matricule="S1", nom="Sauve", prenom="Té", date_naissance=date(2013, 1, 1), sexe="F", classe=classe)
        eleve.photo.save("photo.png", ContentFile(image_test()), save=True)
        with tempfile.TemporaryDirectory() as dossier:
            call_command("sauvegarder", dossier, stdout=io.StringIO())
            fichier = next(Path(dossier).glob("*.json.gz"))
            with self.assertRaises(CommandError):
                call_command("restaurer", str(fichier))
            eleve.delete()
            Eleve.objects.create(matricule="INTRUS", nom="X", prenom="Y", date_naissance=date(2013, 1, 1), sexe="M")
            call_command("restaurer", str(fichier), confirmer=True, stdout=io.StringIO())
            abime = Path(dossier) / "abime.json"
            abime.write_text("pas une sauvegarde")
            with self.assertRaises(Exception):
                call_command("restaurer", str(abime), confirmer=True, stdout=io.StringIO())
        restaure = Eleve.objects.get()
        self.assertEqual((restaure.matricule, restaure.prenom, restaure.classe.titulaire.username), ("S1", "Té", "prof_s"))
        self.assertTrue(restaure.photo.read().startswith(b"\x89PNG"))
        self.assertTrue(Enseignant.objects.get().check_password("Test2026!"))
        # Les numeros automatiques repartent apres les donnees restaurees.
        Eleve.objects.create(matricule="S2", nom="Suite", prenom="A", date_naissance=date(2013, 1, 1), sexe="M")
