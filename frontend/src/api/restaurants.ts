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

export type MenuItemIn = { id?: string; name: string; price: string }

export type RestaurantCreate = {
  name: string
  address: string
  minimum_order_amount: string
  menu: MenuItemIn[]
}

/** Restoran sahibinin uçları. `mine` 404 dönerse kullanıcının henüz restoranı yoktur. */
export const myRestaurantApi = {
  get: () => api<RestaurantDetail>("/restaurants/mine"),
  create: (body: RestaurantCreate) =>
    api<RestaurantDetail>("/restaurants", { body }),
  // Menü tamamen değiştirilir: id'li ürün güncellenir, id'siz eklenir, listede olmayan silinir.
  reviseMenu: (id: string, menu: MenuItemIn[]) =>
    api<RestaurantDetail>(`/restaurants/${id}/menu`, {
      method: "PUT",
      body: { menu },
    }),
}
