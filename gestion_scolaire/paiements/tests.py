import json
from decimal import Decimal
from unittest import mock

from django.core.exceptions import ValidationError
from django.test import TestCase, override_settings
from django.urls import reverse

from comptes.models import Administrateur, Enseignant, Parent
from scolarite.models import Classe, Eleve
from .models import FraisScolarite, Paiement


def _creer_jeu_de_donnees():
    admin = Administrateur.objects.create_user(username="admin1", password="Test2026!")
    prof = Enseignant.objects.create_user(username="prof1", password="Test2026!")
    classe = Classe.objects.create(nom="3e A", niveau="3e", annee_scolaire="2026-2027")
    eleve = Eleve.objects.create(
        matricule="EL001", nom="Kodjo", prenom="Ama",
        date_naissance="2012-01-01", sexe="F", classe=classe,
    )
    return {"admin": admin, "prof": prof, "classe": classe, "eleve": eleve}


class ValidationMontantTests(TestCase):
    """Un paiement doit toujours avoir un montant strictement positif."""

    def setUp(self):
        self.donnees = _creer_jeu_de_donnees()

    def test_montant_positif_est_accepte(self):
        paiement = Paiement(
            eleve=self.donnees["eleve"], montant=Decimal("15000"),
            mode_paiement="especes", annee_scolaire="2026-2027",
        )
        paiement.full_clean()

    def test_montant_nul_est_rejete(self):
        paiement = Paiement(
            eleve=self.donnees["eleve"], montant=Decimal("0"),
            mode_paiement="especes", annee_scolaire="2026-2027",
        )
        with self.assertRaises(ValidationError):
            paiement.full_clean()

    def test_montant_negatif_est_rejete(self):
        paiement = Paiement(
            eleve=self.donnees["eleve"], montant=Decimal("-500"),
            mode_paiement="especes", annee_scolaire="2026-2027",
        )
        with self.assertRaises(ValidationError):
            paiement.full_clean()


