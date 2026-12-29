// src/periodes.js
// Regles communes a toutes les pages qui proposent une periode.
// L'administration ouvre un trimestre dans les parametres de l'ecole.
import { traduireTexte } from "./localisation.js";

export const TRIMESTRES = [
  { valeur: "1", label: "1er trimestre" },
  { valeur: "2", label: "2e trimestre" },
  { valeur: "3", label: "3e trimestre" },
];

export function trimestreFerme(parametres, valeur) {
  return !!(parametres && parametres["notes_verrouillees_t" + valeur]);
}

export function trimestresOuverts(parametres) {
  return TRIMESTRES.filter(function (t) { return !trimestreFerme(parametres, t.valeur); });
}

// Trimestres deja commences : ceux qui suivent le dernier trimestre ouvert
// sont caches. Si tout est ferme, on ne peut pas trancher : tous restent visibles.
export function trimestresCommences(parametres) {
  const ouverts = trimestresOuverts(parametres);
  if (ouverts.length === 0) return TRIMESTRES;
  const dernier = Number(ouverts[ouverts.length - 1].valeur);
  return TRIMESTRES.filter(function (t) { return Number(t.valeur) <= dernier; });
}

export function trimestreCourant(parametres) {
  const ouverts = trimestresOuverts(parametres);
  return ouverts.length > 0 ? ouverts[0].valeur : "1";
}

export function libelleTrimestre(parametres, t) {
  return traduireTexte(t.label) + (trimestreFerme(parametres, t.valeur) ? " (" + traduireTexte("fermé") + ")" : "");
}
