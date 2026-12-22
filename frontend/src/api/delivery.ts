import { api } from "./http"

export type DeliveryState =
  "WAITING_FOR_COURIER" | "COURIER_ASSIGNED" | "PICKED_UP" | "DELIVERED"

export type DeliveryOut = {
  id: string
  order_id: string
  state: DeliveryState
  restaurant_name: string | null
  pickup_address: string | null
  delivery_address: string | null
  ready_by: string | null
  ready_for_pickup: boolean
  assigned_at: string | null
  picked_up_at: string | null
  delivered_at: string | null
}

export type CourierOut = {
  id: string
  name: string
  available: boolean
  current_delivery: DeliveryOut | null
}

export const deliveryApi = {
  me: () => api<CourierOut>("/delivery/couriers/me"),
  setAvailability: (available: boolean) =>
    api<CourierOut>("/delivery/couriers/me/availability", {
      method: "PUT",
      body: { available },
    }),
  mine: () => api<DeliveryOut[]>("/delivery/deliveries/mine"),
  pickup: (id: string) =>
    api<DeliveryOut>(`/delivery/deliveries/${id}/pickup`, { method: "POST" }),
  release: (id: string) =>
    api<CourierOut>(`/delivery/deliveries/${id}/release`, { method: "POST" }),
  deliver: (id: string) =>
    api<DeliveryOut>(`/delivery/deliveries/${id}/deliver`, { method: "POST" }),
}
