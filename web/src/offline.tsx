import React from "react";
import { createRoot } from "react-dom/client";
import { BloodCounts, type Replay } from "./BloodCounts";
import "./style.css";

const data = document.getElementById("episode-replay")!;
const replay: Replay = JSON.parse(data.textContent!);
createRoot(document.getElementById("root")!).render(
  <main>
    <header>
      <h1>canscan-all</h1>
      <p>Fictional blood report demonstration</p>
    </header>
    <BloodCounts replay={replay} />
    <footer>
      A missing review note leaves the actual review status uncertain. This
      exercise uses invented records. Its measurements do not establish a
      diagnosis.
    </footer>
  </main>,
);
