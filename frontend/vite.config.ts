import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import { tanstackRouter } from "@tanstack/router-plugin/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vitest/config"

// Geliştirmede API istekleri gateway'e (Traefik) gider: aynı origin, CORS gerekmez.
const gateway = process.env.GATEWAY_URL ?? "http://localhost:8085"

export default defineConfig({
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  plugins: [
    tanstackRouter({
      target: "react",
      autoCodeSplitting: true,
    }),
    react(),
    tailwindcss(),
  ],
  server: {
    proxy: { "/api": gateway },
  },
  test: {
    include: ["src/**/*.test.ts"],
  },
})
