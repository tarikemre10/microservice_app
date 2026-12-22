import { useQuery } from "@tanstack/react-query"
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react"
import { currentUserQuery, isLoggedIn } from "@/hooks/useAuth"
import { type Cart, type CartAction, cartReducer } from "./cart"
import { loadCart, saveCart } from "./cartStorage"

const newKey = () => crypto.randomUUID()

type CartContextValue = { cart: Cart; dispatch: (action: CartAction) => void }
type CartState = { userId: string | null; cart: Cart }

const CartContext = createContext<CartContextValue | null>(null)

/**
 * The cart lives in the browser under a per-user key (survives reloads) and goes to the server
 * only when ordering. When the signed-in user changes, that user's cart is loaded.
 */
export function CartProvider({ children }: { children: ReactNode }) {
  const { data: user } = useQuery({
    ...currentUserQuery,
    enabled: isLoggedIn(),
  })
  const userId = user?.id ?? null
  const [state, setState] = useState<CartState>(() => ({
    userId,
    cart: loadCart(userId, newKey),
  }))

  // The user changed (or became known on first load): switch to their cart.
  let current = state
  if (state.userId !== userId) {
    current = { userId, cart: loadCart(userId, newKey) }
    setState(current)
  }

  useEffect(() => {
    saveCart(state.userId, state.cart)
  }, [state])

  const dispatch = useCallback(
    (action: CartAction) =>
      setState((s) => ({ ...s, cart: cartReducer(s.cart, action, newKey) })),
    [],
  )

  return (
    <CartContext.Provider value={{ cart: current.cart, dispatch }}>
      {children}
    </CartContext.Provider>
  )
}

export function useCart() {
  const value = useContext(CartContext)
  if (!value) throw new Error("useCart, CartProvider içinde kullanılmalı")
  return value
}
