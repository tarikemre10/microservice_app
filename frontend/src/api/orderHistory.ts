import { api } from "./http"

export type StatusOut = { code: string; label: string }

export type OrderHistoryItem = {
  order_id: string
  restaurant_id: string | null
  restaurant_name: string | null
  line_items: {
    menu_item_id: string
    name: string
    price: string
    quantity: number
  }[]
  total: string | null
  delivery_address: string | null
  status: StatusOut
  courier: string | null
  ready_by: string | null
  rejection_reason: string | null
  decline_reason: string | null
  created_at: string | null
}

export type OrderHistoryDetail = OrderHistoryItem & {
  timeline: { type: string; at: string }[]
}

export const orderHistoryApi = {
  list: (limit = 20, offset = 0) =>
    api<OrderHistoryItem[]>(`/order-history?limit=${limit}&offset=${offset}`),
  get: (id: string) => api<OrderHistoryDetail>(`/order-history/${id}`),
}
