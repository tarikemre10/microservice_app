/**
 * Sepetin tarayıcıda saklanması. Her kullanıcının sepeti kendi anahtarında durur: aynı
 * tarayıcıda çıkış yapıp başka bir hesapla girilince önceki kullanıcının sepeti görünmez.
 */
import { type Cart, emptyCart } from "./cart"

// Kullanıcıya özel anahtardan önceki sürümün ortak anahtarı; bulunursa silinir.
const LEGACY_KEY = "cart"

export const cartStorageKey = (userId: string) => `cart:${userId}`

/** Kullanıcının kayıtlı sepeti; kullanıcı henüz bilinmiyorsa ya da kayıt yoksa boş sepet. */
export function loadCart(userId: string | null, newKey: () => string): Cart {
  localStorage.removeItem(LEGACY_KEY)
  if (!userId) return emptyCart(newKey)
  try {
    const raw = localStorage.getItem(cartStorageKey(userId))
    if (raw) return JSON.parse(raw) as Cart
  } catch {
    // bozuk kayıt: boş sepetle devam
  }
  return emptyCart(newKey)
}

export function saveCart(userId: string | null, cart: Cart): void {
  if (userId) localStorage.setItem(cartStorageKey(userId), JSON.stringify(cart))
}
