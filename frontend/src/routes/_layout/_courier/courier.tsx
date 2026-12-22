import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Bike, Clock, Loader2, MapPin, Store } from "lucide-react"
import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"

import { type DeliveryOut, deliveryApi } from "@/api/delivery"
import { ApiError } from "@/api/http"
import { PageHeader } from "@/components/Common/PageHeader"
import {
  EmptyState,
  ErrorAlert,
  ListSkeleton,
} from "@/components/Common/QueryState"
import { StatusBadge } from "@/components/Orders/StatusBadge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { deliveryBadge, formatClock, formatDate } from "@/lib/format"

const POLL_MS = 3000

export const Route = createFileRoute("/_layout/_courier/courier")({
  component: Courier,
  head: () => ({ meta: [{ title: "Teslimatlar – Food Delivery" }] }),
})

const isNotFound = (error: unknown) =>
  error instanceof ApiError && error.status === 404

function Courier() {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()

  // For a new user the courier profile arrives a few hundred ms later via UserRegistered (404 until
  // then).
  const me = useQuery({
    queryKey: ["courier"],
    queryFn: deliveryApi.me,
    retry: (count, error) => isNotFound(error) && count < 20,
    retryDelay: 1000,
    refetchInterval: POLL_MS,
  })
  const history = useQuery({
    queryKey: ["deliveries"],
    queryFn: deliveryApi.mine,
    enabled: me.isSuccess,
    refetchInterval: POLL_MS,
  })
  useAssignmentToast(me.isSuccess, me.data?.current_delivery?.id)

  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: ["courier"] })
    queryClient.invalidateQueries({ queryKey: ["deliveries"] })
  }
  const action = useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onError: (err) => showErrorToast(err.message),
    onSettled: refresh,
  })

  if (me.isPending) {
    return me.failureCount > 0 ? (
      <div className="flex items-center gap-2 text-muted-foreground">
        <Loader2 className="size-4 animate-spin" /> Kurye profiliniz
        hazırlanıyor…
      </div>
    ) : (
      <ListSkeleton rows={2} />
    )
  }
  if (me.error) return <ErrorAlert error={me.error} />

  const courier = me.data
  const current = courier.current_delivery
  const delivered = (history.data ?? []).filter((d) => d.state === "DELIVERED")

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Teslimatlar"
        description={courier.name}
        action={
          <div className="flex items-center gap-3">
            <span
              className={`flex items-center gap-2 text-sm font-semibold before:size-2 before:rounded-full before:bg-current ${courier.available ? "text-emerald-700 dark:text-emerald-400" : "text-muted-foreground"}`}
              data-testid="availability"
            >
              {courier.available ? "Müsait" : "Müsait değil"}
            </span>
            <LoadingButton
              variant={courier.available ? "outline" : "default"}
              loading={action.isPending}
              onClick={() =>
                action.mutate(() =>
                  deliveryApi.setAvailability(!courier.available),
                )
              }
              data-testid="toggle-availability"
            >
              {courier.available ? "Molaya çık" : "Müsait ol"}
            </LoadingButton>
          </div>
        }
      />

      {current ? (
        <CurrentDelivery
          delivery={current}
          loading={action.isPending}
          onPickup={() => action.mutate(() => deliveryApi.pickup(current.id))}
          onDeliver={() => action.mutate(() => deliveryApi.deliver(current.id))}
          onRelease={() => action.mutate(() => deliveryApi.release(current.id))}
        />
      ) : (
        <EmptyState icon={Bike}>
          <span data-testid="no-delivery">
            {courier.available
              ? "Yeni teslimat bekleniyor… Atandığında burada görünecek."
              : "Teslimat almak için müsait olun."}
          </span>
        </EmptyState>
      )}

      <div className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Tamamlanan teslimatlar</h2>
        {history.error ? (
          <ErrorAlert error={history.error} />
        ) : delivered.length === 0 ? (
          <p className="text-sm text-muted-foreground">Henüz teslimat yok.</p>
        ) : (
          delivered.map((d) => (
            <Card key={d.id} data-testid="delivery-history-row">
              <CardContent className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span className="font-medium">{d.restaurant_name}</span>
                <span className="text-muted-foreground">
                  {d.delivery_address}
                </span>
                <span className="text-muted-foreground">
                  {formatDate(d.delivered_at)}
                </span>
              </CardContent>
            </Card>
          ))
        )}
      </div>
    </div>
  )
}

function CurrentDelivery({
  delivery,
  loading,
  onPickup,
  onDeliver,
  onRelease,
}: {
  delivery: DeliveryOut
  loading: boolean
  onPickup: () => void
  onDeliver: () => void
  onRelease: () => void
}) {
  const [confirmRelease, setConfirmRelease] = useState(false)
  return (
    <Card
      className="border-t-4 border-t-emerald-600"
      data-testid="current-delivery"
      data-state={delivery.state}
    >
      <CardHeader className="flex flex-row items-start justify-between gap-2">
        <CardTitle>Aktif teslimat · {delivery.order_id.slice(0, 8)}</CardTitle>
        <StatusBadge
          status={deliveryBadge(delivery.state)}
          testId="delivery-status"
        />
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <div className="grid gap-2 text-sm">
          <span className="flex items-center gap-2">
            <Store className="size-4 text-primary" /> {delivery.restaurant_name}{" "}
            — {delivery.pickup_address}
          </span>
          <span className="flex items-center gap-2">
            <MapPin className="size-4 text-primary" />{" "}
            {delivery.delivery_address}
          </span>
          <span className="flex items-center gap-2 text-muted-foreground">
            <Clock className="size-4" /> Hazır olma saati:{" "}
            {formatClock(delivery.ready_by)}
          </span>
        </div>
        {delivery.state === "COURIER_ASSIGNED" && (
          <div className="flex flex-col gap-2">
            <LoadingButton
              className="self-start"
              loading={loading}
              disabled={!delivery.ready_for_pickup}
              onClick={onPickup}
              data-testid="pickup"
            >
              Teslim aldım
            </LoadingButton>
            {!delivery.ready_for_pickup && (
              <p
                className="text-xs text-muted-foreground"
                data-testid="not-ready"
              >
                Restoran siparişi henüz hazır işaretlemedi.
              </p>
            )}
            {confirmRelease ? (
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <span>
                  Teslimat başka bir kuryeye verilecek, sen molaya geçeceksin.
                </span>
                <Button
                  variant="destructive"
                  size="sm"
                  disabled={loading}
                  onClick={onRelease}
                  data-testid="confirm-release"
                >
                  Bırak
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setConfirmRelease(false)}
                >
                  Vazgeç
                </Button>
              </div>
            ) : (
              <Button
                variant="outline"
                size="sm"
                className="self-start"
                onClick={() => setConfirmRelease(true)}
                data-testid="release-delivery"
              >
                Teslimatı bırak
              </Button>
            )}
          </div>
        )}
        {delivery.state === "PICKED_UP" && (
          <LoadingButton
            className="self-start"
            loading={loading}
            onClick={onDeliver}
            data-testid="deliver"
          >
            Teslim ettim
          </LoadingButton>
        )}
      </CardContent>
    </Card>
  )
}

/** Notifies when a new delivery is assigned; no notification on first load. */
function useAssignmentToast(loaded: boolean, currentId: string | undefined) {
  const previous = useRef<string | undefined | null>(null)
  useEffect(() => {
    if (!loaded) return
    if (
      previous.current !== null &&
      currentId &&
      currentId !== previous.current
    )
      toast.info("Yeni teslimat", { description: "Size bir teslimat atandı." })
    previous.current = currentId
  }, [loaded, currentId])
}
