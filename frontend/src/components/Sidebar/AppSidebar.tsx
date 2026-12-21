import {
  Bike,
  ChefHat,
  ClipboardList,
  NotebookPen,
  ShoppingCart,
  Store,
} from "lucide-react"

import type { Role } from "@/api/auth"
import { SidebarAppearance } from "@/components/Common/Appearance"
import { Logo } from "@/components/Common/Logo"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
} from "@/components/ui/sidebar"
import { useCart } from "@/features/cart/CartProvider"
import { itemCount } from "@/features/cart/cart"
import useAuth from "@/hooks/useAuth"
import { type Item, Main } from "./Main"
import { User } from "./User"

const MENU: Record<Role, Item[]> = {
  customer: [
    { icon: Store, title: "Restoranlar", path: "/restaurants" },
    { icon: ShoppingCart, title: "Sepet", path: "/cart" },
    { icon: ClipboardList, title: "Siparişlerim", path: "/orders" },
  ],
  restaurant: [
    { icon: ChefHat, title: "Mutfak", path: "/kitchen" },
    { icon: NotebookPen, title: "Restoranım", path: "/my-restaurant" },
  ],
  courier: [{ icon: Bike, title: "Teslimatlar", path: "/courier" }],
}

export function AppSidebar() {
  const { user } = useAuth()
  const { cart } = useCart()
  const count = itemCount(cart)
  const items = (user ? MENU[user.role] : []).map((item) =>
    item.path === "/cart" && count > 0 ? { ...item, badge: count } : item,
  )

  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="px-4 py-6 group-data-[collapsible=icon]:px-0 group-data-[collapsible=icon]:items-center">
        <Logo variant="responsive" />
      </SidebarHeader>
      <SidebarContent>
        <Main items={items} />
      </SidebarContent>
      <SidebarFooter>
        <SidebarAppearance />
        <User user={user} />
      </SidebarFooter>
    </Sidebar>
  )
}

export default AppSidebar
