// src/api.js
// Petite couche d'acces a l'API REST Django. Le vrai jeton est dans un cookie
// protege que JavaScript ne peut pas lire ; ici, on ne garde que la marque
// "cookie", qui dit au serveur de l'utiliser (voir config/jeton.py).
// NB: ce fichier evite volontairement les templates litteraux (backticks)
// et utilise la concatenation de chaines (+), pour eviter tout probleme
// de copier-coller ou les backticks pourraient etre corrompus.
import { traduireTexte } from "./localisation.js";
import { telechargerFichierProtege, recupererBlobProtege } from "./telecharger.js";

const API_BASE = "/api";
const CLE_TOKEN = "magnificat_token";
const CLE_UTILISATEUR = "magnificat_utilisateur";
const CLE_ROLE = "magnificat_role";

export function obtenirTokenStocke() {
  // Un jeton en clair laisse par une ancienne version est efface.
  if (localStorage.getItem(CLE_TOKEN) !== "cookie") {
    localStorage.removeItem(CLE_TOKEN);
    return null;
  }
  return "cookie";
}

export function obtenirUtilisateurStocke() {
  return localStorage.getItem(CLE_UTILISATEUR);
}

export function obtenirRoleStocke() {
  return localStorage.getItem(CLE_ROLE);
}

export function enregistrerSession(token, utilisateur, role) {
  localStorage.setItem(CLE_TOKEN, token);
  localStorage.setItem(CLE_UTILISATEUR, utilisateur);
  if (role) localStorage.setItem(CLE_ROLE, role);
}

export function effacerSession() {
  localStorage.removeItem(CLE_TOKEN);
  localStorage.removeItem(CLE_UTILISATEUR);
  localStorage.removeItem(CLE_ROLE);
}

// Le serveur refuse le jeton : on vide la session ET on previent App.jsx,
// qui affiche l'ecran de connexion avec une explication (sinon l'utilisateur
// restait bloque devant une page en erreur).
export const EVENEMENT_SESSION_EXPIREE = "magnificat:session-expiree";
function sessionExpiree() {
  effacerSession();
  window.dispatchEvent(new Event(EVENEMENT_SESSION_EXPIREE));
  return new Error("Session expirée, merci de vous reconnecter.");
}

// Extrait un message d'erreur lisible depuis une reponse d'erreur DRF, qui
// peut prendre plusieurs formes : {"detail": "..."} (erreurs generiques,
// PermissionDenied...) ou {"champ": ["message1", "message2"]} (erreurs de
// validation par champ, ex: notre validateur de taille d'image). Sans ca,
// une erreur de validation par champ affichait juste le message de repli
// generique, jamais la vraie raison du refus.
function extraireMessageErreur(corps, repli) {
  if (!corps || typeof corps !== "object") return traduireTexte(repli);
  if (typeof corps.detail === "string") return traduireTexte(corps.detail);
  const messages = Object.values(corps).flat().filter(function (v) { return typeof v === "string"; });
  return traduireTexte(messages.length ? messages.join(" ") : repli);
}

export async function connecter(utilisateur, motDePasse) {
  const corps = "username=" + encodeURIComponent(utilisateur) + "&password=" + encodeURIComponent(motDePasse);
  let resp;
  try {
    resp = await fetch(API_BASE + "/token/", {
      method: "POST",
      headers: { "Content-Type": "application/x-www-form-urlencoded", "X-Session": "cookie" },
      body: corps,
    });
  } catch (errReseau) {
    throw new Error(
      traduireTexte("Serveur momentanément inaccessible. Vérifiez votre connexion puis réessayez dans un instant.")
    );
  }
  if (!resp.ok) {
    let messageErreur = traduireTexte("Identifiants incorrects.");
    let donnees = null;
    try {
      donnees = await resp.json();
      if (donnees && donnees.detail) {
        messageErreur = donnees.detail;
      } else if (donnees && Array.isArray(donnees.non_field_errors) && donnees.non_field_errors[0]) {
        messageErreur = donnees.non_field_errors[0];
      }
    } catch {
      // Ignorer si la réponse n'est pas du JSON
    }
    const err = new Error(messageErreur);
    err.status = resp.status;
    err.data = donnees;
    err.retry_after = donnees ? (donnees.retry_after || donnees.temps_restant) : null;
    err.tentatives_restantes = donnees ? donnees.tentatives_restantes : null;
    throw err;
  }
  const donnees = await resp.json();
  return donnees.token;
}

// Annule le jeton sur le serveur. Hors connexion, il expire tout seul.
export function fermerSessionServeur(token) {
  return fetch(API_BASE + "/deconnexion/", {
    method: "POST",
    headers: { Authorization: "Token " + token },
    keepalive: true,
  }).catch(function () {});
}

