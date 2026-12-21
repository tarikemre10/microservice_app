import { describe, expect, it } from "vitest"

import { canVisit, homeFor } from "./roles"

describe("roles", () => {
  it("her rolü kendi ana sayfasına yönlendirir", () => {
    expect(homeFor("customer")).toBe("/restaurants")
    expect(homeFor("restaurant")).toBe("/kitchen")
    expect(homeFor("courier")).toBe("/courier")
  })

  it("rol izinli sayfaları ayırt eder", () => {
    expect(canVisit("customer", ["customer"])).toBe(true)
    expect(canVisit("courier", ["customer"])).toBe(false)
    expect(canVisit("restaurant", ["customer", "restaurant"])).toBe(true)
  })
})
