import { api } from "./http"

// Money fields come from the API as strings ("90.50") to avoid floating point errors.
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

/** Restaurant owner endpoints. `mine` returns 404 when the user has no restaurant yet. */
export const myRestaurantApi = {
  get: () => api<RestaurantDetail>("/restaurants/mine"),
  create: (body: RestaurantCreate) =>
    api<RestaurantDetail>("/restaurants", { body }),
  // Replaces the whole menu: items with an id are updated, without an id added, missing ones
  // deleted.
  reviseMenu: (id: string, menu: MenuItemIn[]) =>
    api<RestaurantDetail>(`/restaurants/${id}/menu`, {
      method: "PUT",
      body: { menu },
    }),
}
