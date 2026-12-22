import { api } from "./http"

export type OrderState =
  "APPROVAL_PENDING" | "APPROVED" | "REJECTED" | "CANCEL_PENDING" | "CANCELLED"

export type OrderCreate = {
  restaurant_id: string
  line_items: { menu_item_id: string; quantity: number }[]
  delivery_address: string
  card_number: string
}

export type OrderOut = {
  id: string
  state: OrderState
  restaurant_id: string
  restaurant_name: string
  line_items: {
    menu_item_id: string
    name: string
    price: string
    quantity: number
  }[]
  total: string
  delivery_address: string
  card_last4: string
  rejection_reason: string | null
  cancel_rejection_reason: string | null
  decline_reason: string | null
}

export const ordersApi = {
  /**
   * `idempotencyKey` is generated once per cart: a double click or a retry after a network error
   * does not create a second order; the server returns the first one.
   */
  create: (body: OrderCreate, idempotencyKey: string) =>
    api<OrderOut>("/orders", {
      body,
      headers: { "Idempotency-Key": idempotencyKey },
    }),
  get: (id: string) => api<OrderOut>(`/orders/${id}`),
  cancel: (id: string) =>
    api<OrderOut>(`/orders/${id}/cancel`, { method: "POST" }),
}
