import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import {
  ArrowLeft,
  Bike,
  Clock,
  CreditCard,
  Loader2,
  MapPin,
} from "lucide-react"

import { ApiError } from "@/api/http"
import { orderHistoryApi } from "@/api/orderHistory"
import { ordersApi } from "@/api/orders"
import { PageHeader } from "@/components/Common/PageHeader"
import { ErrorAlert, ListSkeleton } from "@/components/Common/QueryState"
import { StatusBadge } from "@/components/Orders/StatusBadge"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import {
  eventLabel,
  formatDate,
  formatTime,
  isFinalStatus,
  reasonLabel,
} from "@/lib/format"
import { formatCents, formatMoney, toCents } from "@/lib/money"

const POLL_MS = 3000
// Cancelling makes no sense after pickup, so the button is hidden (the server has the final say).
const NOT_CANCELLABLE = new Set(["PICKED_UP", "DELIVERED"])

export const Route = createFileRoute("/_layout/_customer/orders/$orderId")({
  component: OrderDetail,
  head: () => ({ meta: [{ title: "Sipariş – Food Delivery" }] }),
})

const isNotFound = (error: unknown) =>
  error instanceof ApiError && error.status === 404

function OrderDetail() {
  const { orderId } = Route.useParams()
  const queryClient = useQueryClient()
  const { showErrorToast, showSuccessToast } = useCustomToast()

  // The read model lags behind events by a few hundred ms: for a new order 404 means "not yet".
  const history = useQuery({
    queryKey: ["order-history", orderId],
    queryFn: () => orderHistoryApi.get(orderId),
    retry: (count, error) => isNotFound(error) && count < 20,
    retryDelay: 1000,
    refetchInterval: (query) => {
      const code = query.state.data?.status.code
      return code && isFinalStatus(code) ? false : POLL_MS
    },
  })
  // The cancel button and the cancel rejection reason come from the order service's own state.
  const order = useQuery({
    queryKey: ["orders", orderId],
    queryFn: () => ordersApi.get(orderId),
    refetchInterval: (query) =>
      query.state.data?.state === "APPROVAL_PENDING" ||
      query.state.data?.state === "CANCEL_PENDING"
        ? POLL_MS
        : false,
  })

  const cancel = useMutation({
    mutationFn: () => ordersApi.cancel(orderId),
    onSuccess: () => {
      showSuccessToast("İptal isteğiniz alındı.")
      queryClient.invalidateQueries({ queryKey: ["orders", orderId] })
      queryClient.invalidateQueries({ queryKey: ["order-history"] })
    },
    onError: (err) => showErrorToast(err.message),
  })

  const back = (
    <Link
      to="/orders"
      className="flex items-center gap-1 text-sm text-muted-foreground"
    >
      <ArrowLeft className="size-4" /> Siparişlerim
    </Link>
  )

  if (history.isPending) {
    return (
      <div className="flex flex-col gap-6">
        {back}
        {history.failureCount > 0 ? (
          <div
            className="flex items-center gap-2 text-muted-foreground"
            data-testid="order-processing"
          >
            <Loader2 className="size-4 animate-spin" /> Sipariş işleniyor…
          </div>
        ) : (
          <ListSkeleton rows={2} />
        )}
      </div>
    )
  }
  if (history.error) {
    return (
      <div className="flex flex-col gap-6">
        {back}
        <ErrorAlert error={history.error} />
      </div>
    )
  }

  const h = history.data
  const o = order.data
  const canCancel =
    o?.state === "APPROVED" &&
    !NOT_CANCELLABLE.has(h.status.code) &&
    !isFinalStatus(h.status.code)
  const cancelRejected = o?.state === "APPROVED" && o.cancel_rejection_reason

  return (
    <div className="flex flex-col gap-6">
      {back}
      <PageHeader
        title={h.restaurant_name ?? "Sipariş"}
        description={`Sipariş ${h.order_id.slice(0, 8)} · ${formatDate(h.created_at)}`}
        action={
          <div className="flex items-center gap-3">
            <StatusBadge status={h.status} />
            {canCancel && (
              <LoadingButton
                variant="destructive"
                loading={cancel.isPending || o?.state === "CANCEL_PENDING"}
                onClick={() => {
                  if (window.confirm("Sipariş iptal edilsin mi?"))
                    cancel.mutate()
                }}
                data-testid="cancel-order"
              >
                İptal et
              </LoadingButton>
            )}
          </div>
        }
      />

      {h.rejection_reason && (
        <Alert variant="destructive">
          <AlertTitle>{h.status.label}</AlertTitle>
          <AlertDescription data-testid="rejection-reason">
            {reasonLabel(h.rejection_reason)}
          </AlertDescription>
        </Alert>
      )}
      {h.decline_reason && (
        <Alert variant="destructive">
          <AlertTitle>{h.status.label}</AlertTitle>
          <AlertDescription data-testid="decline-reason">
            {reasonLabel(h.decline_reason)}. Ödeme yetkisi iade edildi.
          </AlertDescription>
        </Alert>
      )}
      {cancelRejected && (
        <Alert>
          <AlertTitle>İptal edilemedi</AlertTitle>
          <AlertDescription>
            {reasonLabel(o.cancel_rejection_reason)}
          </AlertDescription>
        </Alert>
      )}

      <div className="grid items-start gap-6 lg:grid-cols-[1fr_320px]">
        <Card>
          <CardHeader>
            <CardTitle>Sipariş içeriği</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="divide-y">
              {h.line_items.map((l) => (
                <div key={l.menu_item_id} className="flex justify-between py-2">
                  <span>
                    {l.quantity} × {l.name}
                  </span>
                  <span className="tabular-nums">
                    {formatCents(toCents(l.price) * l.quantity)}
                  </span>
                </div>
              ))}
              <div className="flex justify-between py-2 font-semibold">
                <span>Toplam</span>
                <span>{formatMoney(h.total)}</span>
              </div>
            </div>
            <div className="grid gap-2 text-sm text-muted-foreground">
              <span className="flex items-center gap-2">
                <MapPin className="size-4" /> {h.delivery_address}
              </span>
              {o && (
                <span className="flex items-center gap-2">
                  <CreditCard className="size-4" /> •••• {o.card_last4}
                </span>
              )}
              {h.courier && (
                <span className="flex items-center gap-2" data-testid="courier">
                  <Bike className="size-4" /> {h.courier}
                </span>
              )}
              {h.ready_by && !isFinalStatus(h.status.code) && (
                <span className="flex items-center gap-2">
                  <Clock className="size-4" /> Hazır olma saati:{" "}
                  {formatTime(h.ready_by)}
                </span>
              )}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Zaman çizelgesi</CardTitle>
          </CardHeader>
          <CardContent>
            <ol
              className="relative ml-1 flex flex-col gap-5 border-l-2 pl-5"
              data-testid="timeline"
            >
              {h.timeline.map((e) => (
                <li key={`${e.type}-${e.at}`} className="relative">
                  <span className="absolute -left-[26px] top-1.5 size-2.5 rounded-full bg-primary ring-4 ring-accent" />
                  <div className="font-medium">{eventLabel(e.type)}</div>
                  <div className="text-xs text-muted-foreground">
                    {formatTime(e.at)}
                  </div>
                </li>
              ))}
            </ol>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