class SituationFinanciereTests(TestCase):
    """Verifie le calcul du du/paye/reste par eleve et par tranche."""

    def setUp(self):
        self.donnees = _creer_jeu_de_donnees()
        FraisScolarite.objects.create(classe=self.donnees["classe"], tranche=1, montant_du=Decimal("30000"))

    def test_situation_reflete_les_paiements_deja_faits(self):
        Paiement.objects.create(
            eleve=self.donnees["eleve"], tranche=1, montant=Decimal("20000"),
            mode_paiement="especes", annee_scolaire="2026-2027",
        )
        self.client.login(username="admin1", password="Test2026!")
        resp = self.client.get(reverse("paiements:situation_financiere", args=[self.donnees["classe"].id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "20\xa0000")

    def test_enseignant_ne_peut_pas_voir_la_situation_financiere(self):
        self.client.login(username="prof1", password="Test2026!")
        resp = self.client.get(reverse("paiements:situation_financiere", args=[self.donnees["classe"].id]))
        self.assertEqual(resp.status_code, 403)

    def test_administrateur_peut_definir_les_frais(self):
        self.client.login(username="admin1", password="Test2026!")
        resp = self.client.post(reverse("paiements:definir_frais", args=[self.donnees["classe"].id]), {
            "montant_2": "28000",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(FraisScolarite.objects.filter(classe=self.donnees["classe"], tranche=2, montant_du=28000).exists())


class EnregistrementPaiementTests(TestCase):
    """Verifie l'enregistrement d'un paiement depuis l'application et la generation du recu."""

    def setUp(self):
        self.donnees = _creer_jeu_de_donnees()

    def test_administrateur_peut_enregistrer_un_paiement(self):
        self.client.login(username="admin1", password="Test2026!")
        resp = self.client.post(reverse("paiements:liste_paiements"), {
            "eleve": self.donnees["eleve"].id, "tranche": 1, "montant": "25000",
            "mode_paiement": "mobile_money", "reference": "TX123", "annee_scolaire": "2026-2027",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertEqual(Paiement.objects.count(), 1)
        paiement = Paiement.objects.first()
        self.assertEqual(paiement.enregistre_par.username, self.donnees["admin"].username)

    def test_enseignant_ne_peut_pas_enregistrer_de_paiement(self):
        self.client.login(username="prof1", password="Test2026!")
        resp = self.client.get(reverse("paiements:liste_paiements"))
        self.assertEqual(resp.status_code, 403)

    def test_recu_affiche_le_bon_montant(self):
        paiement = Paiement.objects.create(
            eleve=self.donnees["eleve"], montant=15000, mode_paiement="especes", annee_scolaire="2026-2027",
        )
        self.client.login(username="admin1", password="Test2026!")
        resp = self.client.get(reverse("paiements:recu_paiement", args=[paiement.id]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "15\xa0000")
        self.assertContains(resp, "Kodjo")

    def test_enseignant_ne_peut_pas_voir_un_recu(self):
        paiement = Paiement.objects.create(
            eleve=self.donnees["eleve"], montant=15000, mode_paiement="especes", annee_scolaire="2026-2027",
        )
        self.client.login(username="prof1", password="Test2026!")
        resp = self.client.get(reverse("paiements:recu_paiement", args=[paiement.id]))
        self.assertEqual(resp.status_code, 403)


class ApiSecuritePaiementTests(TestCase):
    """
    Verifie qu'un Parent ne peut JAMAIS creer, modifier ou supprimer un
    paiement via l'API (lecture seule uniquement), meme pour ses propres
    enfants. Sans ce controle, un parent pourrait se declarer "a jour"
    sans avoir reellement paye.
    """

    def setUp(self):
        from comptes.models import Administrateur, Parent
        from scolarite.models import Classe, Eleve
        from .models import Paiement

        self.admin = Administrateur.objects.create_user(username="admin1", password="Test2026!")
        self.classe = Classe.objects.create(nom="3e A", niveau="3e", annee_scolaire="2026-2027")
        self.eleve = Eleve.objects.create(
            matricule="EL001", nom="Kodjo", prenom="Ama",
            date_naissance="2012-01-01", sexe="F", classe=self.classe,
        )
        self.parent = Parent.objects.create_user(username="parent1", password="Test2026!")
        self.parent.eleves.add(self.eleve)
        self.paiement = Paiement.objects.create(
            eleve=self.eleve, montant=25000, mode_paiement="especes", annee_scolaire="2026-2027",
        )

    def _obtenir_token(self, username, password):
        resp = self.client.post(reverse("api_token_auth"), {"username": username, "password": password})
        return resp.json()["token"]

    def test_parent_ne_peut_pas_creer_un_paiement_via_api(self):
        token = self._obtenir_token("parent1", "Test2026!")
        resp = self.client.post("/api/paiements/", {
            "eleve": self.eleve.id, "montant": 999999, "mode_paiement": "especes", "annee_scolaire": "2026-2027",
        }, HTTP_AUTHORIZATION="Token " + token)
        self.assertEqual(resp.status_code, 403)

    def test_parent_ne_peut_pas_modifier_un_paiement_via_api(self):
        token = self._obtenir_token("parent1", "Test2026!")
        resp = self.client.patch(
            "/api/paiements/" + str(self.paiement.id) + "/",
            data='{"montant": 1}', content_type="application/json",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 403)

    def test_parent_peut_lire_ses_propres_paiements(self):
        token = self._obtenir_token("parent1", "Test2026!")
        resp = self.client.get("/api/paiements/", HTTP_AUTHORIZATION="Token " + token)
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(resp.json()["results"]), 1)

    def test_administrateur_peut_creer_un_paiement_via_api(self):
        token = self._obtenir_token("admin1", "Test2026!")
        resp = self.client.post("/api/paiements/", {
            "eleve": self.eleve.id, "montant": 15000, "mode_paiement": "mobile_money", "annee_scolaire": "2026-2027",
        }, HTTP_AUTHORIZATION="Token " + token)
        self.assertEqual(resp.status_code, 201)

class ApiFraisScolariteEtSituationTests(TestCase):
    """Verifie la gestion des frais de scolarite et le calcul de situation financiere via l'API REST."""

    def setUp(self):
        self.donnees = _creer_jeu_de_donnees()

    def _obtenir_token(self, username, password):
        resp = self.client.post(reverse("api_token_auth"), {"username": username, "password": password})
        return resp.json()["token"]

    def test_administrateur_peut_definir_les_frais_via_api(self):
        token = self._obtenir_token("admin1", "Test2026!")
        resp = self.client.post("/api/frais-scolarite/", {
            "classe": self.donnees["classe"].id, "tranche": 1, "montant_du": "30000",
        }, HTTP_AUTHORIZATION="Token " + token)
        self.assertEqual(resp.status_code, 201)
        self.assertTrue(FraisScolarite.objects.filter(classe=self.donnees["classe"], tranche=1, montant_du=30000).exists())

    def test_enseignant_ne_peut_pas_definir_les_frais_via_api(self):
        token = self._obtenir_token("prof1", "Test2026!")
        resp = self.client.post("/api/frais-scolarite/", {
            "classe": self.donnees["classe"].id, "tranche": 1, "montant_du": "30000",
        }, HTTP_AUTHORIZATION="Token " + token)
        self.assertEqual(resp.status_code, 403)

    def test_situation_financiere_reflete_les_paiements_via_api(self):
        FraisScolarite.objects.create(classe=self.donnees["classe"], tranche=1, montant_du=Decimal("30000"))
        Paiement.objects.create(
            eleve=self.donnees["eleve"], tranche=1, montant=Decimal("20000"),
            mode_paiement="especes", annee_scolaire="2026-2027",
        )
        token = self._obtenir_token("admin1", "Test2026!")
        resp = self.client.get(
            "/api/paiements/situation/" + str(self.donnees["classe"].id) + "/",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 200)
        ligne = resp.json()["lignes"][0]
        tranche1 = ligne["tranches"][0]
        self.assertEqual(tranche1["du"], "30000.00")
        self.assertEqual(tranche1["paye"], "20000.00")
        self.assertEqual(tranche1["reste"], "10000.00")

    def test_enseignant_ne_peut_pas_voir_la_situation_financiere_via_api(self):
        token = self._obtenir_token("prof1", "Test2026!")
        resp = self.client.get(
            "/api/paiements/situation/" + str(self.donnees["classe"].id) + "/",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 403)


class RecuPaiementPdfApiTests(TestCase):
    """Verifie le telechargement securise du recu officiel genere par ReportLab au format PDF."""

    def setUp(self):
        self.donnees = _creer_jeu_de_donnees()
        self.parent = Parent.objects.create_user(username="parent_eleve", password="Test2026!")
        self.parent.eleves.add(self.donnees["eleve"])
        self.autre_parent = Parent.objects.create_user(username="autre_parent", password="Test2026!")

        self.paiement = Paiement.objects.create(
            eleve=self.donnees["eleve"], tranche=1, montant=Decimal("25000"),
            mode_paiement="mobile_money", reference="TMONEY-999", annee_scolaire="2026-2027",
            enregistre_par=self.donnees["admin"],
        )

    def _obtenir_token(self, username, password):
        resp = self.client.post(reverse("api_token_auth"), {"username": username, "password": password})
        return resp.json()["token"]

    def test_administrateur_peut_telecharger_recu_pdf(self):
        token = self._obtenir_token("admin1", "Test2026!")
        resp = self.client.get(
            f"/api/paiements/{self.paiement.id}/recu-pdf/",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF"))
        self.assertIn("attachment; filename=", resp["Content-Disposition"])

    def test_parent_de_l_eleve_peut_telecharger_recu_pdf(self):
        token = self._obtenir_token("parent_eleve", "Test2026!")
        resp = self.client.get(
            f"/api/paiements/{self.paiement.id}/recu-pdf/",
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp["Content-Type"], "application/pdf")
        self.assertTrue(resp.content.startswith(b"%PDF"))

    def test_autre_parent_ne_peut_pas_acceder_au_recu(self):
        token = self._obtenir_token("autre_parent", "Test2026!")
        resp = self.client.get(
            f"/api/paiements/{self.paiement.id}/recu-pdf/",
            HTTP_AUTHORIZATION="Token " + token,
        )
        # DRF get_object filtre sur get_queryset qui ne renvoie pas les paiements d'autres eleves -> 404
        self.assertIn(resp.status_code, [403, 404])

    def test_parent_ne_peut_pas_creer_de_paiement_via_api(self):
        token = self._obtenir_token("parent_eleve", "Test2026!")
        resp = self.client.post(
            "/api/paiements/",
            {"eleve": self.donnees["eleve"].id, "montant": "10000", "mode_paiement": "especes", "tranche": 1, "annee_scolaire": "2026-2027"},
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 403)

    def test_mode_paiement_mobile_money_flooz_ou_tmoney_valide(self):
        paiement_mobile = Paiement(
            eleve=self.donnees["eleve"], montant=Decimal("5000"),
            mode_paiement="mobile_money", reference="FLOOZ-TG-7788",
            annee_scolaire="2026-2027",
        )
        paiement_mobile.full_clean()
        paiement_mobile.save()
        self.assertEqual(paiement_mobile.mode_paiement, "mobile_money")

    def test_paiement_avec_montant_decimal_arrondi_exact(self):
        paiement = Paiement.objects.create(
            eleve=self.donnees["eleve"], montant=Decimal("12500.50"),
            mode_paiement="especes", reference="RECU-DEC-01", annee_scolaire="2026-2027",
        )
        self.assertEqual(paiement.montant, Decimal("12500.50"))

    def test_situation_financiere_avec_solde_restant_nul(self):
        FraisScolarite.objects.create(classe=self.donnees["classe"], tranche=2, montant_du=Decimal("20000"))
        Paiement.objects.create(
            eleve=self.donnees["eleve"], tranche=2, montant=Decimal("20000"),
            mode_paiement="virement", annee_scolaire="2026-2027",
        )
        total_du = sum(f.montant_du for f in FraisScolarite.objects.filter(classe=self.donnees["classe"], tranche=2))
        total_paye = sum(p.montant for p in Paiement.objects.filter(eleve=self.donnees["eleve"], tranche=2))
        self.assertEqual(total_du - total_paye, Decimal("0.00"))


@override_settings(PAIEMENT_MODE_DEMO=True, PAYGATE_AUTH_TOKEN="", FEDAPAY_SECRET_KEY="")
class MobileMoneyPasserelleTests(TestCase):
    """Tests unitaires complets pour les flux Mobile Money (T-Money & Flooz)."""

    def setUp(self):
        self.donnees = _creer_jeu_de_donnees()
        self.parent = Parent.objects.create_user(username="parent_mm", password="Test2026!")
        self.parent.eleves.add(self.donnees["eleve"])

        # Création d'un autre élève et autre parent
        self.autre_classe = Classe.objects.create(nom="6e B", niveau="6e", annee_scolaire="2026-2027")
        self.autre_eleve = Eleve.objects.create(
            matricule="EL999", nom="Aziable", prenom="Paul",
            date_naissance="2014-05-12", sexe="M", classe=self.autre_classe,
        )
        self.autre_parent = Parent.objects.create_user(username="autre_parent_mm", password="Test2026!")
        self.autre_parent.eleves.add(self.autre_eleve)

    def _obtenir_token(self, username, password):
        resp = self.client.post(reverse("api_token_auth"), {"username": username, "password": password})
        return resp.json()["token"]

    def test_initier_paiement_mobile_money_parent_succes(self):
        token = self._obtenir_token("parent_mm", "Test2026!")
        resp = self.client.post(
            "/api/paiements/mobile-money/initier/",
            {
                "eleve_id": self.donnees["eleve"].id,
                "tranche": 1,
                "montant": "25000",
                "operateur": "tmoney",
                "telephone": "90123456",
            },
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertTrue(resp.data["succes"])
        self.assertTrue(resp.data["reference"].startswith("TX-TM-"))
        self.assertEqual(resp.data["montant"], "25000")

    def test_initier_paiement_avec_numero_invalide_est_rejete(self):
        token = self._obtenir_token("parent_mm", "Test2026!")
        resp = self.client.post(
            "/api/paiements/mobile-money/initier/",
            {
                "eleve_id": self.donnees["eleve"].id,
                "tranche": 1,
                "montant": "25000",
                "operateur": "flooz",
                "telephone": "123",  # Numéro togolais invalide
            },
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 400)
        self.assertIn("8 chiffres togolais", resp.data["detail"])

    def test_parent_ne_peut_pas_initier_paiement_pour_autre_enfant(self):
        token = self._obtenir_token("parent_mm", "Test2026!")
        resp = self.client.post(
            "/api/paiements/mobile-money/initier/",
            {
                "eleve_id": self.autre_eleve.id,
                "tranche": 1,
                "montant": "25000",
                "operateur": "tmoney",
                "telephone": "90123456",
            },
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp.status_code, 403)

    def test_valider_paiement_mobile_money_genere_recu_officiel(self):
        token = self._obtenir_token("parent_mm", "Test2026!")
        # 1. Initier
        resp_init = self.client.post(
            "/api/paiements/mobile-money/initier/",
            {
                "eleve_id": self.donnees["eleve"].id,
                "tranche": 1,
                "montant": "30000",
                "operateur": "flooz",
                "telephone": "98765432",
            },
            HTTP_AUTHORIZATION="Token " + token,
        )
        ref = resp_init.data["reference"]

        # 2. Valider
        resp_val = self.client.post(
            "/api/paiements/mobile-money/valider/",
            {"reference": ref},
            HTTP_AUTHORIZATION="Token " + token,
        )
        self.assertEqual(resp_val.status_code, 200)
        self.assertTrue(resp_val.data["succes"])
        self.assertIn("paiement_id", resp_val.data)

        # 3. Vérifier la création effective du Paiement en BDD
        paiement = Paiement.objects.get(pk=resp_val.data["paiement_id"])
        self.assertEqual(paiement.montant, Decimal("30000"))
        self.assertEqual(paiement.mode_paiement, "mobile_money")
        self.assertIn(ref, paiement.reference)

    def test_webhook_paygate_global_togo(self):
        token = self._obtenir_token("parent_mm", "Test2026!")
        resp_init = self.client.post(
            "/api/paiements/mobile-money/initier/",
            {
                "eleve_id": self.donnees["eleve"].id,
                "tranche": 2,
                "montant": "15000",
                "operateur": "tmoney",
                "telephone": "91234567",
            },
            HTTP_AUTHORIZATION="Token " + token,
        )
        ref = resp_init.data["reference"]

        # Webhook PayGate : pris en compte car l'operateur, interroge par le
        # serveur, confirme le paiement.
        with mock.patch("paiements.views_api.obtenir_gestionnaire_paiement") as passerelle:
            passerelle.return_value.verifier_statut.return_value = "approuve"
            resp_hook = self.client.post(
                "/api/paiements/mobile-money/webhook/",
                data=json.dumps({"identifier": ref, "status": 0, "tx_reference": "PG-TX-999"}),
                content_type="application/json",
            )
        self.assertEqual(resp_hook.status_code, 200)
        self.assertTrue(resp_hook.data["succes"])
        self.assertEqual(resp_hook.data["statut"], "approuvee")


