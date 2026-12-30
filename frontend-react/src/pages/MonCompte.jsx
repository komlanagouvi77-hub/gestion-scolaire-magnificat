// src/pages/MonCompte.jsx
import { useEffect, useState } from "react";
import { changerMotDePasse, modifierMonEmail, recupererProfil } from "../api.js";
import { Alerte } from "../components/Widgets.jsx";

const CHAMPS = [
  { cle: "ancien", label: "Mot de passe actuel", auto: "current-password" },
  { cle: "nouveau", label: "Nouveau mot de passe", auto: "new-password" },
  { cle: "confirmation", label: "Confirmer le nouveau mot de passe", auto: "new-password" },
];
const VIDE = { ancien: "", nouveau: "", confirmation: "" };

function CarteEmail({ token }) {
  const [actuel, setActuel] = useState(null);
  const [email, setEmail] = useState("");
  const [motDePasse, setMotDePasse] = useState("");
  const [message, setMessage] = useState(null);
  const [enCours, setEnCours] = useState(false);

  useEffect(function () {
    recupererProfil(token).then(function (p) {
      setActuel(p.email || "");
      setEmail(p.email || "");
    }).catch(function () {});
  }, [token]);

  const soumettre = async function (evt) {
    evt.preventDefault();
    setMessage(null);
    setEnCours(true);
    try {
      const reponse = await modifierMonEmail(token, email, motDePasse);
      setActuel(reponse.email);
      setMotDePasse("");
      setMessage({ type: "succes", texte: "Adresse e-mail enregistrée." });
    } catch (err) {
      setMessage({ type: "erreur", texte: err.message });
    }
    setEnCours(false);
  };

  return (
    <div className="mag-card react-fade-in" style={{ maxWidth: "480px", padding: "1.25rem", marginTop: "1.2rem" }}>
      <div style={{ fontWeight: 700, marginBottom: "0.35rem" }}>Mon adresse e-mail</div>
      <p style={{ color: "var(--ink-600)", fontSize: "0.85rem", margin: "0 0 1rem" }}>
        Elle reçoit le lien si vous oubliez votre mot de passe.
      </p>
      {actuel === "" && !message ? (
        <div style={{ marginBottom: "1rem" }}>
          <Alerte type="erreur">Aucune adresse enregistrée : vous ne pourriez pas récupérer votre compte seul.</Alerte>
        </div>
      ) : null}
      {message ? <div style={{ marginBottom: "1rem" }}><Alerte type={message.type}>{message.texte}</Alerte></div> : null}
      <form onSubmit={soumettre}>
        <div className="mag-field" style={{ marginBottom: "0.9rem" }}>
          <label htmlFor="compte-email">Adresse e-mail</label>
          <input id="compte-email" type="email" autoComplete="email" required value={email}
            onChange={function (e) { setEmail(e.target.value); }} style={{ width: "100%" }} />
        </div>
        <div className="mag-field" style={{ marginBottom: "0.9rem" }}>
          <label htmlFor="compte-email-mdp">Mot de passe actuel</label>
          <input id="compte-email-mdp" type="password" autoComplete="current-password" required value={motDePasse}
            onChange={function (e) { setMotDePasse(e.target.value); }} style={{ width: "100%" }} />
        </div>
        <button type="submit" className="mag-btn-primary" disabled={enCours}>
          {enCours ? <span className="react-spinner"></span> : "Enregistrer l'adresse"}
        </button>
      </form>
    </div>
  );
}

export default function MonCompte({ token, utilisateur, onNouveauToken }) {
  const [valeurs, setValeurs] = useState(VIDE);
  const [message, setMessage] = useState(null);
  const [enCours, setEnCours] = useState(false);

  const soumettre = async function (evt) {
    evt.preventDefault();
    setMessage(null);
    if (valeurs.nouveau !== valeurs.confirmation) {
      setMessage({ type: "erreur", texte: "Les deux nouveaux mots de passe sont différents." });
      return;
    }
    setEnCours(true);
    try {
      const reponse = await changerMotDePasse(token, valeurs.ancien, valeurs.nouveau);
      onNouveauToken(reponse.token);
      setValeurs(VIDE);
      setMessage({ type: "succes", texte: "Mot de passe modifié. Vos autres appareils ont été déconnectés." });
    } catch (err) {
      setMessage({ type: "erreur", texte: err.message });
    }
    setEnCours(false);
  };

  return (
    <>
      <div className="mag-page-title-ligne" style={{ marginBottom: "1.2rem" }}>
        <h1 className="mag-page-title">Mon compte</h1>
      </div>
      <div className="mag-card react-fade-in" style={{ maxWidth: "480px", padding: "1.25rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 700, marginBottom: "0.35rem" }}>
          <span>Changer mon mot de passe</span>
        </div>
        <p style={{ color: "var(--ink-600)", fontSize: "0.85rem", margin: "0 0 1rem" }}>
          Compte : {utilisateur}. Utilisez au moins 8 caractères, avec des lettres et des chiffres.
        </p>
        {message ? <div style={{ marginBottom: "1rem" }}><Alerte type={message.type}>{message.texte}</Alerte></div> : null}
        <form onSubmit={soumettre}>
          {CHAMPS.map(function (champ) {
            return (
              <div className="mag-field" key={champ.cle} style={{ marginBottom: "0.9rem" }}>
                <label htmlFor={"compte-" + champ.cle}>{champ.label}</label>
                <input
                  id={"compte-" + champ.cle}
                  type="password"
                  autoComplete={champ.auto}
                  required
                  minLength={champ.cle === "ancien" ? undefined : 8}
                  value={valeurs[champ.cle]}
                  onChange={function (e) { setValeurs(Object.assign({}, valeurs, { [champ.cle]: e.target.value })); }}
                  style={{ width: "100%" }}
                />
              </div>
            );
          })}
          <button type="submit" className="mag-btn-primary" disabled={enCours}>
            {enCours ? <span className="react-spinner"></span> : "Changer le mot de passe"}
          </button>
        </form>
      </div>
      <CarteEmail token={token} />
    </>
  );
}
