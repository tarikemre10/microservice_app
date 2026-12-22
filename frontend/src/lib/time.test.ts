import { describe, expect, it } from "vitest"

import { defaultReadyTime, readyByFromTime } from "./time"

const at = (h: number, m: number) => new Date(2026, 11, 21, h, m, 0, 0) // local time

describe("defaultReadyTime", () => {
  it("30 dk sonrasını 5 dakikaya yukarı yuvarlar", () => {
    expect(defaultReadyTime(at(19, 2))).toBe("19:35")
    expect(defaultReadyTime(at(19, 0))).toBe("19:30")
  })
  it("saat ve gün taşmasını doğru yapar", () => {
    expect(defaultReadyTime(at(19, 32))).toBe("20:05")
    expect(defaultReadyTime(at(23, 45))).toBe("00:15")
  })
})

describe("readyByFromTime", () => {
  it("bugünün gelecekteki saatini ISO'ya çevirir", () => {
    const r = readyByFromTime("19:30", at(19, 0))
    expect(r.iso).toBe(at(19, 30).toISOString())
  })
  it("az önce geçmiş ya da şimdiki saat hata verir", () => {
    expect(readyByFromTime("18:45", at(19, 0)).error).toMatch(/gelecekte/)
    expect(readyByFromTime("19:00", at(19, 0)).error).toMatch(/gelecekte/)
  })
  it("gece yarısını aşan seçim ertesi güne sayılır (24 saati geçmez)", () => {
    const r = readyByFromTime("00:20", at(23, 50))
    expect(r.iso).toBe(new Date(2026, 11, 22, 0, 20).toISOString())
  })
  it("boş ya da geçersiz değer hata verir", () => {
    expect(readyByFromTime("", at(19, 0)).error).toBeDefined()
    expect(readyByFromTime("25:00", at(19, 0)).error).toBeDefined()
  })
})
