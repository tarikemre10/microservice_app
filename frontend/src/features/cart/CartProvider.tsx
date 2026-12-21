import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react"
import { type Cart, type CartAction, cartReducer, emptyCart } from "./cart"

const STORAGE_KEY = "cart"
const newKey = () => crypto.randomUUID()

function load(): Cart {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (raw) return JSON.parse(raw) as Cart
  } catch {
    // bozuk kayıt: boş sepetle devam
  }
  return emptyCart(newKey)
}

type CartContextValue = { cart: Cart; dispatch: (action: CartAction) => void }

const CartContext = createContext<CartContextValue | null>(null)

/** Sepet tarayıcıda tutulur (sayfa yenilense de kalır); sunucuya yalnızca siparişte gider. */
export function CartProvider({ children }: { children: ReactNode }) {
  const [cart, setCart] = useState<Cart>(load)

  useEffect(() => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(cart))
  }, [cart])

  const dispatch = useCallback(
    (action: CartAction) =>
      setCart((current) => cartReducer(current, action, newKey)),
    [],
  )

  return (
    <CartContext.Provider value={{ cart, dispatch }}>
      {children}
    </CartContext.Provider>
  )
}

export function useCart() {
  const value = useContext(CartContext)
  if (!value) throw new Error("useCart, CartProvider içinde kullanılmalı")
  return value
}
