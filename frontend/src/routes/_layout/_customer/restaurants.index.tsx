import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { MapPin, Store } from "lucide-react"

import { restaurantsApi } from "@/api/restaurants"
import { PageHeader } from "@/components/Common/PageHeader"
import {
  EmptyState,
  ErrorAlert,
  ListSkeleton,
} from "@/components/Common/QueryState"
import {
  Card,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { formatMoney } from "@/lib/money"

export const Route = createFileRoute("/_layout/_customer/restaurants/")({
  component: Restaurants,
  head: () => ({ meta: [{ title: "Restoranlar – Food Delivery" }] }),
})

function Restaurants() {
  const { data, isPending, error } = useQuery({
    queryKey: ["restaurants"],
    queryFn: restaurantsApi.list,
  })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Restoranlar"
        description="Bir restoran seçip menüsünden sipariş verin."
      />
      {isPending ? (
        <ListSkeleton />
      ) : error ? (
        <ErrorAlert error={error} />
      ) : data.length === 0 ? (
        <EmptyState>Henüz restoran yok.</EmptyState>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          {data.map((r) => (
            <Link
              key={r.id}
              to="/restaurants/$restaurantId"
              params={{ restaurantId: r.id }}
              data-testid="restaurant-card"
            >
              <Card className="h-full transition-colors hover:border-primary">
                <CardHeader>
                  <CardTitle className="flex items-center gap-2">
                    <Store className="size-5 text-primary" />
                    {r.name}
                  </CardTitle>
                  <CardDescription className="flex items-center gap-1">
                    <MapPin className="size-4 shrink-0" />
                    {r.address}
                  </CardDescription>
                  <CardDescription>
                    Minimum sipariş: {formatMoney(r.minimum_order_amount)}
                  </CardDescription>
                </CardHeader>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
