import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Built for /clinical/ (it is served under the patient portal's site when hosted);
// the dev server stays at the root of port 5174. The API runs on 8010 in development.
export default defineConfig(({ command }) => ({
  base: command === "build" ? "/clinical/" : "/",
  plugins: [react()],
  server: {
    port: 5174,
    strictPort: true,
    proxy: { "/api": process.env.MSP_API_URL ?? "http://127.0.0.1:8010" },
  },
}));
