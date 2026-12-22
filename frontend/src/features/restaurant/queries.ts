import { myRestaurantApi } from "@/api/restaurants"

/** The owner's restaurant; 404 means "not created yet" and is not retried. */
export const myRestaurantQuery = {
  queryKey: ["my-restaurant"],
  queryFn: myRestaurantApi.get,
  retry: false,
}
