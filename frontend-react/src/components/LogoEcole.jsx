// src/components/LogoEcole.jsx
// Logo de l'école ; si l'image importée est absente ou introuvable sur le
// serveur, on affiche le logo par défaut plutôt qu'une image cassée.
import { useState, useEffect } from "react";

export default function LogoEcole({ url, nom, marge = "4px" }) {
  const [enErreur, setEnErreur] = useState(false);
  useEffect(function () { setEnErreur(false); }, [url]);
  const importe = !!url && !enErreur;
  return (
    <img
      src={importe ? url : import.meta.env.BASE_URL + "logo-ecole-defaut.png"}
      alt={nom || "Logo de l'école"}
      onError={function () { if (importe) setEnErreur(true); }}
      style={{ width: "100%", height: "100%", objectFit: importe ? "cover" : "contain", padding: importe ? 0 : marge }}
    />
  );
}
