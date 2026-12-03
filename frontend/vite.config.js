import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In development the dashboard runs on :5173 and forwards /api calls to the FastAPI backend.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:8000" } },
  // One page with one charting library: Recharts makes the bundle about 200 KB gzipped,
  // which is fine here, so raise the warning threshold rather than split the code.
  build: { chunkSizeWarningLimit: 800 },
});
