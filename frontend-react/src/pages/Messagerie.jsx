// src/pages/Messagerie.jsx
// Messagerie Parent <-> Enseignant : la liste des discussions, puis la discussion
// ouverte. Une discussion = une personne + un élève. Les personnes proposées pour
// un élève sont uniquement les siennes ; le serveur applique la même règle.
import { useState, useEffect, useMemo, useRef } from "react";
import { ArrowLeft, Ban, Check, CheckCheck, ChevronDown, Copy, FileText, MessageSquare, Reply, Search, SendHorizontal, Smile, SquarePen, Trash2, X } from "lucide-react";
import { lister, creer, supprimer, obtenirContactsMessagerie, marquerDiscussionLue, recupererProfil } from "../api.js";
import { EVENEMENT_ETAT_MESSAGERIE, demanderEtatMessagerie } from "../messagerie.js";
import { Alerte } from "../components/Widgets.jsx";
import Spinner from "../components/Spinner.jsx";
import ConfirmModal from "../components/ConfirmModal.jsx";
import useConfirmation from "../hooks/useConfirmation.js";

const EMOJIS = "😀 😄 😊 😉 🙂 😍 😂 😅 😢 😟 😮 🤔 👍 👎 👏 🙏 🤝 💪 👋 ✌️ ❤️ ⭐ 🎉 🏆 ✅ ❌ ⚠️ 📚 📖 ✏️ 📝 🎓 📅 ⏰ 📞 🏫".split(" ");
const DEUX_JOURS = 2 * 86400000;

const MODELES = {
  parent: [
    ["Justifier une absence", "Bonjour {nom},\n\nMon enfant {eleve} est malade et ne pourra pas venir en cours aujourd'hui. Je vous transmettrai un justificatif à son retour.\n\nCordialement."],
    ["Demander un rendez-vous", "Bonjour {nom},\n\nJe souhaite vous rencontrer au sujet du travail de {eleve}. Quand seriez-vous disponible cette semaine ?\n\nCordialement."],
    ["Parler des notes", "Bonjour {nom},\n\nJe vous écris au sujet des derniers résultats de {eleve}. Que conseillez-vous pour l'aider à progresser ?\n\nCordialement."],
    ["Question sur les devoirs", "Bonjour {nom},\n\nJ'ai une question sur les devoirs de {eleve} : "],
  ],
  enseignant: [
    ["Proposer un entretien", "Bonjour {nom},\n\nJe souhaite vous rencontrer au sujet du suivi de {eleve}. Quelles sont vos disponibilités ?\n\nCordialement."],
    ["Point sur le travail", "Bonjour {nom},\n\nJe vous écris pour faire le point sur le travail de {eleve} : "],
    ["Signaler une absence", "Bonjour {nom},\n\n{eleve} était absent(e) aujourd'hui. Merci de nous transmettre un justificatif.\n\nCordialement."],
    ["Féliciter", "Bonjour {nom},\n\n{eleve} a fait de beaux progrès. Toutes nos félicitations !\n\nCordialement."],
  ],
};

// Les adresses web deviennent des liens ; le reste est toujours affiché comme du simple texte.
function avecLiens(texte) {
  return texte.split(/(https?:\/\/[^\s<>"]+)/g).map(function (morceau, i) {
    return i % 2 ? <a key={i} href={morceau} target="_blank" rel="noopener noreferrer">{morceau}</a> : morceau;
  });
}

const apercu = function (m) { return m.supprime ? "Message supprimé" : m.contenu; };
const cleDe = function (personne, eleve) { return personne + ":" + eleve; };
const sansAccents = function (texte) {
  return (texte || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
};
const initiales = function (nom) {
  return (nom || "?").split(" ").filter(Boolean).map(function (n) { return n[0]; }).join("").slice(0, 2).toUpperCase();
};
const heure = function (date) { return date.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }); };

function nomDuJour(date) {
  const minuit = new Date();
  minuit.setHours(0, 0, 0, 0);
  const jours = Math.round((minuit - new Date(date.getFullYear(), date.getMonth(), date.getDate())) / 86400000);
  if (jours <= 0) return "Aujourd'hui";
  if (jours === 1) return "Hier";
  return date.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
}

