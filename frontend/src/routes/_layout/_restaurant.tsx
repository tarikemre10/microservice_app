import { createFileRoute, Outlet } from "@tanstack/react-router"

import { requireRole } from "@/lib/guards"

// Shared guard for restaurant pages (pathless layout route).
export const Route = createFileRoute("/_layout/_restaurant")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["restaurant"]),
  component: Outlet,
})
