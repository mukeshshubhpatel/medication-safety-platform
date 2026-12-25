import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The API runs on 8010 in development (8000 is left free for other projects).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: { "/api": process.env.MSP_API_URL ?? "http://127.0.0.1:8010" },
  },
});
