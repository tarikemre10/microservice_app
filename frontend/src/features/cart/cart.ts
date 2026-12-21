/**
 * Sepet: saf reducer ve hesaplar. Sepet tek restorana aittir (sipariş tek restorana verilir);
 * başka restoranın ürünü eklenince sepet o restoranla yeniden başlar (onayı arayüz sorar).
 */
import { toCents } from "@/lib/money"

export type CartLine = {
  menuItemId: string
  name: string
  price: string
  quantity: number
}

export type Cart = {
  restaurantId: string | null
  restaurantName: string | null
  minimumOrderAmount: string
  lines: CartLine[]
  // Sepet başına bir kez üretilir; sipariş verilip sepet boşalınca yenilenir.
  idempotencyKey: string
}

export const MAX_QUANTITY = 20

export type CartAction =
  | {
      type: "add"
      restaurant: { id: string; name: string; minimumOrderAmount: string }
      item: { id: string; name: string; price: string }
    }
  | { type: "decrement"; menuItemId: string }
  | { type: "remove"; menuItemId: string }
  | { type: "clear" }

export const emptyCart = (newKey: () => string): Cart => ({
  restaurantId: null,
  restaurantName: null,
  minimumOrderAmount: "0",
  lines: [],
  idempotencyKey: newKey(),
})

export function cartReducer(
  cart: Cart,
  action: CartAction,
  newKey: () => string,
): Cart {
  switch (action.type) {
    case "add": {
      const base =
        cart.restaurantId === action.restaurant.id
          ? cart
          : {
              ...emptyCart(newKey),
              restaurantId: action.restaurant.id,
              restaurantName: action.restaurant.name,
              minimumOrderAmount: action.restaurant.minimumOrderAmount,
            }
      const existing = base.lines.find((l) => l.menuItemId === action.item.id)
      const lines = existing
        ? base.lines.map((l) =>
            l.menuItemId === action.item.id
              ? { ...l, quantity: Math.min(l.quantity + 1, MAX_QUANTITY) }
              : l,
          )
        : [
            ...base.lines,
            {
              menuItemId: action.item.id,
              name: action.item.name,
              price: action.item.price,
              quantity: 1,
            },
          ]
      return { ...base, lines }
    }
    case "decrement": {
      const lines = cart.lines
        .map((l) =>
          l.menuItemId === action.menuItemId
            ? { ...l, quantity: l.quantity - 1 }
            : l,
        )
        .filter((l) => l.quantity > 0)
      return lines.length ? { ...cart, lines } : emptyCart(newKey)
    }
    case "remove": {
      const lines = cart.lines.filter((l) => l.menuItemId !== action.menuItemId)
      return lines.length ? { ...cart, lines } : emptyCart(newKey)
    }
    case "clear":
      return emptyCart(newKey)
  }
}

/** Başka restoranın ürünü eklenirse mevcut sepet silinecek mi? */
export const wouldReplace = (cart: Cart, restaurantId: string) =>
  cart.lines.length > 0 && cart.restaurantId !== restaurantId

export const itemCount = (cart: Cart) =>
  cart.lines.reduce((sum, l) => sum + l.quantity, 0)

export const totalCents = (cart: Cart) =>
  cart.lines.reduce((sum, l) => sum + toCents(l.price) * l.quantity, 0)

export const quantityOf = (cart: Cart, menuItemId: string) =>
  cart.lines.find((l) => l.menuItemId === menuItemId)?.quantity ?? 0

/** Minimum tutara ne kadar kaldı (kuruş); 0 ise sipariş verilebilir. */
export const missingForMinimum = (cart: Cart) =>
  Math.max(0, toCents(cart.minimumOrderAmount) - totalCents(cart))
