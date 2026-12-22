import { createFileRoute, Outlet } from "@tanstack/react-router"

import { requireRole } from "@/lib/guards"

// Shared guard for customer pages (pathless layout route).
export const Route = createFileRoute("/_layout/_customer")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["customer"]),
  component: Outlet,
})
