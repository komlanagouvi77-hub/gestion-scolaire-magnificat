// src/components/NomEleve.jsx
// L'API renvoie "NOM Prénom (MATRICULE)". Dans un tableau, on affiche le nom
// sur une ligne et le matricule en petit dessous, pour garder des lignes basses.
export default function NomEleve({ texte }) {
  const morceaux = String(texte || "").match(/^(.*?)\s*\(([^()]*)\)\s*$/);
  if (!morceaux) return <>{texte}</>;
  return (
    <span className="mag-nom-eleve">
      <span>{morceaux[1]}</span>
      <small>{morceaux[2]}</small>
    </span>
  );
}
