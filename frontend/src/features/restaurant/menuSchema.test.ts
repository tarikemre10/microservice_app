import { describe, expect, it } from "vitest"

import { restaurantFormSchema } from "./menuSchema"

const valid = {
  name: "Test Lokantası",
  address: "Esenler",
  minimum_order_amount: "100",
  menu: [
    { name: "Mercimek", price: "60" },
    { name: "Pilav", price: "45,50" },
  ],
}

describe("restaurantFormSchema", () => {
  it("geçerli formu kabul eder, virgüllü fiyatı noktaya çevirir", () => {
    const r = restaurantFormSchema.safeParse(valid)
    expect(r.success).toBe(true)
    expect(r.data?.menu[1].price).toBe("45.50")
  })
  it("aynı isimde iki ürünü (büyük/küçük harf farkı dahil) reddeder", () => {
    const r = restaurantFormSchema.safeParse({
      ...valid,
      menu: [
        { name: "Çay", price: "10" },
        { name: "ÇAY ", price: "12" },
      ],
    })
    expect(r.success).toBe(false)
    expect(r.error?.issues[0].path).toEqual(["menu", 1, "name"])
  })
  it("sıfır ya da geçersiz fiyatı reddeder", () => {
    for (const price of ["0", "-5", "abc", "1.999"]) {
      const r = restaurantFormSchema.safeParse({
        ...valid,
        menu: [{ name: "X", price }],
      })
      expect(r.success, price).toBe(false)
    }
  })
  it("boş menüyü reddeder", () => {
    expect(restaurantFormSchema.safeParse({ ...valid, menu: [] }).success).toBe(
      false,
    )
  })
})
