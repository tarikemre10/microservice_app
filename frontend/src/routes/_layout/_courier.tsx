import { createFileRoute, Outlet } from "@tanstack/react-router"

import { requireRole } from "@/lib/guards"

// Shared guard for courier pages (pathless layout route).
export const Route = createFileRoute("/_layout/_courier")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["courier"]),
  component: Outlet,
})
