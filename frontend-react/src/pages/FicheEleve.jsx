// src/pages/FicheEleve.jsx
// Fiche detaillee d'un eleve : notes par matiere/trimestre, absences,
// bulletins et observations comportementales, reunis en une seule page.
// Accessible a l'Administrateur, a l'Enseignant de la classe de l'eleve,
// et au Parent de cet eleve (qui ne voit pas les observations non
// visibles). Seul un Enseignant de la classe (ou l'Administrateur) peut
// ajouter une observation.
import { useState, useEffect } from "react";
import { lister, obtenir, creer } from "../api.js";
import { Alerte } from "../components/Widgets.jsx";
import Spinner from "../components/Spinner.jsx";
import { telechargerFichierProtege, recupererBlobProtege } from "../telecharger.js";
import { traduireTexte, localeActive } from "../localisation.js";
import VisualiseurPdfModal from "../components/VisualiseurPdfModal.jsx";
import { ArrowLeft, Eye, Download } from "lucide-react";

const LABEL_TYPE_OBS = { positive: "Positive", negative: "Négative", neutre: "Neutre" };
const CLASSE_TYPE_OBS = { positive: "mag-badge-succes", negative: "mag-badge-erreur", neutre: "mag-badge" };

const LABEL_TYPE_EVALUATION = { devoir: "Devoir", interrogation: "Interrogation", composition: "Composition" };

function formaterDate(dateIso) {
  if (!dateIso) return "-";
  return new Date(dateIso + "T00:00:00").toLocaleDateString(localeActive(), { day: "2-digit", month: "short", year: "numeric" });
}

function formaterNote(valeur) {
  if (valeur === null || valeur === undefined || valeur === "") return "-";
  return Number(valeur).toFixed(2).replace(".", ",") + " / 20";
}

