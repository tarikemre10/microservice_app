import type { QueryClient } from "@tanstack/react-query"
import { redirect } from "@tanstack/react-router"

import type { Role } from "@/api/auth"
import { currentUserQuery } from "@/hooks/useAuth"
import { canVisit, homeFor } from "./roles"

/** Rota korumaları (`beforeLoad`): kullanıcı rolü sayfaya uymuyorsa kendi ana sayfasına. */
export async function requireRole(
  queryClient: QueryClient,
  roles: readonly Role[],
) {
  const me = await queryClient.ensureQueryData(currentUserQuery)
  if (!canVisit(me.role, roles)) throw redirect({ to: homeFor(me.role) })
  return me
}