function dateCourte(date) {
  const jour = nomDuJour(date);
  if (jour === "Aujourd'hui") return heure(date);
  return jour === "Hier" ? jour : date.toLocaleDateString("fr-FR", { day: "2-digit", month: "2-digit", year: "2-digit" });
}

function grouper(messages, monId) {
  const groupes = {};
  messages.forEach(function (m) {
    const envoye = m.expediteur === monId;
    const personne = envoye ? m.destinataire : m.expediteur;
    const cle = cleDe(personne, m.eleve);
    if (!groupes[cle]) {
      groupes[cle] = {
        cle: cle, personne: personne, eleve: m.eleve, eleveNom: m.eleve_nom, classe: m.classe,
        nom: envoye ? m.destinataire_nom : m.expediteur_nom, messages: [], nonLus: 0,
      };
    }
    groupes[cle].messages.push(Object.assign({}, m, { envoye: envoye, date: new Date(m.date_envoi) }));
    if (!envoye && !m.lu) groupes[cle].nonLus += 1;
  });
  const liste = Object.values(groupes);
  liste.forEach(function (g) {
    g.messages.sort(function (a, b) { return a.id - b.id; });
    g.dernier = g.messages[g.messages.length - 1];
  });
  return liste.sort(function (a, b) { return b.dernier.id - a.dernier.id; });
}

// Une couleur stable par personne, comme pour deux contacts au même nom.
const COULEURS = ["#1E3A8A", "#00695C", "#6A3D9A", "#A0430A", "#9B2C5E", "#2F6B2F", "#36586B"];
function Avatar({ id, nom }) {
  return <span className="mag-msg-avatar" style={{ background: COULEURS[id % COULEURS.length] }} aria-hidden="true">{initiales(nom)}</span>;
}

