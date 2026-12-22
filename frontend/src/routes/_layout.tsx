import { createFileRoute, Link, Outlet, redirect } from "@tanstack/react-router"
import { ShoppingBasket } from "lucide-react"
import AppSidebar from "@/components/Sidebar/AppSidebar"
import {
  SidebarInset,
  SidebarProvider,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { CartProvider, useCart } from "@/features/cart/CartProvider"
import { itemCount, totalCents } from "@/features/cart/cart"
import useAuth, { isLoggedIn } from "@/hooks/useAuth"
import { formatCents } from "@/lib/money"
import { ROLE_LABELS } from "@/lib/roles"

export const Route = createFileRoute("/_layout")({
  component: Layout,
  beforeLoad: () => {
    if (!isLoggedIn()) throw redirect({ to: "/login" })
  },
})

function Toolbar() {
  const { user } = useAuth()
  const { cart } = useCart()
  const count = itemCount(cart)
  return (
    <header className="sticky top-0 z-10 flex h-16 items-center gap-3 border-b bg-card/95 px-4 sm:px-8 backdrop-blur">
      <SidebarTrigger className="-ml-1 text-muted-foreground" />
      <span className="border-l pl-3 text-sm font-medium text-muted-foreground">
        {user && ROLE_LABELS[user.role]}
      </span>
      {user?.role === "customer" && (
        <Link
          to="/cart"
          className="ml-auto flex items-center gap-2 rounded-full bg-accent text-accent-foreground px-3 py-2 text-sm font-semibold"
        >
          <ShoppingBasket className="size-4" />
          <span className={count ? "sr-only sm:not-sr-only" : ""}>Sepet</span>
          {count > 0 && (
            <>
              {formatCents(totalCents(cart))}
              <span className="rounded-full bg-primary text-primary-foreground text-xs px-1.5 py-0.5">
                {count}
              </span>
            </>
          )}
        </Link>
      )}
    </header>
  )
}
function Layout() {
  return (
    <CartProvider>
      <SidebarProvider>
        <AppSidebar />
        <SidebarInset className="min-w-0">
          <Toolbar />
          <div className="flex-1 px-4 py-6 sm:p-8 lg:p-10">
            <div className="mx-auto max-w-5xl">
              <Outlet />
            </div>
          </div>
        </SidebarInset>
      </SidebarProvider>
    </CartProvider>
  )
}