export default function FicheEleve({ eleveId, token, role }) {
  const peutAjouterObservation = role === "administrateur" || role === "enseignant";

  const [statut, setStatut] = useState("chargement");
  const [eleve, setEleve] = useState(null);
  const [notes, setNotes] = useState([]);
  const [absences, setAbsences] = useState([]);
  const [bulletins, setBulletins] = useState([]);
  const [observations, setObservations] = useState([]);
  const [message, setMessage] = useState(null);

  const [contenuObs, setContenuObs] = useState("");
  const [typeObs, setTypeObs] = useState("neutre");
  const [visibleParent, setVisibleParent] = useState(true);
  const [enCours, setEnCours] = useState(false);
  const [enCoursTelechargement, setEnCoursTelechargement] = useState(null);
  const [modalPdf, setModalPdf] = useState({ ouvert: false, blob: null, nomFichier: "", titreDoc: "" });

  const previsualiserBulletin = async function (bulletin) {
    setEnCoursTelechargement(bulletin.id);
    try {
      const urlTelechargement = bulletin.fichier_pdf || ("/api/bulletins/" + bulletin.id + "/telecharger/");
      const nomEleve = eleve ? (eleve.nom + "_" + eleve.prenom).replace(/[^a-zA-Z0-9_-]/g, "_") : "eleve";
      const nomFichier = "bulletin_" + nomEleve + "_T" + bulletin.trimestre + ".pdf";
      const blob = await recupererBlobProtege(urlTelechargement, token);
      setModalPdf({
        ouvert: true,
        blob: blob,
        nomFichier: nomFichier,
        titreDoc: `Bulletin Trimestre ${bulletin.trimestre} — ${eleve ? eleve.nom + " " + eleve.prenom : "Élève"}`,
      });
    } catch (err) {
      console.error("Erreur apercu bulletin:", err);
      setMessage({ type: "erreur", texte: "Impossible d'afficher l'aperçu du bulletin : " + (err.message || "") });
    } finally {
      setEnCoursTelechargement(null);
    }
  };

  // Un simple <a href={bulletin.fichier_pdf}> ne fonctionne pas : cette URL
  // pointe vers un endpoint protege (/api/bulletins/<id>/telecharger/) qui
  // exige l'en-tete Authorization, jamais envoye par une navigation directe
  // de lien - le clic aboutissait donc systematiquement a une erreur 401,
  // invisible pour l'utilisateur. On recupere le fichier via fetch (avec le
  // jeton) puis on declenche le telechargement depuis le blob obtenu.
  const telechargerBulletin = async function (bulletin) {
    setEnCoursTelechargement(bulletin.id);
    try {
      const urlTelechargement = bulletin.fichier_pdf || ("/api/bulletins/" + bulletin.id + "/telecharger/");
      const nomFichier = "bulletin_" + (eleve ? (eleve.nom + "_" + eleve.prenom).replace(/[^a-zA-Z0-9_-]/g, "_") : "eleve") + "_T" + bulletin.trimestre + ".pdf";
      await telechargerFichierProtege(urlTelechargement, token, nomFichier);
      setMessage({ type: "succes", texte: "Bulletin téléchargé avec succès." });
    } catch (err) {
      console.error("Erreur de telechargement bulletin:", err);
      setMessage({ type: "erreur", texte: "Impossible de télécharger ce bulletin : " + (err.message || "") });
    }
    setEnCoursTelechargement(null);
  };

  const chargerTout = function () {
    setStatut("chargement");
    Promise.all([
      obtenir("eleves", eleveId, token),
      lister("notes", token, { eleve: eleveId }), lister("absences", token, { eleve: eleveId }),
      lister("bulletins", token, { eleve: eleveId }), lister("observations", token, { eleve: eleveId }),
    ]).then(function (resultats) {
      setEleve(resultats[0]);
      setNotes(resultats[1]);
      setAbsences(resultats[2]);
      setBulletins(resultats[3]);
      setObservations(resultats[4]);
      setStatut("ok");
    }).catch(function () { setStatut("refuse"); });
  };

  useEffect(chargerTout, [token, eleveId]);

  const ajouterObservation = async function (evt) {
    evt.preventDefault();
    setMessage(null);
    setEnCours(true);
    try {
      await creer("observations", token, {
        eleve: Number(eleveId), type_observation: typeObs, contenu: contenuObs, visible_parent: visibleParent,
      });
      setContenuObs(""); setTypeObs("neutre"); setVisibleParent(true);
      setMessage({ type: "succes", texte: "Observation enregistrée." });
      chargerTout();
    } catch (err) {
      setMessage({ type: "erreur", texte: err.message });
    }
    setEnCours(false);
  };

  if (statut === "chargement") return <Spinner texte="Chargement de la fiche de l'élève..." />;
  const boutonRetour = (
    <button type="button" className="mag-btn-lien mag-btn-retour" onClick={function () { window.location.hash = "/eleves"; }}>
      <ArrowLeft size={15} /> {role === "parent" ? "Retour à mes enfants" : "Retour à la liste des élèves"}
    </button>
  );

  if (statut === "refuse") {
    return <>{boutonRetour}<Alerte>Cette fiche n'existe pas ou ne vous est pas accessible.</Alerte></>;
  }

  const nbAbsencesNonJustifiees = absences.filter(function (a) { return !a.justifiee; }).length;

  return (
    <>
      {boutonRetour}
      <div className="mag-page-title">
        <h1>{eleve.nom} {eleve.prenom}</h1>
      </div>

      {message && !peutAjouterObservation ? <Alerte type={message.type}>{message.texte}</Alerte> : null}

      <div className="mag-panneau-form" style={{ marginBottom: "1.8rem" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "1.5rem", flexWrap: "wrap" }}>
          {eleve.photo ? (
            <img
              src={eleve.photo}
              alt={eleve.nom}
              style={{ width: "68px", height: "82px", objectFit: "cover", borderRadius: "8px", border: "2px solid #0284C7", boxShadow: "0 2px 4px rgba(0,0,0,0.08)" }}
            />
          ) : (
            <div style={{ width: "68px", height: "82px", borderRadius: "8px", border: "2px dashed var(--line, #CBD5E1)", display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", background: "rgba(100, 116, 139, 0.05)", fontSize: "0.68rem", color: "var(--ink-500)", textAlign: "center", padding: "0.3rem" }}>
              <span>Photo d'identité</span>
            </div>
          )}
          <div className="mag-grid-4-auto" style={{ flex: 1, minWidth: "260px" }}>
            <div><div className="mag-stat-label">Matricule</div><div style={{ fontWeight: 600 }}>{eleve.matricule}</div></div>
            <div><div className="mag-stat-label">Classe</div><div style={{ fontWeight: 600 }}>{eleve.classe_nom || "-"}</div></div>
            <div><div className="mag-stat-label">Sexe</div><div style={{ fontWeight: 600 }}>{eleve.sexe === "F" ? "Féminin" : "Masculin"}</div></div>
            <div><div className="mag-stat-label">Absences non justifiées</div><div style={{ fontWeight: 600, color: nbAbsencesNonJustifiees > 0 ? "var(--red-600)" : undefined }}>{nbAbsencesNonJustifiees}</div></div>
          </div>
        </div>
      </div>

      {role === "parent" ? (
        <div className="mag-card react-fade-in" style={{ marginBottom: "1.8rem" }}>
          <div className="mag-stat-label" style={{ marginBottom: "0.8rem" }}>
            Équipe pédagogique / Contacts des enseignants
          </div>
          {eleve.enseignants_details && eleve.enseignants_details.length > 0 ? (
            <div style={{ display: "flex", flexWrap: "wrap", gap: "1rem" }}>
              {eleve.enseignants_details.map(function (prof) {
                return (
                  <div key={prof.id} style={{ display: "flex", alignItems: "center", gap: "0.8rem", padding: "0.7rem 1.1rem", border: "1px solid var(--line)", borderRadius: "8px", background: "var(--card-bg, #fff)" }}>
                    <span className="mag-avatar" style={{ width: "34px", height: "34px", fontSize: "0.85rem", background: "rgba(2, 132, 199, 0.1)", color: "#0284C7", fontWeight: 700 }}>
                      {(prof.nom || "?").charAt(0).toUpperCase()}
                    </span>
                    <div>
                      <div style={{ fontWeight: 700, fontSize: "0.92rem", color: "var(--ink-900)" }}>{prof.nom}</div>
                      <div style={{ fontSize: "0.78rem", color: "#0284C7", fontWeight: 600 }}>{prof.specialite || "Enseignant"}</div>
                      <div style={{ fontSize: "0.78rem", color: "var(--ink-500)" }}>{prof.telephone || "Numéro non renseigné"}</div>
                    </div>
                    
                    <button
                      type="button"
                      onClick={function () {
                        try {
                          sessionStorage.setItem("mag_preselection_messagerie", JSON.stringify({ destinataireId: String(prof.id), eleveId: String(eleve.id) }));
                        } catch (e) {}
                        window.location.hash = "/messagerie";
                      }}
                      className="btn-mag-outline"
                      style={{
                        fontSize: "0.75rem",
                        padding: "0.25rem 0.6rem",
                        borderRadius: "4px",
                        display: "inline-flex",
                        alignItems: "center",
                        gap: "0.25rem",
                        marginLeft: "0.3rem",
                      }}
                      title={"Écrire à " + prof.nom}
                    >
                      Messagerie
                    </button>
                  </div>
                );
              })}
            </div>
          ) : (
            <div style={{ fontSize: "0.85rem", color: "var(--ink-600)" }}>
              Aucun enseignant spécifiquement affecté à cette classe pour le moment.
            </div>
          )}
        </div>
      ) : (
        eleve.parents_details && eleve.parents_details.length > 0 ? (
          <div className="mag-card react-fade-in" style={{ marginBottom: "1.8rem" }}>
            <div className="mag-stat-label" style={{ marginBottom: "0.8rem" }}>Parents / Contacts d'urgence</div>
            <div style={{ display: "flex", flexWrap: "wrap", gap: "1rem" }}>
              {eleve.parents_details.map(function (p) {
                return (
                  <div key={p.id} style={{ display: "flex", alignItems: "center", gap: "0.8rem", padding: "0.6rem 1rem", border: "1px solid var(--line)", borderRadius: "8px", background: "var(--card-bg, #fff)" }}>
                    <span className="mag-avatar" style={{ width: "32px", height: "32px", fontSize: "0.85rem" }}>
                      {(p.nom || "?").charAt(0).toUpperCase()}
                    </span>
                    <div>
                      <div style={{ fontWeight: 600, fontSize: "0.9rem" }}>{p.nom}</div>
                      <div style={{ fontSize: "0.8rem", color: "var(--ink-600)" }}>{p.telephone || "Numéro non renseigné"}</div>
                    </div>
                    
                  </div>
                );
              })}
            </div>
          </div>
        ) : null
      )}

      <div className="mag-section-entete"><div className="mag-stat-label">Notes</div><span className="mag-compteur-pill">{notes.length}</span></div>
      <div className="mag-table-wrap" style={{ marginBottom: "2rem" }}>
        <table className="mag-table mag-table-pro">
          <thead><tr><th>Matière</th><th>Type</th><th>Trimestre</th><th>Note</th></tr></thead>
          <tbody>
            {notes.length === 0 ? (
              <tr><td colSpan={4} style={{ textAlign: "center", color: "var(--ink-600)", padding: "1.5rem" }}>Aucune note enregistrée.</td></tr>
            ) : notes.map(function (n) {
              return <tr key={n.id}><td>{n.matiere_nom}</td><td>{LABEL_TYPE_EVALUATION[n.type_evaluation] || n.type_evaluation}</td><td>Trim. {n.trimestre}</td><td style={{ fontWeight: 600 }}>{formaterNote(n.valeur)}</td></tr>;
            })}
          </tbody>
        </table>
      </div>

      <div className="mag-section-entete"><div className="mag-stat-label">Absences</div><span className="mag-compteur-pill">{absences.length}</span></div>
      <div className="mag-table-wrap" style={{ marginBottom: "2rem" }}>
        <table className="mag-table mag-table-pro">
          <thead><tr><th>Date</th><th>Statut</th><th>Motif</th></tr></thead>
          <tbody>
            {absences.length === 0 ? (
              <tr><td colSpan={3} style={{ textAlign: "center", color: "var(--ink-600)", padding: "1.5rem" }}>Aucune absence enregistrée.</td></tr>
            ) : absences.map(function (a) {
              return (
                <tr key={a.id}>
                  <td style={{ whiteSpace: "nowrap" }}>{formaterDate(a.date)}</td>
                  <td>{a.justifiee ? <span className="mag-badge-succes">Justifiée</span> : <span className="mag-badge-erreur">Non justifiée</span>}</td>
                  <td style={{ color: "var(--ink-600)" }}>{a.motif || "-"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mag-section-entete"><div className="mag-stat-label">Bulletins</div><span className="mag-compteur-pill">{bulletins.length}</span></div>
      <div className="mag-table-wrap" style={{ marginBottom: "2rem" }}>
        <table className="mag-table mag-table-pro">
          <thead><tr><th>Trimestre</th><th>Moyenne</th><th>Rang</th><th></th></tr></thead>
          <tbody>
            {bulletins.length === 0 ? (
              <tr><td colSpan={4} style={{ textAlign: "center", color: "var(--ink-600)", padding: "1.5rem" }}>Aucun bulletin généré.</td></tr>
            ) : bulletins.map(function (b) {
              return (
                <tr key={b.id}>
                  <td>Trim. {b.trimestre}</td>
                  <td style={{ fontWeight: 600 }}>{formaterNote(b.moyenne_generale)}</td>
                  <td>{b.rang ? (b.rang === 1 ? "1er" : b.rang + "e") + " / " + b.effectif_classe : "-"}</td>
                  <td style={{ textAlign: "right", whiteSpace: "nowrap" }}>
                    {b.fichier_pdf ? (
                      <>
                        <button
                          type="button"
                          className="mag-btn-lien"
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: "0.25rem",
                            marginRight: "0.75rem",
                            color: "var(--azur-500)",
                            fontWeight: 600,
                          }}
                          onClick={function () { previsualiserBulletin(b); }}
                          disabled={enCoursTelechargement === b.id}
                          title="Aperçu et impression directe"
                        >
                          <Eye size={14} /> Aperçu
                        </button>
                        <button
                          type="button"
                          className="mag-btn-lien"
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: "0.25rem",
                            fontWeight: 600,
                          }}
                          onClick={function () { telechargerBulletin(b); }}
                          disabled={enCoursTelechargement === b.id}
                          title="Télécharger le fichier PDF"
                        >
                          {enCoursTelechargement === b.id ? (
                            <span style={{ color: "var(--azur-500)" }}>PDF...</span>
                          ) : (
                            <>
                              <Download size={14} /> Télécharger
                            </>
                          )}
                        </button>
                      </>
                    ) : "-"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mag-section-entete"><div className="mag-stat-label">Observations comportementales</div><span className="mag-compteur-pill">{observations.length}</span></div>

      {peutAjouterObservation ? (
        <div className="mag-panneau-form react-fade-in" style={{ marginBottom: "1.4rem", maxWidth: "680px" }}>
          {message ? <Alerte type={message.type}>{message.texte}</Alerte> : null}
          <form onSubmit={ajouterObservation}>
            <div className="mag-grid-2">
              <div className="mag-field">
                <label htmlFor="obs-type">Type</label>
                <select id="obs-type" value={typeObs} onChange={function (e) { setTypeObs(e.target.value); }} style={{ width: "100%", padding: "0.6rem", border: "1px solid var(--line)", borderRadius: "6px" }}>
                  <option value="positive">Positive</option>
                  <option value="neutre">Neutre</option>
                  <option value="negative">Négative</option>
                </select>
              </div>
              <div className="mag-field" style={{ display: "flex", alignItems: "center" }}>
                <label style={{ display: "flex", alignItems: "center", gap: "0.5rem", fontWeight: 400 }}>
                  <input type="checkbox" checked={visibleParent} onChange={function (e) { setVisibleParent(e.target.checked); }} />
                  Visible par le parent
                </label>
              </div>
            </div>
            <div className="mag-field">
              <label htmlFor="obs-contenu">Contenu</label>
              <textarea id="obs-contenu" rows={2} value={contenuObs} onChange={function (e) { setContenuObs(e.target.value); }} required style={{ width: "100%", padding: "0.6rem", border: "1px solid var(--line)", borderRadius: "6px", fontFamily: "inherit" }} />
            </div>
            <button type="submit" className="mag-btn-primary" style={{ width: "auto", padding: "0.6rem 1.8rem" }} disabled={enCours}>
              {enCours ? <span className="react-spinner"></span> : "Ajouter l'observation"}
            </button>
          </form>
        </div>
      ) : null}

      <div className="mag-table-wrap">
        <table className="mag-table mag-table-pro">
          <thead><tr><th>Date</th><th>Type</th><th>Contenu</th><th>Enseignant</th></tr></thead>
          <tbody>
            {observations.length === 0 ? (
              <tr><td colSpan={4} style={{ textAlign: "center", color: "var(--ink-600)", padding: "1.5rem" }}>Aucune observation enregistrée.</td></tr>
            ) : observations.map(function (o) {
              return (
                <tr key={o.id}>
                    <td>{new Date(o.date_observation).toLocaleDateString(localeActive())}</td>
                  <td><span className={CLASSE_TYPE_OBS[o.type_observation]}>{traduireTexte(LABEL_TYPE_OBS[o.type_observation])}</span></td>
                  <td>{o.contenu}</td>
                  <td style={{ color: "var(--ink-600)" }}>{o.enseignant_nom || "-"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      {/* Visualiseur Modal PDF officiel */}
      <VisualiseurPdfModal
        ouvert={modalPdf.ouvert}
        onFermer={function () { setModalPdf({ ouvert: false, blob: null, nomFichier: "", titreDoc: "" }); }}
        blob={modalPdf.blob}
        nomFichier={modalPdf.nomFichier}
        titreDoc={modalPdf.titreDoc}
      />
    </>
  );
}
