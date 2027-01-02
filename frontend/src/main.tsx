import { StrictMode, useCallback, useState } from "react";
import { createRoot } from "react-dom/client";
import App from "./App.tsx";
import { Cursor } from "./components/Cursor.tsx";
import { Opening } from "./components/Opening.tsx";
import { calm } from "./hooks/useTween.ts";
import "./index.css";

/** The opening plays when someone arrives at the front page, never in front of a shared plan. */
function Root() {
  const [scene, setScene] = useState<"playing" | "leaving" | "over">(() => (location.hash.length > 1 || calm() ? "over" : "playing"));
  const leave = useCallback(() => setScene((s) => (s === "playing" ? "leaving" : s)), []);
  const done = useCallback(() => setScene("over"), []);
  return (
    <>
      {scene !== "over" && <Opening leaving={scene === "leaving"} onLeave={leave} onDone={done} />}
      {scene !== "playing" && <App />}
    </>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Root />
    <Cursor />
  </StrictMode>
);
