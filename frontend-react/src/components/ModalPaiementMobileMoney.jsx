// src/components/ModalPaiementMobileMoney.jsx
// Modal interactif de paiement Mobile Money pour le Togo :
// - Togocom T-Money (*145#)
// - Moov Africa Flooz (*155#)
// Le code secret Mobile Money n'est JAMAIS demande ici : le parent le saisit
// uniquement sur son telephone. Le serveur verifie ensuite le paiement aupres
// de l'operateur avant d'emettre un recu.
import { useState, useEffect } from "react";
import { initierMobileMoney, validerMobileMoney, telechargerRecuPaiementPdf } from "../api.js";
import { traduireTexte, localeActive } from "../localisation.js";
import { Alerte } from "./Widgets.jsx";
import { LogoTMoney, LogoFlooz } from "./LogosOperateurs.jsx";
import { Smartphone, Bell, FileText, Share2, Check } from "lucide-react";

const OPERATEURS = [
  {
    id: "tmoney",
    nom: "T-Money",
    reseau: "Togocom (*145#)",
    couleur: "#E65100",
    bg: "#FFF3E0",
    bordure: "#FFB74D",
    prefixe: "90, 91, 92, 93, 70",
  },
  {
    id: "flooz",
    nom: "Flooz",
    reseau: "Moov Africa (*155#)",
    couleur: "#0D47A1",
    bg: "#E3F2FD",
    bordure: "#64B5F6",
    prefixe: "96, 97, 98, 99",
  },
];

