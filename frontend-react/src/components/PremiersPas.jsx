// src/components/PremiersPas.jsx
// Ordre de mise en place d'une nouvelle ecole, affiche tant qu'aucun eleve n'est inscrit.
const ETAPES = [
  ["parametres", "Paramètres", "Vérifiez le nom, l'adresse, le logo et l'année scolaire."],
  ["matieres-gestion", "Matières", "Créez les matières et leurs coefficients."],
  ["classes-gestion", "Classes", "Créez les classes de l'année."],
  ["enseignants-gestion", "Enseignants", "Créez les comptes, puis cochez matières et classes."],
  ["import", "Import élèves", "Importez la liste des élèves depuis Excel (format CSV)."],
  ["situation-financiere", "Situation financière", "Définissez les frais de scolarité par classe."],
  ["parents-gestion", "Parents", "Créez les comptes parents et rattachez leurs enfants."],
];

export default function PremiersPas() {
  return (
    <section className="mag-card" aria-labelledby="premiers-pas" style={{ padding: "1.25rem", marginBottom: "1.2rem" }}>
      <h2 id="premiers-pas" style={{ fontSize: "1rem", fontWeight: 700, margin: "0 0 0.25rem" }}>Mise en place de l'école</h2>
      <p style={{ fontSize: "0.85rem", color: "var(--ink-600)", margin: "0 0 0.9rem" }}>
        Suivez ces étapes dans l'ordre. Ce guide disparaît dès que le premier élève est inscrit.
      </p>
      <ol style={{ listStyle: "none", margin: 0, padding: 0, display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(230px, 1fr))", gap: "0.7rem" }}>
        {ETAPES.map(function (etape, i) {
          return (
            <li key={etape[0]} style={{ fontSize: "0.85rem", lineHeight: 1.45 }}>
              <a href={"#/" + etape[0]} style={{ fontWeight: 600, color: "inherit" }}>{i + 1}. {etape[1]}</a>
              <div style={{ color: "var(--ink-600)" }}>{etape[2]}</div>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
