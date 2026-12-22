import { api } from "./http"

export type TicketState =
  | "AWAITING_ACCEPTANCE"
  | "ACCEPTED"
  | "PREPARING"
  | "READY_FOR_PICKUP"
  | "PICKED_UP"
  | "CANCEL_PENDING"
  | "CANCELLED"
  | "DECLINED"

export type DeclineReason = "OUT_OF_STOCK" | "TOO_BUSY" | "CLOSING" | "OTHER"

export type TicketOut = {
  id: string
  order_id: string
  restaurant_id: string
  state: TicketState
  ready_by: string | null
  accepted_at: string | null
  decline_reason: DeclineReason | null
  line_items: { menu_item_id: string; name: string; quantity: number }[]
  created_at: string
}

const query = (states?: TicketState[]) =>
  states?.length ? `?${states.map((s) => `state=${s}`).join("&")}` : ""

export const kitchenApi = {
  /** Without a status the server returns active tickets (awaiting acceptance -> ready). */
  list: (states?: TicketState[]) =>
    api<TicketOut[]>(`/kitchen/tickets${query(states)}`),
  accept: (id: string, readyBy: string) =>
    api<TicketOut>(`/kitchen/tickets/${id}/accept`, {
      body: { ready_by: readyBy },
    }),
  decline: (id: string, reason: DeclineReason) =>
    api<TicketOut>(`/kitchen/tickets/${id}/decline`, { body: { reason } }),
  preparing: (id: string) =>
    api<TicketOut>(`/kitchen/tickets/${id}/preparing`, { method: "POST" }),
  ready: (id: string) =>
    api<TicketOut>(`/kitchen/tickets/${id}/ready`, { method: "POST" }),
}