function NouvelleDiscussion({ contacts, role, onChoisir, onRetour }) {
  const [recherche, setRecherche] = useState("");
  const [voirSans, setVoirSans] = useState(false);
  const mots = sansAccents(recherche).split(" ").filter(Boolean);
  const correspond = function (texte) {
    const t = sansAccents(texte);
    return mots.every(function (mot) { return t.includes(mot); });
  };
  const lignes = contacts.flatMap(function (c) {
    return c.personnes.map(function (p) { return Object.assign({}, p, { cle: cleDe(p.id, c.eleve), eleveNom: c.eleve_nom, classe: c.classe }); });
  }).filter(function (l) { return correspond([l.nom, l.fonction, l.precision, l.eleveNom, l.classe].join(" ")); })
    .sort(function (a, b) { return a.nom.localeCompare(b.nom, "fr") || a.eleveNom.localeCompare(b.eleveNom, "fr"); });
  const sans = contacts.filter(function (c) { return !c.personnes.length && correspond(c.eleve_nom + " " + c.classe); });
  // Pendant une recherche, on montre directement l'élève trouvé, même sans parent.
  const sansVisibles = voirSans || mots.length ? sans : [];
  let lettrePrecedente = "";

  return (
    <>
      <div className="mag-msg-liste-haut">
        <div className="mag-msg-haut mag-msg-nouveau-titre">
          <button type="button" className="mag-msg-icone" onClick={onRetour} aria-label="Retour aux discussions"><ArrowLeft size={22} /></button>
          <h2 className="mag-msg-titre">Nouvelle discussion</h2>
        </div>
        <div className="mag-msg-recherche">
          <Search size={17} aria-hidden="true" />
          <input type="search" autoFocus value={recherche} onChange={function (e) { setRecherche(e.target.value); }}
            onKeyDown={function (e) { if (e.key === "Escape") onRetour(); }}
            aria-label={role === "parent" ? "Rechercher un enseignant ou une matière" : "Rechercher un parent, un élève ou une classe"}
            placeholder={role === "parent" ? "Enseignant ou matière" : "Parent, élève ou classe"} />
        </div>
      </div>
      <div className="mag-msg-discussions">
        {lignes.map(function (l) {
          const lettre = sansAccents(l.nom).charAt(0).toUpperCase();
          const nouvelle = lettre !== lettrePrecedente;
          lettrePrecedente = lettre;
          return (
            <div key={l.cle}>
              {nouvelle ? <div className="mag-msg-lettre" aria-hidden="true">{lettre}</div> : null}
              <button type="button" className="mag-msg-discussion" onClick={function () { onChoisir(l.cle); }}>
                <Avatar id={l.id} nom={l.nom} />
                <span className="mag-msg-resume">
                  <span className="mag-msg-haut"><strong>{l.nom}</strong></span>
                  <span className="mag-msg-extrait">{role === "parent" ? l.fonction : "Parent de " + l.eleveNom + (l.classe ? " • " + l.classe : "")}</span>
                  {role === "parent" || l.precision ? (
                    <span className="mag-msg-eleve">{[role === "parent" ? "Pour " + l.eleveNom : "", l.precision].filter(Boolean).join(" • ")}</span>
                  ) : null}
                </span>
              </button>
            </div>
          );
        })}
        {!lignes.length && !sansVisibles.length ? (
          <p className="mag-msg-vide-liste">{mots.length ? "Aucun résultat."
            : role !== "parent" ? "Aucun parent n'est encore rattaché à vos élèves."
            : contacts.length ? "Aucun enseignant pour la classe de votre enfant." : "Aucun enfant n'est rattaché à votre compte. Contactez l'école."}</p>
        ) : null}
        {role !== "parent" && sans.length ? (
          <div className="mag-msg-sans">
            {mots.length ? null : (
              <button type="button" aria-expanded={voirSans} onClick={function () { setVoirSans(!voirSans); }}>
                {sans.length > 1 ? sans.length + " élèves sans parent rattaché" : "1 élève sans parent rattaché"}
                <ChevronDown size={18} aria-hidden="true" />
              </button>
            )}
            {sansVisibles.length ? <p>Demandez à l'administration de rattacher leur parent pour pouvoir écrire.</p> : null}
            {sansVisibles.length ? <ul>{sansVisibles.map(function (c) { return <li key={c.eleve}><span>{c.eleve_nom}</span><span>{c.classe}</span></li>; })}</ul> : null}
          </div>
        ) : null}
      </div>
    </>
  );
}

export default function Messagerie({ token, role }) {
  const [messages, setMessages] = useState([]);
  const [contacts, setContacts] = useState([]);
  const [monId, setMonId] = useState(null);
  const [statut, setStatut] = useState("chargement");
  const [ouverte, setOuverte] = useState(null); // clé de la discussion
  const [nouveau, setNouveau] = useState(false); // liste des contacts à la place des discussions
  const [chercheFil, setChercheFil] = useState(null); // recherche dans la discussion ouverte
  const [recherche, setRecherche] = useState("");
  const [brouillons, setBrouillons] = useState({}); // un texte par discussion : jamais envoyé à la mauvaise personne
  const [panneau, setPanneau] = useState(null); // "modeles", "emojis" ou rien
  const [filtre, setFiltre] = useState("toutes");
  const [reponse, setReponse] = useState(null); // message cité
  const [menu, setMenu] = useState(null); // message dont le menu est ouvert
  const [repere, setRepere] = useState(null); // premier message non lu à l'ouverture
  const [loin, setLoin] = useState(false); // remonté dans l'historique
  const confirmation = useConfirmation();
  const [erreur, setErreur] = useState("");
  const [enCours, setEnCours] = useState(false);

  const filRef = useRef(null);
  const saisieRef = useRef(null);
  const version = useRef(null);

  const recharger = function () {
    return lister("messages", token).then(setMessages);
  };

  const chargerTout = function () {
    setStatut("chargement");
    Promise.all([lister("messages", token), obtenirContactsMessagerie(token), recupererProfil(token)])
      .then(function (r) {
        setMessages(r[0]);
        setContacts(r[1]);
        setMonId(r[2].id);
        setStatut("ok");
        // Arrivée depuis la fiche d'un élève : la discussion choisie s'ouvre directement.
        try {
          const choix = JSON.parse(sessionStorage.getItem("mag_preselection_messagerie") || "null");
          sessionStorage.removeItem("mag_preselection_messagerie");
          if (choix && r[1].some(function (c) {
            return String(c.eleve) === choix.eleveId && c.personnes.some(function (p) { return String(p.id) === choix.destinataireId; });
          })) setOuverte(cleDe(choix.destinataireId, choix.eleveId));
        } catch (e) {}
      })
      .catch(function () { setStatut("refuse"); });
  };
  useEffect(chargerTout, [token]);

  // Le menu interroge régulièrement le serveur ; la liste n'est relue que si quelque chose a changé.
  useEffect(function () {
    const surEtat = function (e) {
      const avant = version.current;
      version.current = e.detail.version;
      if (avant !== null && avant !== e.detail.version) recharger().catch(function () { version.current = avant; });
    };
    window.addEventListener(EVENEMENT_ETAT_MESSAGERIE, surEtat);
    demanderEtatMessagerie();
    return function () { window.removeEventListener(EVENEMENT_ETAT_MESSAGERIE, surEtat); };
  }, [token]);

  const discussions = useMemo(function () { return grouper(messages, monId); }, [messages, monId]);

  const contactDe = function (cle) {
    for (const c of contacts) {
      const p = c.personnes.find(function (x) { return cleDe(x.id, c.eleve) === cle; });
      if (p) return { cle: cle, personne: p.id, nom: p.nom, fonction: p.fonction, precision: p.precision, eleve: c.eleve, eleveNom: c.eleve_nom, classe: c.classe };
    }
    return null;
  };

  const autorisee = ouverte ? contactDe(ouverte) : null;
  const existante = discussions.find(function (d) { return d.cle === ouverte; });
  const active = existante || autorisee;
  const fil = existante ? existante.messages : [];
  const nonLus = existante ? existante.nonLus : 0;
  const texte = brouillons[ouverte] || "";

  // Ouvrir une discussion marque ses messages comme lus, seulement si la page est regardée.
  useEffect(function () {
    if (!existante || !nonLus) return undefined;
    const marquer = function () {
      if (document.hidden) return;
      const personne = existante.personne;
      const eleve = existante.eleve;
      marquerDiscussionLue(token, personne, eleve).then(function () {
        setMessages(function (liste) {
          return liste.map(function (m) { return m.expediteur === personne && m.eleve === eleve ? Object.assign({}, m, { lu: true }) : m; });
        });
        demanderEtatMessagerie();
      }).catch(function () {});
    };
    marquer();
    document.addEventListener("visibilitychange", marquer);
    return function () { document.removeEventListener("visibilitychange", marquer); };
  }, [ouverte, nonLus]);

  const descendre = function () {
    if (filRef.current) filRef.current.scrollTop = filRef.current.scrollHeight;
  };
  useEffect(function () {
    setLoin(false);
    const barre = filRef.current && filRef.current.querySelector(".mag-msg-repere");
    if (barre) barre.scrollIntoView({ block: "center" });
    else descendre();
  }, [ouverte]);
  useEffect(function () {
    // Un message reçu ne déplace pas la personne qui relit l'historique.
    if (fil.length && (!loin || fil[fil.length - 1].envoye)) descendre();
  }, [fil.length]);
  useEffect(function () { if (reponse && !loin) descendre(); }, [reponse, panneau]);

  useEffect(function () {
    if (!menu) return undefined;
    const fermer = function (e) { if (e.type === "click" || e.key === "Escape") setMenu(null); };
    document.addEventListener("click", fermer);
    document.addEventListener("keydown", fermer);
    return function () {
      document.removeEventListener("click", fermer);
      document.removeEventListener("keydown", fermer);
    };
  }, [menu]);

  // La zone de saisie grandit avec le texte.
  useEffect(function () {
    const zone = saisieRef.current;
    if (!zone) return;
    zone.style.height = "auto";
    zone.style.height = Math.min(zone.scrollHeight + 2, 160) + "px";
  }, [ouverte, texte]);

  const ouvrir = function (cle) {
    setOuverte(cle);
    setNouveau(false);
    setChercheFil(null);
    setErreur("");
    setPanneau(null);
    setReponse(null);
    const d = discussions.find(function (x) { return x.cle === cle; });
    const premier = d && d.nonLus ? d.messages.find(function (m) { return !m.envoye && !m.lu; }) : null;
    setRepere(premier ? { id: premier.id, nombre: d.nonLus } : null);
  };

  const ecrire = function (valeur, cle) {
    setBrouillons(function (b) { return Object.assign({}, b, { [cle || ouverte]: valeur }); });
  };

  const choisirModele = function (modele) {
    const rempli = modele.replaceAll("{nom}", active.nom).replaceAll("{eleve}", active.eleveNom);
    ecrire(texte.trim() ? texte.trimEnd() + "\n\n" + rempli : rempli);
    setPanneau(null);
    if (saisieRef.current) saisieRef.current.focus();
  };

  const ajouterEmoji = function (emoji) {
    const zone = saisieRef.current;
    const position = zone ? zone.selectionStart : texte.length;
    ecrire((texte.slice(0, position) + emoji + texte.slice(position)).slice(0, 3000));
    if (zone) requestAnimationFrame(function () { zone.setSelectionRange(position + emoji.length, position + emoji.length); });
  };

  const repondre = function (m) {
    setReponse(m);
    if (saisieRef.current) saisieRef.current.focus();
  };

  const effacer = async function (m) {
    const ok = await confirmation.demander("Le texte disparaîtra pour vous et pour " + active.nom + ". La mention « message supprimé » restera visible.", {
      titre: "Supprimer ce message ?", danger: true, texteConfirmer: "Supprimer",
    });
    if (!ok) return;
    setErreur("");
    try {
      await supprimer("messages", m.id, token);
      setMessages(function (liste) {
        return liste.map(function (x) { return x.id === m.id ? Object.assign({}, x, { contenu: "", supprime: true }) : x; });
      });
      if (reponse && reponse.id === m.id) setReponse(null);
    } catch (err) {
      setErreur(err.message);
    }
  };

  const envoyer = async function (evt) {
    if (evt) evt.preventDefault();
    if (!texte.trim() || enCours) return;
    const cle = ouverte;
    setErreur("");
    setEnCours(true);
    try {
      const cree = await creer("messages", token, { destinataire: active.personne, eleve: active.eleve, contenu: texte.trim(), reponse_a: reponse ? reponse.id : null });
      ecrire("", cle);
      setReponse(null);
      setPanneau(null);
      setRepere(null);
      setMessages(function (liste) {
        return liste.some(function (m) { return m.id === cree.id; }) ? liste : liste.concat([cree]);
      });
    } catch (err) {
      setErreur(err.message);
    }
    setEnCours(false);
    if (saisieRef.current) saisieRef.current.focus();
  };

  const toucheClavier = function (e) {
    // Sur téléphone, Entrée va à la ligne : on envoie avec le bouton.
    if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing && !window.matchMedia("(pointer: coarse)").matches) envoyer(e);
  };

  const titre = <h1 className="mag-visuellement-cache">Messagerie</h1>;
  if (statut === "chargement") return <>{titre}<Spinner texte="Chargement de la messagerie..." /></>;
  if (statut === "refuse") {
    return (
      <>
        {titre}
        <Alerte type="erreur">Impossible de charger la messagerie.</Alerte>
        <button type="button" className="mag-btn-primary" style={{ width: "auto", padding: "0.6rem 1.4rem" }} onClick={chargerTout}>Réessayer</button>
      </>
    );
  }

  const cherche = sansAccents(recherche);
  const listeVisible = discussions.filter(function (d) {
    return (filtre === "toutes" || d.nonLus || d.cle === ouverte)
      && sansAccents(d.nom + " " + d.eleveNom + " " + d.classe).includes(cherche);
  });

  let droite;
  if (!active) {
    droite = (
      <div className="mag-msg-accueil">
        <MessageSquare size={40} strokeWidth={1.4} aria-hidden="true" />
        <p>{discussions.length ? "Choisissez une discussion pour la lire." : (role === "parent" ? "Écrivez aux enseignants de votre enfant." : "Écrivez aux parents de vos élèves.")}</p>
      </div>
    );
  } else {
    const cherchee = sansAccents(chercheFil || "").trim();
    const filVisible = cherchee ? fil.filter(function (m) { return !m.supprime && sansAccents(m.contenu).includes(cherchee); }) : fil;
    let jourPrecedent = "";
    let auteurPrecedent = null;
    droite = (
      <>
        <div className="mag-msg-entete">
          <button type="button" className="mag-msg-icone mag-msg-retour" onClick={function () { ouvrir(null); }} aria-label="Retour aux discussions"><ArrowLeft size={22} /></button>
          <Avatar id={active.personne} nom={active.nom} />
          <div className="mag-msg-identite">
            <h2 className="mag-msg-nom">{active.nom}</h2>
            <div className="mag-msg-detail">
              {role === "parent"
                ? (autorisee ? autorisee.fonction + " • " : "") + "Au sujet de " + active.eleveNom
                : "Parent de " + active.eleveNom}
              {active.classe ? ", " + active.classe : ""}
              {autorisee && autorisee.precision ? " • " + autorisee.precision : ""}
            </div>
          </div>
          {fil.length ? (
            <button type="button" className="mag-msg-icone mag-msg-loupe" aria-label="Rechercher dans la discussion" title="Rechercher dans la discussion"
              aria-expanded={chercheFil !== null} onClick={function () { setChercheFil(chercheFil === null ? "" : null); }}><Search size={20} /></button>
          ) : null}
        </div>
        {chercheFil !== null ? (
          <div className="mag-msg-cherche-fil">
            <div className="mag-msg-recherche">
              <Search size={17} aria-hidden="true" />
              <input type="search" autoFocus value={chercheFil} onChange={function (e) { setChercheFil(e.target.value); }}
                onKeyDown={function (e) { if (e.key === "Escape") setChercheFil(null); }} aria-label="Rechercher dans la discussion" placeholder="Rechercher dans la discussion" />
            </div>
            {chercheFil.trim() ? <span aria-live="polite">{filVisible.length} résultat{filVisible.length > 1 ? "s" : ""}</span> : null}
          </div>
        ) : null}

        <div className="mag-msg-zone">
          <div className="mag-msg-fil" ref={filRef} role="log" aria-label={"Discussion avec " + active.nom} tabIndex={0}
            onScroll={function (e) { setLoin(e.target.scrollHeight - e.target.scrollTop - e.target.clientHeight > 160); }}>
            {fil.length === 0 ? <div className="mag-msg-jour">Aucun message pour le moment</div> : filVisible.map(function (m) {
              const jour = nomDuJour(m.date);
              const separateur = jour !== jourPrecedent;
              const barre = repere && repere.id === m.id;
              const premier = separateur || barre || auteurPrecedent !== m.expediteur;
              jourPrecedent = jour;
              auteurPrecedent = m.expediteur;
              const cite = m.reponse_a ? fil.find(function (x) { return x.id === m.reponse_a; }) : null;
              const effacable = m.envoye && Date.now() - m.date < DEUX_JOURS;
              return (
                <div key={m.id} id={"msg-" + m.id} className={"mag-msg-ligne" + (premier ? " premier" : "")}>
                  {separateur ? <div className="mag-msg-jour">{jour}</div> : null}
                  {barre ? <div className="mag-msg-repere"><span>{repere.nombre > 1 ? repere.nombre + " messages non lus" : "1 message non lu"}</span></div> : null}
                  <div className={"mag-msg-bulle" + (m.envoye ? " envoyee" : "") + (menu === m.id ? " menu-ouvert" : "")}>
                    <span className="mag-visuellement-cache">{m.envoye ? "Vous : " : m.expediteur_nom + " : "}</span>
                    {cite && !m.supprime ? (
                      <button type="button" className="mag-msg-citation" onClick={function () {
                        const cible = document.getElementById("msg-" + cite.id);
                        if (cible) cible.scrollIntoView({ behavior: "smooth", block: "center" });
                      }}>
                        <strong>{cite.envoye ? "Vous" : cite.expediteur_nom}</strong><span>{apercu(cite)}</span>
                      </button>
                    ) : null}
                    {m.supprime
                      ? <span className="mag-msg-texte supprime"><Ban size={15} aria-hidden="true" /> {m.envoye ? "Vous avez supprimé ce message" : "Ce message a été supprimé"}</span>
                      : <span className="mag-msg-texte">{avecLiens(m.contenu)}</span>}
                    <span className="mag-msg-heure">
                      {heure(m.date)}
                      {m.envoye && !m.supprime ? (
                        <span className={m.lu ? "lu" : ""} title={m.lu ? "Lu" : "Envoyé"}>
                          {m.lu ? <CheckCheck size={16} aria-hidden="true" /> : <Check size={16} aria-hidden="true" />}
                          <span className="mag-visuellement-cache">{m.lu ? "Lu" : "Envoyé"}</span>
                        </span>
                      ) : null}
                    </span>
                    {m.supprime ? null : (
                      <button type="button" className="mag-msg-fleche" aria-label="Options du message" aria-expanded={menu === m.id}
                        onClick={function (e) { e.stopPropagation(); setMenu(menu === m.id ? null : m.id); }}><ChevronDown size={18} /></button>
                    )}
                    {menu === m.id ? (
                      <div className="mag-msg-menu">
                        {autorisee ? <button type="button" onClick={function () { repondre(m); }}><Reply size={16} aria-hidden="true" /> Répondre</button> : null}
                        <button type="button" onClick={function () { if (navigator.clipboard) navigator.clipboard.writeText(m.contenu).catch(function () {}); }}><Copy size={16} aria-hidden="true" /> Copier</button>
                        {effacable ? <button type="button" onClick={function () { effacer(m); }}><Trash2 size={16} aria-hidden="true" /> Supprimer</button> : null}
                      </div>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
          {loin ? (
            <button type="button" className="mag-msg-descendre" onClick={descendre} aria-label="Aller aux derniers messages">
              <ChevronDown size={22} />{nonLus ? <span className="mag-msg-pastille">{nonLus}</span> : null}
            </button>
          ) : null}
        </div>

        {autorisee ? (
          <form className="mag-msg-saisie" onSubmit={envoyer}>
            {erreur ? <Alerte type="erreur">{erreur}</Alerte> : null}
            {panneau === "modeles" ? (
              <div className="mag-msg-modeles">
                {MODELES[role === "enseignant" ? "enseignant" : "parent"].map(function (m) {
                  return <button type="button" key={m[0]} onClick={function () { choisirModele(m[1]); }}>{m[0]}</button>;
                })}
              </div>
            ) : null}
            {panneau === "emojis" ? (
              <div className="mag-msg-emojis">
                {EMOJIS.map(function (x) { return <button type="button" key={x} onClick={function () { ajouterEmoji(x); }}>{x}</button>; })}
              </div>
            ) : null}
            {reponse ? (
              <div className="mag-msg-reponse">
                <div className="mag-msg-citation"><strong>{reponse.envoye ? "Vous" : reponse.expediteur_nom}</strong><span>{apercu(reponse)}</span></div>
                <button type="button" className="mag-msg-icone" onClick={function () { setReponse(null); }} aria-label="Annuler la réponse"><X size={20} /></button>
              </div>
            ) : null}
            <div className="mag-msg-barre">
              <button type="button" className="mag-msg-icone" onClick={function () { setPanneau(panneau === "emojis" ? null : "emojis"); }}
                aria-label="Émojis" title="Émojis" aria-expanded={panneau === "emojis"}><Smile size={23} /></button>
              <button type="button" className="mag-msg-icone" onClick={function () { setPanneau(panneau === "modeles" ? null : "modeles"); }}
                aria-label="Modèles de message" title="Modèles de message" aria-expanded={panneau === "modeles"}><FileText size={21} /></button>
              <textarea ref={saisieRef} rows={1} maxLength={3000} value={texte} aria-label="Votre message" placeholder="Écrivez un message"
                onChange={function (e) { ecrire(e.target.value); }} onKeyDown={toucheClavier} />
              <button type="submit" className="mag-msg-envoyer" disabled={enCours || !texte.trim()} aria-label="Envoyer" title="Envoyer"><SendHorizontal size={20} /></button>
            </div>
          </form>
        ) : (
          <div className="mag-msg-fermee">Vous ne pouvez plus écrire à cette personne au sujet de cet élève.</div>
        )}
      </>
    );
  }

  return (
    <>
      {titre}
      <div className={"mag-msg" + (ouverte ? " ouverte" : "")}>
        <section className="mag-msg-liste" aria-label={nouveau ? "Nouvelle discussion" : "Discussions"}>
          {nouveau ? <NouvelleDiscussion contacts={contacts} role={role} onChoisir={ouvrir} onRetour={function () { setNouveau(false); }} /> : <>
          <div className="mag-msg-liste-haut">
            <div className="mag-msg-haut">
              <h2 className="mag-msg-titre">Discussions</h2>
              <button type="button" className="mag-msg-icone" onClick={function () { setNouveau(true); }} aria-label="Nouvelle discussion" title="Nouvelle discussion"><SquarePen size={21} /></button>
            </div>
            <div className="mag-msg-recherche">
              <Search size={17} aria-hidden="true" />
              <input type="search" value={recherche} onChange={function (e) { setRecherche(e.target.value); }} aria-label="Rechercher une discussion" placeholder="Rechercher une discussion" />
            </div>
            <div className="mag-msg-filtres">
              {[["toutes", "Toutes"], ["non-lues", "Non lues"]].map(function (f) {
                return <button type="button" key={f[0]} aria-pressed={filtre === f[0]} onClick={function () { setFiltre(f[0]); }}>{f[1]}</button>;
              })}
            </div>
          </div>
          <div className="mag-msg-discussions">
            {listeVisible.length === 0 ? <p className="mag-msg-vide-liste">{!discussions.length ? "Aucune discussion." : filtre === "non-lues" && !cherche ? "Aucun message non lu." : "Aucun résultat."}</p> : null}
            {listeVisible.map(function (d) {
              return (
                <button type="button" key={d.cle} onClick={function () { ouvrir(d.cle); }} aria-current={d.cle === ouverte ? "true" : undefined}
                  className={"mag-msg-discussion" + (d.cle === ouverte ? " active" : "") + (d.nonLus ? " non-lue" : "")}>
                  <Avatar id={d.personne} nom={d.nom} />
                  <span className="mag-msg-resume">
                    <span className="mag-msg-haut"><strong>{d.nom}</strong><time dateTime={d.dernier.date_envoi}>{dateCourte(d.dernier.date)}</time></span>
                    <span className="mag-msg-eleve">{[d.eleveNom, d.classe, (contactDe(d.cle) || {}).precision].filter(Boolean).join(" • ")}</span>
                    <span className="mag-msg-haut">
                      <span className="mag-msg-extrait">{brouillons[d.cle] && d.cle !== ouverte ? "Brouillon : " + brouillons[d.cle] : <>{d.dernier.envoye && !d.dernier.supprime ? (d.dernier.lu ? <CheckCheck size={15} className="lu" aria-label="Lu" /> : <Check size={15} aria-label="Envoyé" />) : null}{apercu(d.dernier)}</>}</span>
                      {d.nonLus ? <span className="mag-msg-pastille">{d.nonLus}<span className="mag-visuellement-cache"> non lu{d.nonLus > 1 ? "s" : ""}</span></span> : null}
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
          </>}
        </section>
        <section className="mag-msg-droite" aria-label="Discussion ouverte">{droite}</section>
      </div>
      {confirmation.demande ? (
        <ConfirmModal titre={confirmation.demande.titre} message={confirmation.demande.message} danger={confirmation.demande.danger}
          texteConfirmer={confirmation.demande.texteConfirmer} onConfirmer={confirmation.confirmer} onAnnuler={confirmation.annuler} />
      ) : null}
    </>
  );
}
