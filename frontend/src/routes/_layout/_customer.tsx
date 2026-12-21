import { createFileRoute, Outlet } from "@tanstack/react-router"

import { requireRole } from "@/lib/guards"

// Müşteri sayfalarının ortak koruması (yolu olmayan düzen rotası).
export const Route = createFileRoute("/_layout/_customer")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["customer"]),
  component: Outlet,
})
