import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import LocalPage from "./local/LocalPage";
import "./styles/tokens.css";
import "./styles/app.css";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <LocalPage />
  </StrictMode>,
);
