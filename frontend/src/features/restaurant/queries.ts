import { myRestaurantApi } from "@/api/restaurants"

/** Restoran sahibinin restoranı; 404 "henüz yok" demek, tekrar denenmez. */
export const myRestaurantQuery = {
  queryKey: ["my-restaurant"],
  queryFn: myRestaurantApi.get,
  retry: false,
}
