import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En producción la API sirve el build desde el mismo origen; el proxy es solo
// para desarrollo local. API_PROXY_TARGET permite apuntar a una API de desarrollo
// en otro puerto en vez de a la de producción (8000).
const apiTarget = process.env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";
const apiPaths = [
  "/health",
  "/import",
  "/categories",
  "/transactions",
  "/review",
  "/rules",
  "/home",
  "/persons",
  "/person-entries",
  "/history",
  "/accounts",
  "/bulk-changes",
  "/banks",
  "/eb",
];

export default defineConfig({
  plugins: [react()],
  server: {
    // Para probar en el móvil por `tailscale serve`, que llega con el nombre del tailnet
    allowedHosts: [".ts.net"],
    proxy: Object.fromEntries(
      apiPaths.map((p) => [p, { target: apiTarget, changeOrigin: true }]),
    ),
  },
});
