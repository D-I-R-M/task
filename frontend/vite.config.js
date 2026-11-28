import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, /api is proxied to the FastAPI server on :8000.
export default defineConfig({
  plugins: [react()],
  // Built files go to /static so they never clash with the app's /assets/:id route.
  build: { assetsDir: "static" },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
});
