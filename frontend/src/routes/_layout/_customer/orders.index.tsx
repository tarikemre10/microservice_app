import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { Bike, ClipboardList } from "lucide-react"

import { orderHistoryApi } from "@/api/orderHistory"
import { PageHeader } from "@/components/Common/PageHeader"
import {
  EmptyState,
  ErrorAlert,
  ListSkeleton,
} from "@/components/Common/QueryState"
import { StatusBadge } from "@/components/Orders/StatusBadge"
import { Card, CardContent } from "@/components/ui/card"
import { formatDate, isFinalStatus, reasonLabel } from "@/lib/format"
import { formatMoney } from "@/lib/money"

const POLL_MS = 3000

export const Route = createFileRoute("/_layout/_customer/orders/")({
  component: Orders,
  head: () => ({ meta: [{ title: "Siparişlerim – Food Delivery" }] }),
})

function Orders() {
  const { data, isPending, error } = useQuery({
    queryKey: ["order-history"],
    queryFn: () => orderHistoryApi.list(50),
    // Keep polling while an order is in progress; stop when all are finished.
    refetchInterval: (query) =>
      query.state.data?.some((o) => !isFinalStatus(o.status.code))
        ? POLL_MS
        : false,
  })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Siparişlerim" />
      {isPending ? (
        <ListSkeleton />
      ) : error ? (
        <ErrorAlert error={error} />
      ) : data.length === 0 ? (
        <EmptyState icon={ClipboardList}>
          Henüz siparişiniz yok.{" "}
          <Link
            to="/restaurants"
            className="text-primary underline underline-offset-4"
          >
            Restoranlara göz atın
          </Link>
          .
        </EmptyState>
      ) : (
        <div className="grid gap-3">
          {data.map((o) => (
            <Link
              key={o.order_id}
              to="/orders/$orderId"
              params={{ orderId: o.order_id }}
              data-testid="order-row"
            >
              <Card className="transition-colors hover:border-primary">
                <CardContent className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex flex-col gap-1">
                    <span className="text-lg font-semibold wrap-anywhere">
                      {o.restaurant_name ?? "Restoran"}
                    </span>
                    <span className="text-sm text-muted-foreground">
                      {formatDate(o.created_at)} · {formatMoney(o.total)}
                    </span>
                    {o.rejection_reason && (
                      <span className="text-sm text-destructive">
                        {reasonLabel(o.rejection_reason)}
                      </span>
                    )}
                  </div>
                  <div className="flex flex-wrap items-center gap-3">
                    {o.courier && (
                      <span className="flex items-center gap-1 text-sm text-muted-foreground">
                        <Bike className="size-4" /> {o.courier}
                      </span>
                    )}
                    <StatusBadge status={o.status} />
                  </div>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
