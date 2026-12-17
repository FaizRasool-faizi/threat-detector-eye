import { defineConfig, loadEnv } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "PERIMETER_");
  const target = env.PERIMETER_API_ORIGIN ?? "http://127.0.0.1:" + (env.PERIMETER_API_PORT ?? "8001");
  const proxy = { "/api": { target, ws: true }, "/outputs": { target } };
  return {
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy,
  },
  preview: { host: "127.0.0.1", proxy },
  };
});
