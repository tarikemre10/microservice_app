import { createFileRoute, Outlet } from "@tanstack/react-router"

import { requireRole } from "@/lib/guards"

// Restoran sayfalarının ortak koruması (yolu olmayan düzen rotası).
export const Route = createFileRoute("/_layout/_restaurant")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["restaurant"]),
  component: Outlet,
})
