import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { ChefHat } from "lucide-react"
import { useEffect, useRef } from "react"
import { toast } from "sonner"

import { ApiError } from "@/api/http"
import { kitchenApi, type TicketOut, type TicketState } from "@/api/kitchen"
import { PageHeader } from "@/components/Common/PageHeader"
import {
  EmptyState,
  ErrorAlert,
  ListSkeleton,
} from "@/components/Common/QueryState"
import { TicketCard } from "@/components/Kitchen/TicketCard"
import { StatusBadge } from "@/components/Orders/StatusBadge"
import { Card, CardContent } from "@/components/ui/card"
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { myRestaurantQuery } from "@/features/restaurant/queries"
import { formatClock, formatDate, reasonLabel, ticketBadge } from "@/lib/format"

const POLL_MS = 3000
const ACTIVE_ORDER: TicketState[] = [
  "AWAITING_ACCEPTANCE",
  "ACCEPTED",
  "PREPARING",
  "READY_FOR_PICKUP",
]
const HISTORY: TicketState[] = ["PICKED_UP", "CANCELLED", "DECLINED"]

export const Route = createFileRoute("/_layout/_restaurant/kitchen")({
  component: Kitchen,
  head: () => ({ meta: [{ title: "Mutfak – Food Delivery" }] }),
})

function Kitchen() {
  const restaurant = useQuery(myRestaurantQuery)
  const hasRestaurant = restaurant.isSuccess

  if (restaurant.isPending) return <ListSkeleton />
  if (
    restaurant.error &&
    !(restaurant.error instanceof ApiError && restaurant.error.status === 404)
  )
    return <ErrorAlert error={restaurant.error} />

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Mutfak" description={restaurant.data?.name} />
      {hasRestaurant ? (
        <Tabs defaultValue="active">
          <TabsList className="mb-4 h-11 bg-card border p-1 [&_button]:px-5 [&_button[data-state=active]]:bg-accent [&_button[data-state=active]]:text-accent-foreground">
            <TabsTrigger value="active">Aktif</TabsTrigger>
            <TabsTrigger value="history">Geçmiş</TabsTrigger>
          </TabsList>
          <TabsContent value="active">
            <ActiveTickets />
          </TabsContent>
          <TabsContent value="history">
            <TicketHistory />
          </TabsContent>
        </Tabs>
      ) : (
        <EmptyState icon={ChefHat}>
          Henüz restoranınız yok.{" "}
          <Link
            to="/my-restaurant"
            className="text-primary underline underline-offset-4"
          >
            Restoranınızı oluşturun
          </Link>
          .
        </EmptyState>
      )}
    </div>
  )
}

/** Notifies about a new ticket awaiting acceptance; no notification on first load. */
function useNewTicketToast(tickets: TicketOut[] | undefined) {
  const seen = useRef<Set<string> | null>(null)
  useEffect(() => {
    if (!tickets) return
    const waiting = tickets.filter((t) => t.state === "AWAITING_ACCEPTANCE")
    if (seen.current) {
      const fresh = waiting.filter((t) => !seen.current?.has(t.id))
      if (fresh.length > 0)
        toast.info("Yeni sipariş", {
          description: `${fresh.length} sipariş onayınızı bekliyor.`,
        })
    }
    seen.current = new Set([
      ...(seen.current ?? []),
      ...waiting.map((t) => t.id),
    ])
  }, [tickets])
}

function ActiveTickets() {
  const { data, isPending, error } = useQuery({
    queryKey: ["tickets", "active"],
    queryFn: () => kitchenApi.list(),
    refetchInterval: POLL_MS,
  })
  useNewTicketToast(data)

  if (isPending) return <ListSkeleton />
  if (error) return <ErrorAlert error={error} />
  if (data.length === 0)
    return <EmptyState icon={ChefHat}>Şu an bekleyen sipariş yok.</EmptyState>

  const sorted = [...data].sort(
    (a, b) => ACTIVE_ORDER.indexOf(a.state) - ACTIVE_ORDER.indexOf(b.state),
  )
  return (
    <div className="space-y-5">
      <div className="flex flex-wrap gap-2">
        {ACTIVE_ORDER.map((state) => {
          const count = data.filter((ticket) => ticket.state === state).length
          return (
            count > 0 && (
              <span
                key={state}
                className="rounded-xl bg-card border py-2 px-3 text-sm"
              >
                {ticketBadge(state).label}{" "}
                <strong className="ml-2 tabular-nums">{count}</strong>
              </span>
            )
          )
        })}
      </div>
      <div className="grid gap-5 xl:grid-cols-2">
        {sorted.map((t) => (
          <TicketCard key={t.id} ticket={t} />
        ))}
      </div>
    </div>
  )
}

function TicketHistory() {
  const { data, isPending, error } = useQuery({
    queryKey: ["tickets", "history"],
    queryFn: () => kitchenApi.list(HISTORY),
    refetchInterval: POLL_MS,
  })

  if (isPending) return <ListSkeleton />
  if (error) return <ErrorAlert error={error} />
  if (data.length === 0)
    return <EmptyState icon={ChefHat}>Henüz tamamlanan sipariş yok.</EmptyState>

  return (
    <div className="grid gap-3">
      {[...data].reverse().map((t) => (
        <Card key={t.id} data-testid="ticket-history-row" data-state={t.state}>
          <CardContent className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-col gap-1">
              <span className="font-medium">
                Sipariş {t.order_id.slice(0, 8)}
              </span>
              <span className="text-sm text-muted-foreground">
                {formatDate(t.created_at)} ·{" "}
                {t.line_items
                  .map((l) => `${l.quantity} × ${l.name}`)
                  .join(", ")}
                {t.ready_by && ` · hazır ${formatClock(t.ready_by)}`}
                {t.decline_reason && ` · ${reasonLabel(t.decline_reason)}`}
              </span>
            </div>
            <StatusBadge status={ticketBadge(t.state)} testId="ticket-status" />
          </CardContent>
        </Card>
      ))}
    </div>
  )
}
