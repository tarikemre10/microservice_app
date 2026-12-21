import { api } from "./http"

// Para alanları API'den metin olarak gelir ("90.50"): kayan nokta hatası olmasın.
export type MenuItem = { id: string; name: string; price: string }

export type RestaurantSummary = {
  id: string
  name: string
  address: string
  minimum_order_amount: string
}

export type RestaurantDetail = RestaurantSummary & { menu: MenuItem[] }

export const restaurantsApi = {
  list: () => api<RestaurantSummary[]>("/restaurants"),
  get: (id: string) => api<RestaurantDetail>(`/restaurants/${id}`),
}
