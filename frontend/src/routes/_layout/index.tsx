import { createFileRoute, redirect } from "@tanstack/react-router"

import { currentUserQuery } from "@/hooks/useAuth"
import { homeFor } from "@/lib/roles"

// "/" is not a page: the user is sent to their role's home page.
export const Route = createFileRoute("/_layout/")({
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(currentUserQuery)
    throw redirect({ to: homeFor(me.role) })
  },
})
