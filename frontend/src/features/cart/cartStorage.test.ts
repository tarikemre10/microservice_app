import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { cartReducer } from "./cart"
import { cartStorageKey, loadCart, saveCart } from "./cartStorage"

const store = new Map<string, string>()
const fakeStorage = {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => store.set(k, v),
  removeItem: (k: string) => store.delete(k),
}
let n = 0
const newKey = () => `key-${++n}`

beforeEach(() => {
  store.clear()
  vi.stubGlobal("localStorage", fakeStorage)
})
afterEach(() => vi.unstubAllGlobals())

const withItem = (userId: string) => {
  const cart = cartReducer(
    loadCart(userId, newKey),
    {
      type: "add",
      restaurant: { id: "r-1", name: "R", minimumOrderAmount: "0" },
      item: { id: "m-1", name: "Lahmacun", price: "90.50" },
    },
    newKey,
  )
  saveCart(userId, cart)
  return cart
}

describe("cart storage", () => {
  it("keeps each user's cart separate", () => {
    const ayse = withItem("ayse")
    expect(loadCart("ayse", newKey)).toEqual(ayse)
    // Another user in the same browser does not see the previous user's cart.
    expect(loadCart("mehmet", newKey).lines).toEqual([])
    expect(store.has(cartStorageKey("ayse"))).toBe(true)
  })

  it("does not persist a cart while the user is unknown", () => {
    const cart = loadCart(null, newKey)
    saveCart(null, cart)
    expect(store.size).toBe(0)
  })

  it("drops the legacy shared cart key", () => {
    store.set("cart", JSON.stringify({ lines: [{ name: "eski" }] }))
    expect(loadCart("mehmet", newKey).lines).toEqual([])
    expect(store.has("cart")).toBe(false)
  })

  it("falls back to an empty cart on corrupt data", () => {
    store.set(cartStorageKey("ayse"), "{bozuk")
    expect(loadCart("ayse", newKey).lines).toEqual([])
  })
})
