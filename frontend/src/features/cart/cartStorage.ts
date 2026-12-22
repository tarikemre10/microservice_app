/**
 * Cart persistence in the browser. Each user's cart has its own key, so after signing out and
 * signing in with another account the previous cart is not visible.
 */
import { type Cart, emptyCart } from "./cart"

// Shared key used before per-user keys; removed when found.
const LEGACY_KEY = "cart"

export const cartStorageKey = (userId: string) => `cart:${userId}`

/** The user's saved cart; empty if the user is not known yet or nothing is saved. */
export function loadCart(userId: string | null, newKey: () => string): Cart {
  localStorage.removeItem(LEGACY_KEY)
  if (!userId) return emptyCart(newKey)
  try {
    const raw = localStorage.getItem(cartStorageKey(userId))
    if (raw) return JSON.parse(raw) as Cart
  } catch {
    // corrupt entry: start with an empty cart
  }
  return emptyCart(newKey)
}

export function saveCart(userId: string | null, cart: Cart): void {
  if (userId) localStorage.setItem(cartStorageKey(userId), JSON.stringify(cart))
}
