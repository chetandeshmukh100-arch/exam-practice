import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  // PORT and API_PROXY are optional overrides (for example to point the screens at a demo backend).
  // allowedHosts: accept the private Tailscale address (https://<computer>.<tailnet>.ts.net).
  server: { allowedHosts: [".ts.net"], port: Number(process.env.PORT) || 5173, proxy: { "/api": process.env.API_PROXY || "http://localhost:8000" } },
  test: { environment: "node" },
});
