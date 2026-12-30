// Nombre de messages non lus. Un seul suivi pour toute l'application : il alimente la
// pastille du menu et prévient la page Messagerie quand quelque chose a changé.
import { useEffect, useState } from "react";
import { obtenirEtatMessagerie } from "./api.js";

export const EVENEMENT_ETAT_MESSAGERIE = "mag:etat-messagerie";
const EVENEMENT_DEMANDE = "mag:demande-etat-messagerie";

export function demanderEtatMessagerie() {
  window.dispatchEvent(new Event(EVENEMENT_DEMANDE));
}

export function useMessagesNonLus(token, role, surLaPage) {
  const [nonLus, setNonLus] = useState(0);
  useEffect(function () {
    if (!token || (role !== "enseignant" && role !== "parent")) { setNonLus(0); return undefined; }
    let actif = true;
    const verifier = function () {
      if (document.hidden) return; // onglet en arrière-plan : aucune demande
      obtenirEtatMessagerie(token).then(function (etat) {
        if (!actif) return;
        setNonLus(etat.non_lus);
        window.dispatchEvent(new CustomEvent(EVENEMENT_ETAT_MESSAGERIE, { detail: etat }));
      }).catch(function () {});
    };
    verifier();
    const minuterie = setInterval(verifier, surLaPage ? 15000 : 60000);
    window.addEventListener(EVENEMENT_DEMANDE, verifier);
    document.addEventListener("visibilitychange", verifier);
    return function () {
      actif = false;
      clearInterval(minuterie);
      window.removeEventListener(EVENEMENT_DEMANDE, verifier);
      document.removeEventListener("visibilitychange", verifier);
    };
  }, [token, role, surLaPage]);
  // Nombre dans l'onglet du navigateur, visible depuis un autre site.
  useEffect(function () {
    document.title = (nonLus ? "(" + nonLus + ") " : "") + document.title.replace(/^\(\d+\) /, "");
  }, [nonLus]);
  return nonLus;
}
