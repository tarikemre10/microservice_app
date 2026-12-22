import type { Role } from "@/api/auth"

export const ROLE_LABELS: Record<Role, string> = {
  customer: "Müşteri",
  restaurant: "Restoran",
  courier: "Kurye",
}

/** Home page of each role; "/" redirects here. */
export const HOME_BY_ROLE: Record<Role, string> = {
  customer: "/restaurants",
  restaurant: "/kitchen",
  courier: "/courier",
}

export const homeFor = (role: Role) => HOME_BY_ROLE[role]

/** Is the page meant for this role? Otherwise the user is sent to their own home page. */
export const canVisit = (role: Role, allowed: readonly Role[]) =>
  allowed.includes(role)
