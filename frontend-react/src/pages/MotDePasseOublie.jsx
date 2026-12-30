// src/pages/MotDePasseOublie.jsx
// Pages publiques : demander un lien par e-mail, puis choisir un nouveau
// mot de passe avec ce lien (#/nouveau-mot-de-passe/<compte>/<jeton>).
import { useEffect, useState } from "react";
import LogoEcole from "../components/LogoEcole.jsx";
import { Alerte } from "../components/Widgets.jsx";
import { demanderNouveauMotDePasse, choisirNouveauMotDePasse, obtenirIdentitePublique } from "../api.js";

function Champ({ id, label, type, auto, valeur, onChange }) {
  return (
    <div className="mag-field" style={{ marginBottom: "0.9rem" }}>
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        type={type}
        autoComplete={auto}
        required
        minLength={type === "password" ? 8 : undefined}
        value={valeur}
        onChange={function (e) { onChange(e.target.value); }}
        style={{ width: "100%" }}
      />
    </div>
  );
}

export default function MotDePasseOublie({ page, onTermine }) {
  const parties = page.split("/");
  const avecLien = parties[0] === "nouveau-mot-de-passe";
  const [identite, setIdentite] = useState({ nom_ecole: null, logo: null });
  const [identifiant, setIdentifiant] = useState("");
  const [nouveau, setNouveau] = useState("");
  const [confirmation, setConfirmation] = useState("");
  const [message, setMessage] = useState(null);
  const [termine, setTermine] = useState(false);
  const [enCours, setEnCours] = useState(false);

  useEffect(function () {
    obtenirIdentitePublique().then(setIdentite).catch(function () {});
  }, []);

  // Le meme composant sert aux deux etapes : on repart de zero en changeant de page.
  useEffect(function () {
    setMessage(null);
    setTermine(false);
  }, [page]);

  const soumettre = async function (evt) {
    evt.preventDefault();
    setMessage(null);
    if (avecLien && nouveau !== confirmation) {
      setMessage({ type: "erreur", texte: "Les deux mots de passe sont différents." });
      return;
    }
    setEnCours(true);
    try {
      const reponse = avecLien
        ? await choisirNouveauMotDePasse(parties[1], parties[2], nouveau)
        : await demanderNouveauMotDePasse(identifiant);
      setMessage({
        type: "succes",
        texte: reponse.detail + (reponse.username ? " Votre nom d'utilisateur : " + reponse.username + "." : ""),
      });
      setTermine(true);
      if (avecLien) onTermine();
    } catch (err) {
      setMessage({ type: "erreur", texte: err.message });
    }
    setEnCours(false);
  };

  return (
    <div className="react-login-formulaire-zone" style={{ minHeight: "100vh" }}>
      <div className="react-login-formulaire-carte">
        <div style={{ width: "64px", height: "64px", margin: "0 auto 1.1rem" }}>
          <LogoEcole url={identite.logo} nom={identite.nom_ecole} />
        </div>
        <h2>{avecLien ? "Nouveau mot de passe" : "Mot de passe oublié"}</h2>
        <p className="react-login-sous-titre" style={{ marginBottom: "1.3rem" }}>
          {avecLien
            ? "Choisissez au moins 8 caractères, avec des lettres et des chiffres."
            : "Indiquez votre nom d'utilisateur ou votre adresse e-mail. Vous recevrez un lien pour choisir un nouveau mot de passe."}
        </p>
        {message ? <div style={{ marginBottom: "1rem" }}><Alerte type={message.type}>{message.texte}</Alerte></div> : null}
        {termine ? null : (
          <form onSubmit={soumettre}>
            {avecLien ? (
              <>
                <Champ id="oubli-nouveau" label="Nouveau mot de passe" type="password" auto="new-password" valeur={nouveau} onChange={setNouveau} />
                <Champ id="oubli-confirmation" label="Confirmer le mot de passe" type="password" auto="new-password" valeur={confirmation} onChange={setConfirmation} />
              </>
            ) : (
              <Champ id="oubli-identifiant" label="Nom d'utilisateur ou adresse e-mail" type="text" auto="username" valeur={identifiant} onChange={setIdentifiant} />
            )}
            <button type="submit" className="mag-btn-primary react-btn-connexion" disabled={enCours}>
              {enCours ? <span className="react-spinner"></span> : avecLien ? "Enregistrer" : "Recevoir le lien"}
            </button>
          </form>
        )}
        {avecLien ? null : (
          <p style={{ fontSize: "0.82rem", color: "var(--ink-600)", margin: "1rem 0 0", lineHeight: 1.5 }}>
            Aucune adresse e-mail sur votre compte ? Adressez-vous au secrétariat de l'école.
          </p>
        )}
        <p style={{ textAlign: "center", fontSize: "0.85rem", margin: "1.1rem 0 0" }}>
          {avecLien && !termine ? <><a href="#/mot-de-passe-oublie">Demander un nouveau lien</a>{" · "}</> : null}
          <a href="#/connexion">Retour à la connexion</a>
        </p>
      </div>
    </div>
  );
}
