// src/main.jsx
import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App.jsx";
import ErrorBoundary from "./components/ErrorBoundary.jsx";
import "./localisation.js";
import "./style.css";

ReactDOM.createRoot(document.getElementById("racine-react")).render(
  <React.StrictMode>
    <ErrorBoundary>
      <App />
    </ErrorBoundary>
  </React.StrictMode>
);

// Service worker sous /app/ : sa portee couvre les pages reellement visitees
// (voir servir_service_worker dans config/urls.py). Enregistre ici et non dans
// index.html, car la politique de securite interdit les scripts dans la page.
if ("serviceWorker" in navigator && window.location.pathname.indexOf("/app/") === 0) {
  window.addEventListener("load", function () {
    navigator.serviceWorker.register("/app/sw.js", { scope: "/app/" }).catch(function () {});
  });
}
