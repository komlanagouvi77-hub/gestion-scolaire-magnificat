// src/App.jsx
import { useState, useEffect, lazy, Suspense } from "react";
import { obtenirTokenStocke, obtenirUtilisateurStocke, obtenirRoleStocke, enregistrerSession, effacerSession, fermerSessionServeur, recupererProfil, nomAffichage, obtenirParametres, EVENEMENT_SESSION_EXPIREE } from "./api.js";
import { useMessagesNonLus } from "./messagerie.js";
import Sidebar, { ONGLETS_PAR_ROLE } from "./components/Sidebar.jsx";
import Header from "./components/Header.jsx";
import Login from "./pages/Login.jsx";
import ResourcePage, { CONFIG_RESSOURCES } from "./pages/ResourcePage.jsx";
import ErrorBoundary from "./components/ErrorBoundary.jsx";
import Spinner from "./components/Spinner.jsx";

// Chaque page est telechargee a sa premiere ouverture : l'ecran de connexion
// s'affiche vite meme avec une connexion mobile lente.
const DemandeAcces = lazy(function () { return import("./pages/DemandeAcces.jsx"); });
const GestionDemandesAcces = lazy(function () { return import("./pages/GestionDemandesAcces.jsx"); });
const Dashboard = lazy(function () { return import("./pages/Dashboard.jsx"); });
const ElevesParClasse = lazy(function () { return import("./pages/ElevesParClasse.jsx"); });
const Annonces = lazy(function () { return import("./pages/Annonces.jsx"); });
const ParametresEcole = lazy(function () { return import("./pages/ParametresEcole.jsx"); });
const SuiviSaisie = lazy(function () { return import("./pages/SuiviSaisie.jsx"); });
const ImportEleves = lazy(function () { return import("./pages/ImportEleves.jsx"); });
const GestionClasses = lazy(function () { return import("./pages/GestionClasses.jsx"); });
const GestionMatieres = lazy(function () { return import("./pages/GestionMatieres.jsx"); });
const GestionEnseignants = lazy(function () { return import("./pages/GestionEnseignants.jsx"); });
const GestionParents = lazy(function () { return import("./pages/GestionParents.jsx"); });
const GestionPaiements = lazy(function () { return import("./pages/GestionPaiements.jsx"); });
const GestionBulletins = lazy(function () { return import("./pages/GestionBulletins.jsx"); });
const EmploiDuTemps = lazy(function () { return import("./pages/EmploiDuTemps.jsx"); });
const Messagerie = lazy(function () { return import("./pages/Messagerie.jsx"); });
const GestionNotes = lazy(function () { return import("./pages/GestionNotes.jsx"); });
const GestionAbsences = lazy(function () { return import("./pages/GestionAbsences.jsx"); });
const Evenements = lazy(function () { return import("./pages/Evenements.jsx"); });
const GestionConges = lazy(function () { return import("./pages/GestionConges.jsx"); });
const SituationFinanciere = lazy(function () { return import("./pages/SituationFinanciere.jsx"); });
const MonCompte = lazy(function () { return import("./pages/MonCompte.jsx"); });
const MotDePasseOublie = lazy(function () { return import("./pages/MotDePasseOublie.jsx"); });
const FicheEleve = lazy(function () { return import("./pages/FicheEleve.jsx"); });

