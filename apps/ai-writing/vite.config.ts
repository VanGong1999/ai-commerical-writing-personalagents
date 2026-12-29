import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
import { defineConfig, loadEnv } from "vite";
import { localUiGuard } from "../../scripts/dev/local-ui-guard.mjs";

const localToken = process.env.LOCAL_API_TOKEN || loadEnv("development", fileURLToPath(new URL("../..", import.meta.url)), "LOCAL_API_").LOCAL_API_TOKEN;

export default defineConfig({
  plugins: [localUiGuard(), react()],
  build: {
    rollupOptions: {
      // Keep CommonJS interop helpers with Rollup's dependency graph. Grouping
      // by package substrings put React and its export object in a cycle.
      onwarn(warning, warn) {
        if (warning.code === "CIRCULAR_CHUNK") throw new Error(warning.message);
        warn(warning);
      },
    },
  },
  resolve: {
    alias: {
      "@": fileURLToPath(new URL("./src", import.meta.url)),
    },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    fs: {
      allow: [fileURLToPath(new URL("../..", import.meta.url))],
    },
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        headers: localToken ? { "X-XZM-Local-Token": localToken } : {},
      },
    },
  },
  preview: { host: "127.0.0.1" },
});
