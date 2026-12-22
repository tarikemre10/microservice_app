import { describe, expect, it } from "vitest"
import {
  type Cart,
  cartReducer,
  emptyCart,
  itemCount,
  MAX_QUANTITY,
  missingForMinimum,
  quantityOf,
  totalCents,
  wouldReplace,
} from "./cart"

let counter = 0
const newKey = () => `key-${++counter}`
const kebap = { id: "r1", name: "Kebap Evi", minimumOrderAmount: "0" }
const pide = { id: "r2", name: "Pide Salonu", minimumOrderAmount: "150" }
const lahmacun = { id: "m1", name: "Lahmacun", price: "90.50" }
const ayran = { id: "m2", name: "Ayran", price: "30" }
const kasarli = { id: "m3", name: "Kaşarlı Pide", price: "0.10" }

const add = (cart: Cart, restaurant: typeof kebap, item: typeof lahmacun) =>
  cartReducer(cart, { type: "add", restaurant, item }, newKey)

describe("cart", () => {
  it("adds items and increments quantity", () => {
    let cart = emptyCart(newKey)
    cart = add(cart, kebap, lahmacun)
    cart = add(cart, kebap, lahmacun)
    cart = add(cart, kebap, ayran)
    expect(cart.restaurantName).toBe("Kebap Evi")
    expect(quantityOf(cart, "m1")).toBe(2)
    expect(itemCount(cart)).toBe(3)
    expect(totalCents(cart)).toBe(21100) // 2 × 90.50 + 30
  })

  it("caps quantity", () => {
    let cart = emptyCart(newKey)
    for (let i = 0; i < MAX_QUANTITY + 5; i++) cart = add(cart, kebap, ayran)
    expect(quantityOf(cart, "m2")).toBe(MAX_QUANTITY)
  })

  it("decrements, removes and empties", () => {
    let cart = add(add(emptyCart(newKey), kebap, lahmacun), kebap, ayran)
    cart = cartReducer(cart, { type: "decrement", menuItemId: "m1" }, newKey)
    expect(quantityOf(cart, "m1")).toBe(0)
    expect(cart.lines).toHaveLength(1)
    const key = cart.idempotencyKey
    cart = cartReducer(cart, { type: "remove", menuItemId: "m2" }, newKey)
    expect(cart.lines).toHaveLength(0)
    expect(cart.restaurantId).toBeNull()
    expect(cart.idempotencyKey).not.toBe(key) // an emptied cart means a new order
  })

  it("starts over when an item from another restaurant is added", () => {
    let cart = add(emptyCart(newKey), kebap, lahmacun)
    expect(wouldReplace(cart, "r2")).toBe(true)
    expect(wouldReplace(cart, "r1")).toBe(false)
    cart = add(cart, pide, kasarli)
    expect(cart.restaurantId).toBe("r2")
    expect(cart.lines.map((l) => l.menuItemId)).toEqual(["m3"])
  })

  it("keeps the idempotency key while the cart is edited", () => {
    let cart = add(emptyCart(newKey), kebap, lahmacun)
    const key = cart.idempotencyKey
    cart = add(cart, kebap, ayran)
    cart = cartReducer(cart, { type: "decrement", menuItemId: "m2" }, newKey)
    expect(cart.idempotencyKey).toBe(key)
  })

  it("sums without floating point errors", () => {
    let cart = emptyCart(newKey)
    for (let i = 0; i < 3; i++) cart = add(cart, pide, kasarli)
    expect(totalCents(cart)).toBe(30) // 0.1 + 0.1 + 0.1
  })

  it("reports how much is missing for the minimum amount", () => {
    let cart = add(emptyCart(newKey), pide, kasarli)
    expect(missingForMinimum(cart)).toBe(14990)
    cart = add(cart, pide, { id: "m4", name: "Karışık", price: "220" })
    expect(missingForMinimum(cart)).toBe(0)
  })
})
