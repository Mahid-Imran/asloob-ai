import React from "react";
import { createRoot } from "react-dom/client";
import { HashRouter } from "react-router-dom";
import { AuthProvider } from "./context/AuthContext";
import App, { AppErrorBoundary } from "./App";
import "./styles.css";
import "./theme.css";

// Existing verification emails and bookmarked reports used #page rather than #/page.
if (window.location.hash && !window.location.hash.startsWith("#/")) {
  window.history.replaceState(
    null,
    "",
    `${window.location.pathname}${window.location.search}#/${window.location.hash.slice(1)}`,
  );
}
createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <AppErrorBoundary>
      <HashRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </HashRouter>
    </AppErrorBoundary>
  </React.StrictMode>,
);
