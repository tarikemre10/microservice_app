import { createFileRoute, redirect } from "@tanstack/react-router"

import { currentUserQuery } from "@/hooks/useAuth"
import { homeFor } from "@/lib/roles"

// "/" bir sayfa değil: kullanıcı rolünün ana sayfasına gönderilir.
export const Route = createFileRoute("/_layout/")({
  beforeLoad: async ({ context }) => {
    const me = await context.queryClient.ensureQueryData(currentUserQuery)
    throw redirect({ to: homeFor(me.role) })
  },
})
