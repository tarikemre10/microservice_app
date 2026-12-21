import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { ArrowLeft, ShoppingBasket } from "lucide-react"

import { type MenuItem, restaurantsApi } from "@/api/restaurants"
import { PageHeader } from "@/components/Common/PageHeader"
import {
  EmptyState,
  ErrorAlert,
  ListSkeleton,
} from "@/components/Common/QueryState"
import { QuantityControl } from "@/components/Restaurants/QuantityControl"
import { Button } from "@/components/ui/button"
import { Card, CardContent } from "@/components/ui/card"
import { useCart } from "@/features/cart/CartProvider"
import {
  itemCount,
  MAX_QUANTITY,
  quantityOf,
  totalCents,
  wouldReplace,
} from "@/features/cart/cart"
import { formatCents, formatMoney } from "@/lib/money"

export const Route = createFileRoute(
  "/_layout/_customer/restaurants/$restaurantId",
)({
  component: RestaurantMenu,
  head: () => ({ meta: [{ title: "Menü – Food Delivery" }] }),
})

function RestaurantMenu() {
  const { restaurantId } = Route.useParams()
  const { cart, dispatch } = useCart()
  const { data, isPending, error } = useQuery({
    queryKey: ["restaurants", restaurantId],
    queryFn: () => restaurantsApi.get(restaurantId),
  })

  if (isPending) return <ListSkeleton rows={4} />
  if (error) return <ErrorAlert error={error} />

  const add = (item: MenuItem) => {
    if (
      wouldReplace(cart, data.id) &&
      !window.confirm(
        `Sepetinizde ${cart.restaurantName} ürünleri var. Sepet boşaltılıp ${data.name} ile devam edilsin mi?`,
      )
    )
      return
    dispatch({
      type: "add",
      restaurant: {
        id: data.id,
        name: data.name,
        minimumOrderAmount: data.minimum_order_amount,
      },
      item,
    })
  }
  const inThisRestaurant =
    cart.restaurantId === data.id && cart.lines.length > 0

  return (
    <div className="flex flex-col gap-6">
      <Link
        to="/restaurants"
        className="flex items-center gap-1 text-sm text-muted-foreground"
      >
        <ArrowLeft className="size-4" /> Restoranlar
      </Link>
      <PageHeader
        title={data.name}
        description={`${data.address} · Minimum sipariş ${formatMoney(data.minimum_order_amount)}`}
        action={
          inThisRestaurant && (
            <Button asChild>
              <Link to="/cart">
                <ShoppingBasket />
                Sepete git ({itemCount(cart)} ürün,{" "}
                {formatCents(totalCents(cart))})
              </Link>
            </Button>
          )
        }
      />
      {data.menu.length === 0 ? (
        <EmptyState>Bu restoranın menüsü henüz boş.</EmptyState>
      ) : (
        <Card>
          <CardContent className="divide-y p-0">
            {data.menu.map((item) => {
              const qty =
                cart.restaurantId === data.id ? quantityOf(cart, item.id) : 0
              return (
                <div
                  key={item.id}
                  className="flex items-center justify-between gap-4 px-6 py-4"
                  data-testid="menu-item"
                >
                  <div>
                    <div className="font-medium">{item.name}</div>
                    <div className="text-sm text-muted-foreground">
                      {formatMoney(item.price)}
                    </div>
                  </div>
                  <QuantityControl
                    label={item.name}
                    quantity={qty}
                    canAdd={qty < MAX_QUANTITY}
                    onAdd={() => add(item)}
                    onRemove={() =>
                      dispatch({ type: "decrement", menuItemId: item.id })
                    }
                  />
                </div>
              )
            })}
          </CardContent>
        </Card>
      )}
    </div>
  )
}