async function requeteBrute(url, token, options) {
  options = options || {};
  const estFormData = options.body instanceof FormData;
  const entetes = Object.assign(
    { Authorization: "Token " + token },
    options.body && !estFormData ? { "Content-Type": "application/json" } : {},
    options.headers || {}
  );
  let resp;
  try {
    resp = await fetch(url, Object.assign({}, options, { headers: entetes }));
  } catch (errReseau) {
    // Une simple lecture peut etre retentee sans risque apres une coupure breve ;
    // une ecriture, jamais (elle pourrait etre enregistree deux fois).
    if ((!options.method || options.method === "GET") && !options.dejaRetente) {
      await new Promise(function (suite) { setTimeout(suite, 800); });
      return requeteBrute(url, token, Object.assign({}, options, { dejaRetente: true }));
    }
    throw new Error(
      traduireTexte("Erreur réseau : impossible de joindre le serveur. Vérifiez votre connexion.")
    );
  }

  if (resp.status === 401) throw sessionExpiree();
  if (!resp.ok) {
    let corps = null;
    try { corps = await resp.json(); } catch (erreurParsing) { corps = null; }
    throw new Error(extraireMessageErreur(corps, "Erreur API (" + resp.status + ")."));
  }
  if (resp.status === 204) return null;
  return resp.json();
}

async function requete(chemin, token, options) {
  return requeteBrute(API_BASE + "/" + chemin, token, options);
}

// Recupere TOUTES les pages d'une ressource paginee par l'API, 500 lignes par
// appel. "filtres" (ex: { eleve: 3 }) laisse le serveur faire le tri. Sans ce parcours des pages suivantes ("next"), toute
// classe dont les eleves ne figurent pas parmi les 20 premiers enregistres
// en base apparaissait a tort comme vide dans l'interface.
export async function lister(ressource, token, filtres) {
  const params = new URLSearchParams(Object.assign({ page_size: 500 }, filtres || {}));
  let json = await requete(ressource + "/?" + params.toString(), token);
  if (Array.isArray(json)) return json;
  let tous = (json.results || []).slice();
  let suivant = json.next;
  while (suivant) {
    // Chemin relatif : l'adresse absolue renvoyee par le serveur peut etre en
    // http derriere un proxy, et serait alors bloquee par le navigateur.
    const adresse = new URL(suivant, window.location.href);
    json = await requeteBrute(adresse.pathname + adresse.search, token);
    tous = tous.concat(json.results || []);
    suivant = json.next;
  }
  return tous;
}

export function obtenir(ressource, id, token) {
  return requete(ressource + "/" + id + "/", token);
}

export function creer(ressource, token, donnees) {
  const estFormData = donnees instanceof FormData;
  return requete(ressource + "/", token, {
    method: "POST",
    body: estFormData ? donnees : JSON.stringify(donnees),
  });
}

export function changerMotDePasse(token, ancien, nouveau) {
  return requete("mot-de-passe/", token, {
    method: "POST",
    body: JSON.stringify({ ancien: ancien, nouveau: nouveau }),
  });
}

export function modifierMonEmail(token, email, motDePasse) {
  return requete("mon-email/", token, {
    method: "PUT",
    body: JSON.stringify({ email: email, mot_de_passe: motDePasse }),
  });
}

async function envoyerSansConnexion(chemin, donnees) {
  let resp;
  try {
    resp = await fetch(API_BASE + "/" + chemin, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(donnees),
    });
  } catch (errReseau) {
    throw new Error("Erreur réseau : impossible de joindre le serveur. Vérifiez votre connexion.");
  }
  const corps = await resp.json().catch(function () { return null; });
  if (!resp.ok) throw new Error(extraireMessageErreur(corps, "Erreur du serveur. Réessayez dans un instant."));
  return corps;
}

export function demanderNouveauMotDePasse(identifiant) {
  return envoyerSansConnexion("mot-de-passe-oublie/", { identifiant: identifiant });
}

export function choisirNouveauMotDePasse(uid, jeton, nouveau) {
  return envoyerSansConnexion("nouveau-mot-de-passe/", { uid: uid, jeton: jeton, nouveau: nouveau });
}

export function telechargerSauvegarde(token) {
  const jour = new Date().toLocaleDateString("fr-CA");
  return telechargerFichierProtege(API_BASE + "/sauvegarde/", token, "magnificat_" + jour + ".json.gz");
}
export function recupererProfil(token) {
  return requete("whoami/", token);
}
// Nom complet renvoye par whoami/ si renseigne (prenom+nom Django), sinon
// on retombe sur le nom d'utilisateur saisi a la connexion.
export function nomAffichage(profil, repli) {
  return (profil && profil.full_name && profil.full_name.trim()) ? profil.full_name.trim() : repli;
}
export async function obtenirIdentitePublique() {
  // Pas de token ici : appelee AVANT connexion, depuis l'ecran de login.
  const resp = await fetch(API_BASE + "/identite-publique/");
  if (!resp.ok) return { nom_ecole: null, logo: null };
  return resp.json();
}
export function obtenirParametres(token) {
  return requete("parametres/", token);
}
export function modifierParametres(token, donnees) {
  return requete("parametres/", token, {
    method: "PUT",
    body: JSON.stringify(donnees),
  });
}

