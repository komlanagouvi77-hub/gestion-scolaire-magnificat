// src/pages/ParametresEcole.jsx
import { useState, useEffect } from "react";
import { obtenirParametres, modifierParametres, modifierParametresAvecLogo, telechargerSauvegarde } from "../api.js";
import { Alerte } from "../components/Widgets.jsx";
import LogoEcole from "../components/LogoEcole.jsx";
import Spinner from "../components/Spinner.jsx";
import { TRIMESTRES, trimestresOuverts } from "../periodes.js";
import { Building2, GraduationCap } from "lucide-react";

export default function ParametresEcole({ token, onEnregistre }) {
  const [donnees, setDonnees] = useState(null);
  const [statut, setStatut] = useState("chargement");
  const [message, setMessage] = useState(null);
  const [nouveauLogo, setNouveauLogo] = useState(null);
  const [sauvegardeEnCours, setSauvegardeEnCours] = useState(false);
  const [enregistrementEnCours, setEnregistrementEnCours] = useState(false);

  useEffect(function () {
    obtenirParametres(token)
      .then(function (d) {
        setDonnees(d);
        setStatut("ok");
      })
      .catch(function () {
        setStatut("refuse");
      });
  }, [token]);

  const modifierChamp = function (champ, valeur) {
    const copie = Object.assign({}, donnees);
    copie[champ] = valeur;
    setDonnees(copie);
  };

  const ouverts = trimestresOuverts(donnees);

  const ouvrirTrimestre = function (choix) {
    const copie = Object.assign({}, donnees);
    TRIMESTRES.forEach(function (t) { copie["notes_verrouillees_t" + t.valeur] = t.valeur !== choix; });
    setDonnees(copie);
  };

  const sauvegarder = async function () {
    setMessage(null);
    setSauvegardeEnCours(true);
    try {
      await telechargerSauvegarde(token);
      setMessage({ type: "succes", texte: "Sauvegarde téléchargée. Conservez ce fichier en lieu sûr : il contient toutes les données de l'école." });
    } catch (err) {
      setMessage({ type: "erreur", texte: err.message });
    }
    setSauvegardeEnCours(false);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const soumettre = async function (evt) {
    evt.preventDefault();
    setMessage(null);
    setEnregistrementEnCours(true);
    try {
      let majoree = await modifierParametres(token, {
        nom_ecole: donnees.nom_ecole,
        adresse: donnees.adresse,
        telephone: donnees.telephone,
        email: donnees.email,
        annee_scolaire_active: donnees.annee_scolaire_active,
        systeme_periodes: donnees.systeme_periodes,
        notes_verrouillees_t1: donnees.notes_verrouillees_t1,
        notes_verrouillees_t2: donnees.notes_verrouillees_t2,
        notes_verrouillees_t3: donnees.notes_verrouillees_t3,
      });
      if (nouveauLogo) {
        const formulaire = new FormData();
        formulaire.append("logo", nouveauLogo);
        majoree = await modifierParametresAvecLogo(token, formulaire);
        setNouveauLogo(null);
      }
      setDonnees(majoree);
      setMessage({ type: "succes", texte: "Configuration enregistrée avec succès." });
      if (onEnregistre) onEnregistre(majoree);
    } catch (err) {
      setMessage({ type: "erreur", texte: err.message || "Erreur lors de l'enregistrement de la configuration." });
    }
    setEnregistrementEnCours(false);
  };

  return (
    <>
      <div className="mag-page-title-ligne">
        <div className="mag-page-title">
          <h1>Paramètres de l'établissement</h1>
        </div>
      </div>

      {statut === "chargement" ? <Spinner texte="Chargement de la configuration..." /> : null}
      {statut === "refuse" ? <Alerte type="erreur">Impossible de charger la configuration.</Alerte> : null}

      {statut === "ok" && donnees ? (
        <form onSubmit={soumettre} style={{ outline: "none" }}>
          {message ? (
            <div style={{ marginBottom: "1.25rem" }}>
              <Alerte type={message.type}>{message.texte}</Alerte>
            </div>
          ) : null}

          {/* GRILLE ÉQUILIBRÉE EN 2 COLONNES (50% / 50%) */}
          <div className="mag-grid-2col-equal react-fade-in" style={{ outline: "none" }}>
            {/* COLONNE DE GAUCHE (50%) : CARTE IDENTITÉ & COORDONNÉES */}
            <div
              className="mag-panneau-form"
              style={{
                background: "#FFFFFF",
                border: "1px solid #E2E8F0",
                borderRadius: "8px",
                padding: "1.25rem",
                boxShadow: "0 1px 3px rgba(0,0,0,0.03)",
                outline: "none",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
              }}
            >
              <div>
                <div
                  style={{
                    fontSize: "0.95rem",
                    fontWeight: 700,
                    color: "#0F172A",
                    marginBottom: "1.2rem",
                    display: "flex",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                >
                  <Building2 size={18} color="#1E3A8A" />
                  <span>Identité & Coordonnées</span>
                </div>

                <div className="mag-field" style={{ marginBottom: "1rem" }}>
                  <label
                    htmlFor="param-nom-ecole"
                    style={{
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      color: "#475569",
                      marginBottom: "0.35rem",
                      display: "block",
                    }}
                  >
                    Nom de l'école
                  </label>
                  <input
                    id="param-nom-ecole"
                    type="text"
                    value={donnees.nom_ecole || ""}
                    onChange={function (e) {
                      modifierChamp("nom_ecole", e.target.value);
                    }}
                    required
                    style={{
                      width: "100%",
                      padding: "0.55rem 0.75rem",
                      border: "1px solid #CBD5E1",
                      borderRadius: "6px",
                      fontSize: "0.85rem",
                      backgroundColor: "#FFFFFF",
                    }}
                  />
                </div>

                <div className="mag-field" style={{ marginBottom: "1rem" }}>
                  <label
                    htmlFor="param-adresse"
                    style={{
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      color: "#475569",
                      marginBottom: "0.35rem",
                      display: "block",
                    }}
                  >
                    Adresse
                  </label>
                  <input
                    id="param-adresse"
                    type="text"
                    value={donnees.adresse || ""}
                    onChange={function (e) {
                      modifierChamp("adresse", e.target.value);
                    }}
                    style={{
                      width: "100%",
                      padding: "0.55rem 0.75rem",
                      border: "1px solid #CBD5E1",
                      borderRadius: "6px",
                      fontSize: "0.85rem",
                      backgroundColor: "#FFFFFF",
                    }}
                  />
                </div>

                <div className="mag-field" style={{ marginBottom: "1rem" }}>
                  <label
                    htmlFor="param-telephone"
                    style={{
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      color: "#475569",
                      marginBottom: "0.35rem",
                      display: "block",
                    }}
                  >
                    Téléphone
                  </label>
                  <input
                    id="param-telephone"
                    type="text"
                    value={donnees.telephone || ""}
                    onChange={function (e) {
                      modifierChamp("telephone", e.target.value);
                    }}
                    style={{
                      width: "100%",
                      padding: "0.55rem 0.75rem",
                      border: "1px solid #CBD5E1",
                      borderRadius: "6px",
                      fontSize: "0.85rem",
                      backgroundColor: "#FFFFFF",
                    }}
                  />
                </div>

                <div className="mag-field" style={{ marginBottom: "1.2rem" }}>
                  <label
                    htmlFor="param-email"
                    style={{
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      color: "#475569",
                      marginBottom: "0.35rem",
                      display: "block",
                    }}
                  >
                    Email
                  </label>
                  <input
                    id="param-email"
                    type="email"
                    value={donnees.email || ""}
                    onChange={function (e) {
                      modifierChamp("email", e.target.value);
                    }}
                    style={{
                      width: "100%",
                      padding: "0.55rem 0.75rem",
                      border: "1px solid #CBD5E1",
                      borderRadius: "6px",
                      fontSize: "0.85rem",
                      backgroundColor: "#FFFFFF",
                    }}
                  />
                </div>
              </div>

              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  gap: "1rem",
                  padding: "0.8rem",
                  background: "#F8FAFC",
                  borderRadius: "6px",
                  border: "1px solid #E2E8F0",
                }}
              >
                <div style={{ width: 52, height: 52, borderRadius: "50%", overflow: "hidden", background: "#FFFFFF", border: "1px solid #E2E8F0", flexShrink: 0 }}>
                  <LogoEcole url={donnees.logo} nom={donnees.nom_ecole} />
                </div>
                <div className="mag-field" style={{ margin: 0, flex: 1, minWidth: 0 }}>
                  <label htmlFor="param-logo">Logo de l'école (PNG ou JPG)</label>
                  <input
                    id="param-logo"
                    key={donnees.logo || "aucun"}
                    type="file"
                    accept="image/png,image/jpeg"
                    onChange={function (e) { setNouveauLogo(e.target.files[0] || null); }}
                  />
                </div>
              </div>
            </div>

            {/* COLONNE DE DROITE (50%) : CARTE CONFIGURATION ACADÉMIQUE */}
            <div
              className="mag-panneau-form"
              style={{
                background: "#FFFFFF",
                border: "1px solid #E2E8F0",
                borderRadius: "8px",
                padding: "1.25rem",
                boxShadow: "0 1px 3px rgba(0,0,0,0.03)",
                outline: "none",
                display: "flex",
                flexDirection: "column",
                justifyContent: "space-between",
              }}
            >
              <div>
                <div
                  style={{
                    fontSize: "0.95rem",
                    fontWeight: 700,
                    color: "#0F172A",
                    marginBottom: "1.2rem",
                    display: "flex",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                >
                  <GraduationCap size={18} color="#1E3A8A" />
                  <span>Configuration académique</span>
                </div>

                <div className="mag-field" style={{ marginBottom: "1rem" }}>
                  <label
                    htmlFor="param-annee"
                    style={{
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      color: "#475569",
                      marginBottom: "0.35rem",
                      display: "block",
                    }}
                  >
                    Année scolaire active
                  </label>
                  <input
                    id="param-annee"
                    type="text"
                    value={donnees.annee_scolaire_active || ""}
                    onChange={function (e) {
                      modifierChamp("annee_scolaire_active", e.target.value);
                    }}
                    placeholder="Ex: 2026-2027"
                    style={{
                      width: "100%",
                      padding: "0.55rem 0.75rem",
                      border: "1px solid #CBD5E1",
                      borderRadius: "6px",
                      fontSize: "0.85rem",
                      backgroundColor: "#FFFFFF",
                    }}
                  />
                </div>

                <div className="mag-field" style={{ marginBottom: "1.25rem" }}>
                  <label
                    htmlFor="param-systeme"
                    style={{
                      fontSize: "0.82rem",
                      fontWeight: 600,
                      color: "#475569",
                      marginBottom: "0.35rem",
                      display: "block",
                    }}
                  >
                    Système de périodes
                  </label>
                  <select
                    id="param-systeme"
                    value={donnees.systeme_periodes || "trimestre"}
                    onChange={function (e) {
                      modifierChamp("systeme_periodes", e.target.value);
                    }}
                    style={{
                      width: "100%",
                      padding: "0.55rem 0.75rem",
                      border: "1px solid #CBD5E1",
                      borderRadius: "6px",
                      fontSize: "0.85rem",
                      backgroundColor: "#FFFFFF",
                    }}
                  >
                    <option value="trimestre">Trimestres (3 périodes)</option>
                    <option value="semestre">Semestres (2 périodes)</option>
                  </select>
                </div>

                {/* TRIMESTRE OUVERT : seul celui-ci est proposé aux enseignants */}
                <div style={{ marginBottom: "1.5rem" }}>
                  <label
                    htmlFor="param-trimestre-ouvert"
                    style={{ fontSize: "0.82rem", fontWeight: 600, color: "#475569", marginBottom: "0.35rem", display: "block" }}
                  >
                    Trimestre ouvert
                  </label>
                  <select
                    id="param-trimestre-ouvert"
                    value={ouverts.length > 1 ? "plusieurs" : ouverts.length === 1 ? ouverts[0].valeur : "aucun"}
                    onChange={function (e) { ouvrirTrimestre(e.target.value); }}
                    style={{
                      width: "100%",
                      padding: "0.55rem 0.75rem",
                      border: "1px solid #CBD5E1",
                      borderRadius: "6px",
                      fontSize: "0.85rem",
                      backgroundColor: "#FFFFFF",
                    }}
                  >
                    {ouverts.length > 1 ? (
                      <option value="plusieurs" disabled>
                        {"Plusieurs ouverts : " + ouverts.map(function (t) { return t.label; }).join(", ")}
                      </option>
                    ) : null}
                    {TRIMESTRES.map(function (t) { return <option key={t.valeur} value={t.valeur}>{t.label}</option>; })}
                    <option value="aucun">Aucun (saisie des notes fermée)</option>
                  </select>
                  <p style={{ fontSize: "0.8rem", color: "#64748B", margin: "0.4rem 0 0", lineHeight: 1.45 }}>
                    Les enseignants saisissent leurs notes uniquement pour ce trimestre. Les trimestres suivants restent cachés.
                  </p>
                </div>
              </div>

              {/* BOUTON D'ENREGISTREMENT BLEU MARINE (#1E3A8A) */}
              <div style={{ marginTop: "1rem" }}>
                <button
                  type="submit"
                  style={{
                    width: "auto",
                    padding: "0.65rem 1.8rem",
                    backgroundColor: "#1E3A8A",
                    color: "#FFFFFF",
                    border: "none",
                    borderRadius: "6px",
                    fontWeight: 600,
                    fontSize: "0.875rem",
                    cursor: "pointer",
                    display: "inline-flex",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                  disabled={enregistrementEnCours}
                >
                  {enregistrementEnCours ? (
                    <span className="react-spinner"></span>
                  ) : (
                    "Enregistrer les paramètres"
                  )}
                </button>
              </div>
            </div>
          </div>

          <div className="mag-grid-2col-equal react-fade-in" style={{ marginTop: "1.25rem" }}>
            <div className="mag-card" style={{ padding: "1.25rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 700, marginBottom: "1rem" }}>
                <span>Sauvegarde des données</span>
              </div>
              <p style={{ fontSize: "0.88rem", color: "var(--ink-600)", marginTop: 0 }}>
                Téléchargez chaque semaine une copie complète : élèves, notes, paiements, comptes et photos.
              </p>
              <p style={{ fontSize: "0.88rem", color: "var(--ink-600)" }}>
                Ce fichier est confidentiel. Gardez-le sur une clé USB ou un disque de la direction, jamais dans une messagerie.
              </p>
              <button type="button" className="mag-btn-primary" onClick={sauvegarder} disabled={sauvegardeEnCours}>
                {sauvegardeEnCours ? <span className="react-spinner"></span> : "Télécharger une sauvegarde"}
              </button>
            </div>

            <div className="mag-card" style={{ padding: "1.25rem" }}>
              <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 700, marginBottom: "1rem" }}>
                <span>Cachet et signature</span>
              </div>
              <p style={{ fontSize: "0.88rem", color: "var(--ink-600)", marginTop: 0 }}>
                Le cachet, la signature et le nom du signataire imprimés sur les bulletins et les reçus se règlent dans
                la page Bulletins, onglet « Configuration du visuel ».
              </p>
              <a className="mag-btn-lien" href="#/bulletins">Ouvrir la page Bulletins</a>
            </div>
          </div>
        </form>
      ) : null}
    </>
  );
}
