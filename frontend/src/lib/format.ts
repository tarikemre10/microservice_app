/** Ekranlarda gösterilen Türkçe metinler ve durum biçimleri. */

const dateFormatter = new Intl.DateTimeFormat("tr-TR", {
  day: "2-digit",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
})
const timeFormatter = new Intl.DateTimeFormat("tr-TR", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
})

export const formatDate = (iso: string | null | undefined) =>
  iso ? dateFormatter.format(new Date(iso)) : "–"

export const formatTime = (iso: string) => timeFormatter.format(new Date(iso))

// Order History'deki durum kodları (services/order_history/.../status.py).
export const FINAL_STATUSES = new Set(["DELIVERED", "REJECTED", "CANCELLED"])

export const isFinalStatus = (code: string) => FINAL_STATUSES.has(code)

export type StatusTone = "pending" | "active" | "success" | "failed"

export function statusTone(code: string): StatusTone {
  if (code === "DELIVERED") return "success"
  if (code === "REJECTED" || code === "CANCELLED") return "failed"
  if (code === "APPROVAL_PENDING" || code === "APPROVED") return "pending"
  return "active"
}

const REASONS: Record<string, string> = {
  CARD_DECLINED: "Kart reddedildi",
  CONSUMER_NOT_FOUND: "Müşteri hesabı bulunamadı",
  RESTAURANT_NOT_FOUND: "Restoran bulunamadı",
  TICKET_NOT_FOUND: "Restoran siparişi bulunamadı",
  TICKET_ALREADY_ACCEPTED: "Restoran siparişi zaten kabul etti",
  INVALID_TICKET_STATE: "Sipariş bu aşamada değiştirilemez",
  SAGA_TIMEOUT: "Zaman aşımı: servislerden biri cevap vermedi",
  UNKNOWN: "Bilinmeyen hata",
}

export const reasonLabel = (reason: string | null | undefined) =>
  reason ? (REASONS[reason] ?? reason) : null

const EVENTS: Record<string, string> = {
  OrderCreated: "Sipariş verildi",
  OrderApproved: "Ödeme onaylandı",
  OrderRejected: "Sipariş reddedildi",
  OrderCancelled: "Sipariş iptal edildi",
  TicketAccepted: "Restoran kabul etti",
  TicketPreparationStarted: "Hazırlanmaya başlandı",
  TicketReadyForPickup: "Hazır, kurye bekleniyor",
  DeliveryScheduled: "Teslimat planlandı",
  CourierAssigned: "Kurye atandı",
  DeliveryPickedUp: "Kurye siparişi aldı",
  DeliveryDelivered: "Teslim edildi",
}

export const eventLabel = (type: string) => EVENTS[type] ?? type