export async function modifierParametresAvecLogo(token, donneesFormulaire) {
  const resp = await fetch(API_BASE + "/parametres/", {
    method: "PUT",
    headers: { Authorization: "Token " + token },
    body: donneesFormulaire,
  });
  if (resp.status === 401) throw sessionExpiree();
  const donnees = await resp.json();
  if (!resp.ok) {
    throw new Error(extraireMessageErreur(donnees, "Erreur lors de l'enregistrement."));
  }
  return donnees;
}
export function obtenirSuiviSaisie(token, trimestre) {
  return requete("suivi-saisie/?trimestre=" + trimestre, token);
} 
export async function importerElevesCsv(token, fichier) {
  const donneesFormulaire = new FormData();
  donneesFormulaire.append("fichier", fichier);

  const resp = await fetch(API_BASE + "/eleves/importer-csv/", {
    method: "POST",
    headers: { Authorization: "Token " + token },
    body: donneesFormulaire,
  });

  if (resp.status === 401) throw sessionExpiree();
  const donnees = await resp.json();
  if (!resp.ok) {
    throw new Error(extraireMessageErreur(donnees, "Erreur lors de l'import."));
  }
  return donnees;
}
export function modifier(ressource, id, token, donnees) {
  const estFormData = donnees instanceof FormData;
  return requete(ressource + "/" + id + "/", token, {
    method: "PATCH",
    body: estFormData ? donnees : JSON.stringify(donnees),
  });
}

export function supprimer(ressource, id, token) {
  return requete(ressource + "/" + id + "/", token, {
    method: "DELETE",
  });
}
export function genererBulletin(token, eleveId, trimestre) {
  return requete("bulletins/generer/", token, {
    method: "POST",
    body: JSON.stringify({ eleve: eleveId, trimestre: trimestre }),
  });
}
export function genererBulletinsLot(token, eleveIds, trimestre) {
  return requete("bulletins/generer-lot/", token, {
    method: "POST",
    body: JSON.stringify({ eleves: eleveIds, trimestre: trimestre }),
  });
}
export async function soumettreDemandeAcces(donnees) {
  const resp = await fetch(API_BASE + "/demandes-acces/", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(donnees),
  });
  let contenu = {};
  try {
    contenu = await resp.json();
  } catch (e) {
    contenu = { detail: "Erreur du serveur (HTTP " + resp.status + "). Veuillez réessayer dans quelques instants." };
  }
  if (!resp.ok) {
    const err = new Error(extraireMessageErreur(contenu, "Erreur lors de l'envoi de la demande."));
    err.detailsChamps = contenu;
    throw err;
  }
  return contenu;
}

export async function listerDemandesAcces(token, statut = "tous") {
  return lister("demandes-acces", token, statut ? { statut: statut } : {});
}

export function approuverDemandeAcces(token, id) {
  return requete("demandes-acces/" + id + "/approuver/", token, { method: "POST" });
}

export function refuserDemandeAcces(token, id, motif) {
  return requete("demandes-acces/" + id + "/refuser/", token, {
    method: "POST",
    body: JSON.stringify({ motif_refus: motif || "" }),
  });
}
export function obtenirContactsMessagerie(token) {
  return requete("messagerie/contacts/", token);
}

export function obtenirEtatMessagerie(token) {
  return requete("messagerie/etat/", token);
}

export function marquerDiscussionLue(token, personne, eleve) {
  return requete("messagerie/lue/", token, {
    method: "POST",
    body: JSON.stringify({ personne: personne, eleve: eleve }),
  });
}

export function approuverConge(token, id) {
  return requete("conges/" + id + "/approuver/", token, { method: "POST" });
}

export function refuserConge(token, id) {
  return requete("conges/" + id + "/refuser/", token, { method: "POST" });
}

export function obtenirSituationFinanciere(token, classeId) {
  return requete("paiements/situation/" + classeId + "/", token);
}

export function obtenirStatistiquesGlobales(token) {
  return requete("statistiques/globales/", token);
}

export function telechargerRecuPaiementPdf(paiementId, token, nomFichier) {
  const nom = nomFichier || ("recu_paiement_" + paiementId + ".pdf");
  return telechargerFichierProtege(API_BASE + "/paiements/" + paiementId + "/recu-pdf/", token, nom);
}

export function obtenirRecuPaiementPdfBlob(paiementId, token) {
  return recupererBlobProtege(API_BASE + "/paiements/" + paiementId + "/recu-pdf/", token);
}

export function telechargerClasseCsv(classeId, token, nomClasse) {
  const nom = "eleves_" + (nomClasse || classeId).toString().replace(/\s+/g, "_") + ".csv";
  return telechargerFichierProtege(API_BASE + "/classes/" + classeId + "/exporter-csv/", token, nom);
}

export function initierMobileMoney(token, donnees) {
  return requete("paiements/mobile-money/initier/", token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(donnees),
  });
}

export function validerMobileMoney(token, donnees) {
  return requete("paiements/mobile-money/valider/", token, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(donnees),
  });
}
