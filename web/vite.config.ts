import { defineConfig } from "vite";

export default defineConfig({
  server: {
    port: 5173,
    proxy: {
      // En dev, l'API FastAPI tourne sur le port 8000.
      "/api": "http://127.0.0.1:8000",
    },
  },
  build: {
    target: "es2022",
  },
});