export default function ModalPaiementMobileMoney({
  token,
  eleves = [],
  eleveInitialId = "",
  onFermer,
  onSucces,
}) {
  const [eleveId, setEleveId] = useState(eleveInitialId || (eleves[0] ? String(eleves[0].id) : ""));
  const [tranche, setTranche] = useState("1");
  const [montant, setMontant] = useState("25000");
  const [operateur, setOperateur] = useState("tmoney");
  const [telephone, setTelephone] = useState("");

  // etapes : "formulaire", "attente_ussd", "traitement", "succes"
  const [etape, setEtape] = useState("formulaire");
  const [chargement, setChargement] = useState(false);
  const [messageAttente, setMessageAttente] = useState("");
  const [erreur, setErreur] = useState(null);
  const [infoTransaction, setInfoTransaction] = useState(null);
  const [paiementValide, setPaiementValide] = useState(null);
  const [enCoursPdf, setEnCoursPdf] = useState(false);

  const changerOperateur = function (opId) {
    setOperateur(opId);
  };

  useEffect(function () {
    const gererEchap = function (e) {
      if (e.key === "Escape" && etape !== "traitement") onFermer();
    };
    document.addEventListener("keydown", gererEchap);
    document.body.style.overflow = "hidden";
    return function () {
      document.removeEventListener("keydown", gererEchap);
      document.body.style.overflow = "";
    };
  }, [onFermer, etape]);

  const soumettreInitiation = async function (e) {
    e.preventDefault();
    setErreur(null);
    if (!eleveId) {
      setErreur("Veuillez sélectionner un élève.");
      return;
    }
    const cleanTel = telephone.replace(/\D/g, "");
    if (cleanTel.length < 8) {
      setErreur("Veuillez renseigner un numéro togolais valide (8 chiffres).");
      return;
    }

    setChargement(true);
    try {
      const res = await initierMobileMoney(token, {
        eleve_id: Number(eleveId),
        tranche: Number(tranche),
        montant: montant,
        operateur: operateur,
        telephone: cleanTel,
      });
      setInfoTransaction(res);
      setMessageAttente("");
      setEtape("attente_ussd");
    } catch (err) {
      setErreur(err.message || "Erreur lors de l'initiation du paiement.");
    } finally {
      setChargement(false);
    }
  };

  const confirmerValidationUSSD = async function () {
    if (!infoTransaction) return;
    setEtape("traitement");
    setErreur(null);

    setMessageAttente("");

    try {
      const res = await validerMobileMoney(token, {
        reference: infoTransaction.reference,
      });
      if (!res.succes) {
        setMessageAttente(res.message);
        setEtape("attente_ussd");
        return;
      }
      setPaiementValide(res);
      setEtape("succes");
      if (onSucces) onSucces(res);
    } catch (err) {
      setErreur(err.message || "Échec de la validation de la transaction.");
      setEtape("attente_ussd");
    }
  };

  const telechargerRecu = async function () {
    if (!paiementValide || !paiementValide.paiement_id) return;
    setEnCoursPdf(true);
    try {
      const nomFichier = "recu_officiel_" + (paiementValide.eleve_nom || "eleve").replace(/\s+/g, "_") + ".pdf";
      await telechargerRecuPaiementPdf(paiementValide.paiement_id, token, nomFichier);
    } catch (err) {
      setErreur("Impossible de télécharger le reçu : " + (err.message || "réessayez plus tard."));
    } finally {
      setEnCoursPdf(false);
    }
  };

  const eleveSelectionne = eleves.find(function (el) { return String(el.id) === String(eleveId); });
  const nomEleve = eleveSelectionne ? (eleveSelectionne.prenom + " " + eleveSelectionne.nom) : "Élève";

  return (
    <div className="react-modal-overlay" onClick={etape === "traitement" ? undefined : onFermer} role="dialog" aria-modal="true">
      <div
        className="react-modal-carte"
        style={{ maxWidth: "580px", width: "95%", borderRadius: "14px", boxShadow: "0 20px 40px rgba(0,0,0,0.25)" }}
        onClick={function (e) { e.stopPropagation(); }}
      >
        {/* Bandeau d'en-tete */}
        <div style={{ background: "#0F172A", padding: "1.2rem 1.6rem", color: "#fff" }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div style={{ display: "flex", alignItems: "center", gap: "0.8rem" }}>
              <div style={{ width: 44, height: 44, borderRadius: "10px", background: "rgba(255,255,255,0.15)", display: "flex", alignItems: "center", justifyContent: "center" }}>
                <Smartphone size={24} color="#ffffff" />
              </div>
              <div>
                <h3 style={{ margin: 0, fontSize: "1.25rem", fontWeight: "700" }}>Paiement Mobile Money</h3>
                <p style={{ margin: 0, fontSize: "0.82rem", opacity: 0.9 }}>Complexe Scolaire Magnificat</p>
              </div>
            </div>
            {etape !== "traitement" ? (
              <button
                type="button"
                onClick={onFermer}
                style={{ background: "transparent", border: "none", color: "#fff", fontSize: "1.6rem", cursor: "pointer", opacity: 0.8 }}
                aria-label="Fermer"
              >
                &times;
              </button>
            ) : null}
          </div>
        </div>

        <div style={{ padding: "1.5rem" }}>
          {erreur ? <Alerte type="erreur">{erreur}</Alerte> : null}
          {infoTransaction && infoTransaction.mode_demo && etape !== "formulaire" ? (
            <div role="status" style={{ background: "#FEF3C7", color: "#92400E", border: "1px solid #FCD34D", borderRadius: "8px", padding: "0.7rem 0.9rem", marginBottom: "1rem", fontSize: "0.85rem", fontWeight: 600 }}>
              Mode démonstration : ce paiement est simulé, aucun argent n'est débité.
            </div>
          ) : null}

          {/* ETAPE 1 : FORMULAIRE DE SAISIE */}
          {etape === "formulaire" ? (
            <form onSubmit={soumettreInitiation}>
              <div style={{ marginBottom: "1.2rem" }}>
                <label style={{ display: "block", fontSize: "0.85rem", fontWeight: 700, marginBottom: "0.5rem" }}>
                  1. Choisissez l'opérateur de paiement
                </label>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 170px), 1fr))", gap: "0.8rem" }}>
                  {OPERATEURS.map(function (op) {
                    const estActif = operateur === op.id;
                    return (
                      <div
                        key={op.id}
                        role="radio"
                        aria-checked={estActif}
                        tabIndex={0}
                        onClick={function () { changerOperateur(op.id); }}
                        onKeyDown={function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); changerOperateur(op.id); } }}
                        style={{
                          border: "2px solid " + (estActif ? op.couleur : "var(--line, #e2e8f0)"),
                          background: estActif ? op.bg : "var(--bg-card, #fff)",
                          borderRadius: "12px",
                          padding: "1rem 0.8rem",
                          cursor: "pointer",
                          transition: "all 0.2s ease",
                          display: "flex",
                          flexDirection: "column",
                          alignItems: "center",
                          justifyContent: "center",
                          position: "relative",
                          boxShadow: estActif ? "0 4px 14px " + op.bg : "none",
                        }}
                      >
                        {estActif ? (
                          <span
                            style={{
                              position: "absolute",
                              top: "8px",
                              right: "8px",
                              width: "22px",
                              height: "22px",
                              borderRadius: "50%",
                              background: op.couleur,
                              color: "#fff",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              fontSize: "0.75rem",
                              fontWeight: 800,
                              boxShadow: "0 2px 4px rgba(0,0,0,0.2)",
                            }}
                          >
                            <Check size={12} strokeWidth={3} />
                          </span>
                        ) : null}

                        {/* VRAI LOGO OFFICIEL DE L'OPERATEUR */}
                        <div style={{ marginBottom: "0.6rem" }}>
                          {op.id === "tmoney" ? (
                            <LogoTMoney taille={46} />
                          ) : (
                            <LogoFlooz taille={46} />
                          )}
                        </div>

                        <div style={{ fontSize: "0.78rem", color: "var(--ink-700, #334155)", fontWeight: 700 }}>{op.reseau}</div>
                        <div style={{ fontSize: "0.7rem", color: "var(--ink-500, #94a3b8)", marginTop: "0.2rem" }}>Préfixes : {op.prefixe}</div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* Choix Eleve */}
              {eleves.length > 1 ? (
                <div className="mag-field" style={{ marginBottom: "1rem" }}>
                  <label htmlFor="mm-eleve">2. Élève concerné</label>
                  <select
                    id="mm-eleve"
                    value={eleveId}
                    onChange={function (e) { setEleveId(e.target.value); }}
                    style={{ width: "100%", padding: "0.6rem", border: "1px solid var(--line)", borderRadius: "6px" }}
                    required
                  >
                    {eleves.map(function (el) {
                      return <option key={el.id} value={el.id}>{el.nom} {el.prenom} ({el.matricule}) - {el.classe_nom || "Classe"}</option>;
                    })}
                  </select>
                </div>
              ) : null}

              {/* Tranche & Montant */}
              <div className="mag-grid-2" style={{ marginBottom: "1rem" }}>
                <div className="mag-field">
                  <label htmlFor="mm-tranche">Tranche de scolarité</label>
                  <select
                    id="mm-tranche"
                    value={tranche}
                    onChange={function (e) { setTranche(e.target.value); }}
                    style={{ width: "100%", padding: "0.6rem", border: "1px solid var(--line)", borderRadius: "6px" }}
                  >
                    <option value="1">1re tranche</option>
                    <option value="2">2e tranche</option>
                    <option value="3">3e tranche</option>
                  </select>
                </div>
                <div className="mag-field">
                  <label htmlFor="mm-montant">Montant à verser (FCFA)</label>
                  <input
                    id="mm-montant"
                    type="number"
                    min="100"
                    step="1"
                    value={montant}
                    onChange={function (e) { setMontant(e.target.value); }}
                    style={{ width: "100%", padding: "0.6rem", border: "1px solid var(--line)", borderRadius: "6px", fontWeight: 700, fontSize: "1rem" }}
                    required
                  />
                </div>
              </div>

              {/* Numero de telephone */}
              <div className="mag-field" style={{ marginBottom: "1.4rem" }}>
                <label htmlFor="mm-tel">Numéro à débiter {operateur === "tmoney" ? "T-Money (Togocom)" : "Flooz (Moov Africa)"}</label>
                <div style={{ display: "flex", alignItems: "center" }}>
                  <span style={{ padding: "0.6rem 0.8rem", background: "#f1f5f9", border: "1px solid var(--line)", borderRight: "none", borderRadius: "6px 0 0 6px", fontWeight: 700, fontSize: "0.9rem", color: "#334155" }}>
                    +228
                  </span>
                  <input
                    id="mm-tel"
                    type="tel"
                    placeholder={operateur === "tmoney" ? "Ex : 90 12 34 56" : "Ex : 96 98 76 54"}
                    value={telephone}
                    onChange={function (e) { setTelephone(e.target.value); }}
                    style={{ width: "100%", padding: "0.6rem", border: "1px solid var(--line)", borderRadius: "0 6px 6px 0", fontWeight: 600 }}
                    required
                  />
                </div>
                <small style={{ color: "var(--ink-500)", fontSize: "0.75rem", display: "block", marginTop: "0.3rem" }}>
                  Vous confirmerez le paiement sur votre téléphone. Ne communiquez jamais votre code secret.
                </small>
              </div>

              <div style={{ display: "flex", justifyContent: "flex-end", gap: "0.8rem", marginTop: "1rem" }}>
                <button type="button" onClick={onFermer} className="mag-btn-secondary" disabled={chargement}>
                  Annuler
                </button>
                <button
                  type="submit"
                  className="mag-btn-primary"
                  style={{
                    background: operateur === "tmoney" ? "#E65100" : "#0D47A1",
                    borderColor: operateur === "tmoney" ? "#E65100" : "#0D47A1",
                    padding: "0.65rem 1.8rem",
                    fontSize: "0.95rem",
                  }}
                  disabled={chargement}
                >
                  {chargement ? <span className="react-spinner"></span> : "Lancer le paiement (" + Number(montant).toLocaleString(localeActive()) + " FCFA)"}
                </button>
              </div>
            </form>
          ) : null}

          {/* ETAPE 2 : ATTENTE DE LA CONFIRMATION SUR LE TELEPHONE */}
          {etape === "attente_ussd" && infoTransaction ? (
            <div>
              <div style={{ textAlign: "center", marginBottom: "1rem" }}>
                <span className="mag-badge" style={{ background: "#FEF3C7", color: "#92400E", fontWeight: 700, padding: "0.3rem 0.8rem", fontSize: "0.82rem" }}>
                  Demande de paiement envoyée
                </span>
              </div>

              {/* Phone Mockup Screen */}
              <div
                style={{
                  background: "#0F172A",
                  borderRadius: "14px",
                  padding: "1.4rem",
                  color: "#fff",
                  boxShadow: "0 10px 25px rgba(0,0,0,0.3)",
                  maxWidth: "420px",
                  margin: "0 auto 1.2rem auto",
                  border: "2px solid #334155",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid #1E293B", paddingBottom: "0.6rem", marginBottom: "0.9rem" }}>
                  <div style={{ background: "rgba(255,255,255,0.08)", padding: "4px 8px", borderRadius: "6px" }}>
                    {operateur === "tmoney" ? <LogoTMoney taille={26} /> : <LogoFlooz taille={26} />}
                  </div>
                  <span style={{ fontSize: "0.82rem", color: "#94A3B8", fontWeight: 600 }}>+228 {telephone}</span>
                </div>

                <div style={{ fontSize: "0.88rem", lineHeight: "1.45", color: "#E2E8F0", marginBottom: "1rem" }}>
                  <div style={{ fontWeight: 700, color: operateur === "tmoney" ? "#FDBA74" : "#93C5FD", marginBottom: "0.3rem", display: "inline-flex", alignItems: "center", gap: "0.35rem" }}>
                    <Bell size={14} /> Demande de paiement
                  </div>
                  <div>Marchand : <strong>Complexe Scolaire Magnificat</strong></div>
                  <div>Élève : {nomEleve} (Tranche {tranche})</div>
                  <div>Montant : <strong style={{ fontSize: "1.1rem", color: "#4ADE80" }}>{Number(montant).toLocaleString(localeActive())} FCFA</strong></div>
                  <div>Ref : <code style={{ color: "#CBD5E1" }}>{infoTransaction.reference}</code></div>
                </div>

                <div style={{ background: "#1E293B", borderRadius: "8px", padding: "0.8rem", marginBottom: "1rem", fontSize: "0.85rem", color: "#CBD5E1" }}>
                  {infoTransaction.mode_demo ? (
                    <span>En situation réelle, le parent saisit ici son code secret sur son propre téléphone.</span>
                  ) : infoTransaction.fedapay_url ? (
                    <a href={infoTransaction.fedapay_url} target="_blank" rel="noopener noreferrer" style={{ color: "#93C5FD", fontWeight: 700 }}>
                      Ouvrir la page de paiement sécurisée
                    </a>
                  ) : (
                    <span>Saisissez votre code secret sur votre téléphone uniquement, puis revenez ici.</span>
                  )}
                </div>

                <div style={{ display: "grid", gridTemplateColumns: "1fr 2fr", gap: "0.6rem" }}>
                  <button
                    type="button"
                    onClick={function () { setEtape("formulaire"); }}
                    style={{ background: "#334155", border: "none", color: "#fff", padding: "0.6rem", borderRadius: "6px", fontSize: "0.85rem", cursor: "pointer" }}
                  >
                    Annuler
                  </button>
                  <button
                    type="button"
                    onClick={confirmerValidationUSSD}
                    style={{
                      background: operateur === "tmoney" ? "#EA580C" : "#1D4ED8",
                      border: "none",
                      color: "#fff",
                      padding: "0.6rem",
                      borderRadius: "6px",
                      fontSize: "0.88rem",
                      fontWeight: 700,
                      cursor: "pointer",
                    }}
                  >
                    {infoTransaction.mode_demo ? "Simuler la confirmation" : "J'ai confirmé, vérifier"}
                  </button>
                </div>
              </div>

              {messageAttente ? (
                <div role="status" style={{ textAlign: "center", fontSize: "0.85rem", color: "#92400E", fontWeight: 600 }}>
                  {messageAttente}
                </div>
              ) : null}
            </div>
          ) : null}

          {/* ETAPE TRAITEMENT EN DIRECT */}
          {etape === "traitement" ? (
            <div style={{ textAlign: "center", padding: "2.5rem 1rem" }}>
              <div style={{ display: "inline-block", marginBottom: "1.2rem" }}>
                <span className="react-spinner" style={{ width: "42px", height: "42px", borderWidth: "3px" }}></span>
              </div>
              <h4 style={{ margin: "0 0 0.5rem 0", fontSize: "1.15rem", fontWeight: 700 }}>
                Vérification du paiement auprès de l'opérateur...
              </h4>
            </div>
          ) : null}

          {/* ETAPE 3 : SUCCES ET RECU OFFICIEL */}
          {etape === "succes" && paiementValide ? (
            <div style={{ textAlign: "center", padding: "1rem 0" }}>
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  justifyContent: "center",
                  width: "76px",
                  height: "76px",
                  borderRadius: "50%",
                  background: "#DCFCE7",
                  color: "#16A34A",
                  fontSize: "2.5rem",
                  marginBottom: "1rem",
                  boxShadow: "0 0 0 8px rgba(34, 197, 94, 0.15)",
                }}
              >
                <Check size={40} strokeWidth={2.5} />
              </div>
              <h4 style={{ margin: "0 0 0.4rem 0", fontSize: "1.3rem", color: "#166534", fontWeight: 800 }}>
                Paiement validé avec succès !
              </h4>
              <p style={{ color: "var(--ink-700)", fontSize: "0.88rem", margin: "0 0 1.2rem 0" }}>
                Le paiement est enregistré et le solde de l'élève est à jour.
              </p>

              <div
                style={{
                  background: "#F0FDF4",
                  border: "1px solid #86EFAC",
                  borderRadius: "10px",
                  padding: "1rem 1.2rem",
                  margin: "0 auto 1.4rem auto",
                  maxWidth: "420px",
                  fontSize: "0.88rem",
                  textAlign: "left",
                  lineHeight: "1.6",
                }}
              >
                <div><strong>Élève :</strong> {paiementValide.eleve_nom}</div>
                <div><strong>Montant réglé :</strong> <span style={{ color: "#15803D", fontWeight: 700 }}>{Number(paiementValide.montant).toLocaleString(localeActive())} FCFA</span></div>
                <div><strong>Tranche :</strong> {Number(paiementValide.tranche) === 1 ? "1re" : paiementValide.tranche + "e"} tranche de scolarité</div>
                <div><strong>Référence :</strong> <code style={{ background: "#DCFCE7", padding: "0.1rem 0.3rem", borderRadius: "4px" }}>{paiementValide.reference}</code></div>
                <div style={{ display: "flex", alignItems: "center", gap: "0.5rem", marginTop: "0.4rem" }}>
                  <strong>Mode :</strong>
                  {operateur === "tmoney" ? <LogoTMoney taille={24} /> : <LogoFlooz taille={24} />}
                </div>
              </div>

              <div style={{ display: "flex", justifyContent: "center", gap: "0.8rem", flexWrap: "wrap" }}>
                <button
                  type="button"
                  onClick={telechargerRecu}
                  className="mag-btn-primary"
                  style={{ background: "#16324F", display: "inline-flex", alignItems: "center", gap: "0.5rem", padding: "0.65rem 1.6rem" }}
                  disabled={enCoursPdf}
                >
                  {enCoursPdf ? (
                    <span className="react-spinner"></span>
                  ) : (
                    <>
                      <FileText size={16} /> Télécharger le Reçu Officiel PDF
                    </>
                  )}
                </button>
                                <button type="button" onClick={onFermer} className="mag-btn-secondary" style={{ padding: "0.65rem 1.4rem" }}>
                  Fermer
                </button>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
