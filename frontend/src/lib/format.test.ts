import { describe, expect, it } from "vitest"
import {
  deliveryBadge,
  eventLabel,
  isFinalStatus,
  reasonLabel,
  statusTone,
  ticketBadge,
} from "./format"
import { formatMoney, toCents } from "./money"
import { canVisit, homeFor } from "./roles"

describe("money", () => {
  it("parses API amounts to cents", () => {
    expect(toCents("90.50")).toBe(9050)
    expect(toCents("90.5")).toBe(9050)
    expect(toCents("30")).toBe(3000)
    expect(toCents(12.34)).toBe(1234)
    expect(toCents("0.05")).toBe(5)
  })

  it("formats Turkish lira", () => {
    expect(formatMoney("1234.5")).toMatch(/1\.234,50/)
    expect(formatMoney("1234.5")).toContain("₺")
    expect(formatMoney(null)).toBe("–")
  })
})

describe("status", () => {
  it("knows final statuses", () => {
    expect(isFinalStatus("DELIVERED")).toBe(true)
    expect(isFinalStatus("CANCELLED")).toBe(true)
    expect(isFinalStatus("PREPARING")).toBe(false)
  })

  it("maps status to a badge tone", () => {
    expect(statusTone("APPROVED")).toBe("pending")
    expect(statusTone("PREPARING")).toBe("active")
    expect(statusTone("DELIVERED")).toBe("success")
    expect(statusTone("REJECTED")).toBe("failed")
  })

  it("translates reasons and events", () => {
    expect(reasonLabel("CARD_DECLINED")).toBe("Kart reddedildi")
    expect(reasonLabel("SAGA_TIMEOUT")).toContain("Zaman aşımı")
    expect(reasonLabel("SOMETHING_NEW")).toBe("SOMETHING_NEW")
    expect(reasonLabel(null)).toBeNull()
    expect(eventLabel("CourierAssigned")).toBe("Kurye atandı")
  })
})

describe("roles", () => {
  it("sends each role to its home", () => {
    expect(homeFor("customer")).toBe("/restaurants")
    expect(homeFor("restaurant")).toBe("/kitchen")
    expect(homeFor("courier")).toBe("/courier")
    expect(canVisit("courier", ["customer"])).toBe(false)
  })
})

describe("ticket ve teslimat rozetleri", () => {
  it("Türkçe etiket ve renk tonu verir", () => {
    expect(ticketBadge("AWAITING_ACCEPTANCE")).toEqual({
      code: "AWAITING_ACCEPTANCE",
      label: "Onay bekliyor",
      tone: "pending",
    })
    expect(ticketBadge("CANCELLED").tone).toBe("failed")
    expect(ticketBadge("PICKED_UP").tone).toBe("success")
    expect(deliveryBadge("PICKED_UP").label).toBe("Yolda")
    expect(deliveryBadge("DELIVERED").tone).toBe("success")
  })
  it("bilinmeyen kod olduğu gibi gösterilir", () => {
    expect(ticketBadge("NEW_STATE").label).toBe("NEW_STATE")
  })
})

describe("restaurant decline and courier release", () => {
  it("treats a declined order as final and failed", () => {
    expect(isFinalStatus("DECLINED")).toBe(true)
    expect(statusTone("DECLINED")).toBe("failed")
    expect(ticketBadge("DECLINED")).toEqual({
      code: "DECLINED",
      label: "Reddedildi",
      tone: "failed",
    })
  })

  it("labels decline reasons and the release event", () => {
    expect(reasonLabel("OUT_OF_STOCK")).toBe("Malzeme kalmadı")
    expect(eventLabel("CourierReleased")).toBe("Kurye teslimatı bıraktı")
  })
})