function lirePageDepuisUrl() {
  const hash = window.location.hash.replace(/^#\//, "");
  // Adresses des pages publiques (liens du site vitrine) : une personne deja
  // connectee arrive sur son tableau de bord.
  if (!hash || hash === "connexion" || (hash === "demande-acces" && obtenirTokenStocke())) return "dashboard";
  return hash;
}

export default function App() {
  const [token, setToken] = useState(obtenirTokenStocke());
  const [utilisateur, setUtilisateur] = useState(obtenirUtilisateurStocke());
  const [role, setRole] = useState(obtenirRoleStocke());
  const [page, setPage] = useState(lirePageDepuisUrl());
  const [parametres, setParametres] = useState(null);
  const [sessionExpiree, setSessionExpiree] = useState(false);
  const [menuMobileOuvert, setMenuMobileOuvert] = useState(false);
  const [langue, setLangue] = useState(function () {
    return localStorage.getItem("magnificat_langue") === "en" ? "en" : "fr";
  });
  const [theme, setTheme] = useState(function () {
    return localStorage.getItem("magnificat_theme") || "light";
  });

  const changerLangue = function (evenement) {
    const nouvelleLangue = evenement.target.value === "en" ? "en" : "fr";
    localStorage.setItem("magnificat_langue", nouvelleLangue);
    setLangue(nouvelleLangue);
  };

  const basculerTheme = function () {
    setTheme(function (t) {
      const nouveau = t === "dark" ? "light" : "dark";
      localStorage.setItem("magnificat_theme", nouveau);
      return nouveau;
    });
  };

  useEffect(function () {
    document.documentElement.lang = langue;
  }, [langue]);

  useEffect(function () {
    document.documentElement.classList.toggle("dark", theme === "dark");
    document.documentElement.setAttribute("data-theme", theme);
  }, [theme]);



  useEffect(function () {
    const gererChangement = function () { setPage(lirePageDepuisUrl()); };
    window.addEventListener("hashchange", gererChangement);
    return function () { window.removeEventListener("hashchange", gererChangement); };
  }, []);

  useEffect(function () { setMenuMobileOuvert(false); }, [page]);

  useEffect(function () {
    if (token && !role) {
      recupererProfil(token).then(function (profil) {
        const nomAffiche = nomAffichage(profil, utilisateur);
        setRole(profil.role);
        setUtilisateur(nomAffiche);
        enregistrerSession(token, nomAffiche, profil.role);
      }).catch(function () {});
    }
  }, [token, role, utilisateur]);

  const chargerParametres = function () {
    if (token) {
      obtenirParametres(token).then(function (p) { setParametres(p); }).catch(function () {});
    }
  };

  useEffect(chargerParametres, [token]);

  const gererConnexion = function (tok, user, r) {
    setSessionExpiree(false);
    setToken(tok);
    setUtilisateur(user);
    setRole(r);
    setPage("dashboard");
    window.location.hash = "#/dashboard";
  };

  const seDeconnecter = function () {
    effacerSession();
    setToken(null);
    setUtilisateur(null);
    setRole(null);
    setParametres(null);
    window.location.hash = "";
  };

  const demanderDeconnexion = function () {
    fermerSessionServeur(token);
    seDeconnecter();
  };

  useEffect(function () {
    const gererExpiration = function () {
      setSessionExpiree(true);
      seDeconnecter();
    };
    window.addEventListener(EVENEMENT_SESSION_EXPIREE, gererExpiration);
    return function () { window.removeEventListener(EVENEMENT_SESSION_EXPIREE, gererExpiration); };
  }, []);

  const messagesNonLus = useMessagesNonLus(token, role, page === "messagerie");

  if (page === "mot-de-passe-oublie" || page.indexOf("nouveau-mot-de-passe/") === 0) {
    const oublierSession = function () { effacerSession(); setToken(null); setUtilisateur(null); setRole(null); };
    return <Suspense fallback={<Spinner />}><MotDePasseOublie page={page} onTermine={oublierSession} /></Suspense>;
  }

  if (!token) {
    if (page === "demande-acces") {
      return <Suspense fallback={<Spinner />}><DemandeAcces langue={langue} onChangerLangue={changerLangue} /></Suspense>;
    }
    return <Login onConnecte={gererConnexion} sessionExpiree={sessionExpiree} langue={langue} onChangerLangue={changerLangue} />;
  }

  const anneeActive = parametres ? parametres.annee_scolaire_active : "";

  let contenuPage;
  if (page === "dashboard") {
    contenuPage = <Dashboard token={token} role={role} utilisateur={utilisateur} parametres={parametres} />;
  } else if (page === "eleves") {
    contenuPage = <ElevesParClasse token={token} role={role} />;
  } else if (page === "mon-compte") {
    contenuPage = <MonCompte token={token} utilisateur={utilisateur} onNouveauToken={function (t) { enregistrerSession(t, utilisateur, role); setToken(t); }} />;
  } else if (page === "annonces") {
    contenuPage = <Annonces token={token} role={role} />;
  } else if (page === "parametres") {
    contenuPage = <ParametresEcole token={token} onEnregistre={function (p) { setParametres(p); }} />;
  } else if (page === "suivi") {
    contenuPage = <SuiviSaisie token={token} />;
  } else if (page === "import") {
    contenuPage = <ImportEleves token={token} />;
  } else if (page === "classes-gestion") {
    contenuPage = <GestionClasses token={token} anneeActive={anneeActive} />;
  } else if (page === "matieres-gestion") {
    contenuPage = <GestionMatieres token={token} />;
  } else if (page === "enseignants-gestion") {
    contenuPage = <GestionEnseignants token={token} />;
  } else if (page === "parents-gestion") {
    contenuPage = <GestionParents token={token} />;
  } else if (page === "paiements-gestion" || page === "paiements") {
    contenuPage = <GestionPaiements token={token} role={role} anneeActive={anneeActive} />;
  } else if (page === "bulletins") {
    contenuPage = <GestionBulletins token={token} role={role} />;
  } else if (page === "demandes-acces") {
    contenuPage = <GestionDemandesAcces token={token} />;
  } else if (page === "emploi-du-temps") {
    contenuPage = <EmploiDuTemps token={token} role={role} parametres={parametres} />;
  } else if (page === "messagerie") {
    contenuPage = <Messagerie token={token} role={role} />;
  } else if (page === "notes") {
    contenuPage = <GestionNotes token={token} role={role} />;
  } else if (page === "absences") {
    contenuPage = <GestionAbsences token={token} role={role} />;
  } else if (page === "evenements") {
    contenuPage = <Evenements token={token} role={role} />;
  } else if (page === "conges" && (role === "enseignant" || role === "administrateur")) {
    contenuPage = <GestionConges token={token} role={role} />;
  } else if (page === "situation-financiere" && role === "administrateur") {
    contenuPage = <SituationFinanciere token={token} />;
  } else if (page.indexOf("fiche-eleve/") === 0) {
    contenuPage = <FicheEleve eleveId={page.slice("fiche-eleve/".length)} token={token} role={role} />;
  } else if (CONFIG_RESSOURCES[page]) {
    contenuPage = <ResourcePage nom={page} token={token} />;
  } else {
    contenuPage = <Dashboard token={token} role={role} utilisateur={utilisateur} parametres={parametres} />;
  }

  const nomEcole = parametres ? parametres.nom_ecole : null;

  const onglets = ONGLETS_PAR_ROLE[role] || ["dashboard"];
  const acces_autorise = page === "dashboard" || page === "mon-compte" || onglets.indexOf(page) !== -1 || page.indexOf("fiche-eleve/") === 0
    || (role === "administrateur" && (page === "paiements" || page === "paiements-gestion"));
  const page_connue = page.indexOf("fiche-eleve/") === 0 || page === "paiements"
    || Object.values(ONGLETS_PAR_ROLE).some(function (liste) { return liste.indexOf(page) !== -1; });
  if (!acces_autorise) {
    const anglais = langue === "en";
    contenuPage = (
      <div className="mag-card" style={{ maxWidth: "520px", margin: "3rem auto", textAlign: "center", padding: "2.5rem" }}>
        <div className="mag-stat-label" style={{ color: "var(--red-600)", marginBottom: "0.6rem" }}>{page_connue ? (anglais ? "Access denied" : "Accès refusé") : (anglais ? "Page not found" : "Page introuvable")}</div>
        <p style={{ color: "var(--ink-600)" }}>{page_connue
          ? (anglais ? "You do not have permission to access this page." : "Vous n'avez pas les droits nécessaires pour accéder à cette page.")
          : (anglais ? "This address does not match any page." : "Cette adresse ne correspond à aucune page de l'application.")}</p>
        <button type="button" className="mag-btn-primary" onClick={function () { window.location.hash = "#/dashboard"; }}>
          {anglais ? "Back to dashboard" : "Retour au tableau de bord"}
        </button>
      </div>
    );
  }

  return (
    <div className="react-shell">
      <Sidebar
        pageActive={page}
        utilisateur={utilisateur}
        role={role}
        langue={langue}
        nomEcole={nomEcole}
        anneeActive={anneeActive}
        logoUrl={parametres ? parametres.logo : null}
        onDeconnexion={demanderDeconnexion}
        mobileOuvert={menuMobileOuvert}
        onFermerMobile={function () { setMenuMobileOuvert(false); }}
        messagesNonLus={messagesNonLus}
      />
      <div className="react-zone-principale">
        <Header
          utilisateur={utilisateur}
          role={role}
          parametres={parametres}
          onDeconnexion={demanderDeconnexion}
          onBasculerMenu={function () { setMenuMobileOuvert(function (v) { return !v; }); }}
        />
        <main className="react-contenu" key={page}>
          <ErrorBoundary clePage={page}>
            <Suspense fallback={<Spinner texte="Chargement..." />}>{contenuPage}</Suspense>
          </ErrorBoundary>
        </main>
      </div>
    </div>
  );
}
