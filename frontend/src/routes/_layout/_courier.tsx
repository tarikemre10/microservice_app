import { createFileRoute, Outlet } from "@tanstack/react-router"

import { requireRole } from "@/lib/guards"

// Kurye sayfalarının ortak koruması (yolu olmayan düzen rotası).
export const Route = createFileRoute("/_layout/_courier")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["courier"]),
  component: Outlet,
})
