import { defineConfig } from "vite";

export default defineConfig({
  define: { "process.env.NODE_ENV": JSON.stringify("production") },
  build: {
    outDir: "dist-replay",
    lib: {
      entry: "src/offline.tsx",
      name: "CanScanReplay",
      formats: ["iife"],
      fileName: () => "replay.js",
      cssFileName: "replay",
    },
    license: { fileName: "third-party-notices.md" },
  },
});
