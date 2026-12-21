import type { Role } from "@/api/auth"

export const ROLE_LABELS: Record<Role, string> = {
  customer: "Müşteri",
  restaurant: "Restoran",
  courier: "Kurye",
}

/** Her rolün ana sayfası. "/" açılınca kullanıcı buraya yönlendirilir. */
export const HOME_BY_ROLE: Record<Role, string> = {
  customer: "/restaurants",
  restaurant: "/kitchen",
  courier: "/courier",
}

export const homeFor = (role: Role) => HOME_BY_ROLE[role]

/** Sayfa bu rol için mi? Değilse kullanıcı kendi ana sayfasına gönderilir. */
export const canVisit = (role: Role, allowed: readonly Role[]) =>
  allowed.includes(role)
