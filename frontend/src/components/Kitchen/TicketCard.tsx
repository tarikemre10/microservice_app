import { useMutation, useQueryClient } from "@tanstack/react-query"
import { Clock } from "lucide-react"
import { useState } from "react"

import { type DeclineReason, kitchenApi, type TicketOut } from "@/api/kitchen"
import { StatusBadge } from "@/components/Orders/StatusBadge"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import useCustomToast from "@/hooks/useCustomToast"
import { formatClock, formatDate, reasonLabel, ticketBadge } from "@/lib/format"
import { defaultReadyTime, readyByFromTime } from "@/lib/time"

const DECLINE_REASONS: DeclineReason[] = [
  "OUT_OF_STOCK",
  "TOO_BUSY",
  "CLOSING",
  "OTHER",
]

export function TicketCard({ ticket }: { ticket: TicketOut }) {
  const queryClient = useQueryClient()
  const { showErrorToast } = useCustomToast()
  const [readyTime, setReadyTime] = useState(() => defaultReadyTime(new Date()))
  const [declining, setDeclining] = useState(false)

  // Refresh the list on every outcome, including 409 (e.g. the customer is cancelling: semantic
  // lock).
  const action = useMutation({
    mutationFn: (run: () => Promise<TicketOut>) => run(),
    onError: (err) => showErrorToast(err.message),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ["tickets"] }),
  })

  const readyBy = readyByFromTime(readyTime, new Date())

  return (
    <Card
      className={
        ticket.state === "AWAITING_ACCEPTANCE"
          ? "border-t-4 border-t-amber-500"
          : "border-t-4 border-t-emerald-600"
      }
      data-testid="ticket-card"
      data-state={ticket.state}
    >
      <CardHeader className="flex flex-row items-start justify-between gap-2">
        <div>
          <CardTitle>Sipariş {ticket.order_id.slice(0, 8)}</CardTitle>
          <p className="text-sm text-muted-foreground">
            {formatDate(ticket.created_at)}
          </p>
        </div>
        <StatusBadge
          status={ticketBadge(ticket.state)}
          testId="ticket-status"
        />
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        <ul className="space-y-2 rounded-xl bg-muted p-4 text-sm">
          {ticket.line_items.map((l) => (
            <li key={l.menu_item_id}>
              <span className="font-semibold tabular-nums">{l.quantity} ×</span>{" "}
              {l.name}
            </li>
          ))}
        </ul>
        {ticket.ready_by && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Clock className="size-4" /> Hazır olma saati:{" "}
            {formatClock(ticket.ready_by)}
          </p>
        )}

        {ticket.state === "AWAITING_ACCEPTANCE" && (
          <div className="flex flex-col gap-2">
            <label
              htmlFor={`ready-${ticket.id}`}
              className="text-sm font-medium"
            >
              Hazır olma saati
            </label>
            <div className="flex gap-2">
              <Input
                id={`ready-${ticket.id}`}
                type="time"
                step={300}
                value={readyTime}
                onChange={(e) => setReadyTime(e.target.value)}
                className="w-32"
                data-testid="ready-time"
              />
              <LoadingButton
                loading={action.isPending}
                disabled={!readyBy.iso}
                onClick={() => {
                  const iso = readyBy.iso
                  if (iso)
                    action.mutate(() => kitchenApi.accept(ticket.id, iso))
                }}
                data-testid="accept-ticket"
              >
                Kabul et
              </LoadingButton>
            </div>
            {readyBy.error && (
              <p
                className="text-xs text-destructive"
                data-testid="ready-time-error"
              >
                {readyBy.error}
              </p>
            )}
            {declining ? (
              <div
                className="flex flex-col gap-2"
                data-testid="decline-reasons"
              >
                <span className="text-sm font-medium">Reddetme nedeni</span>
                <div className="flex flex-wrap gap-2">
                  {DECLINE_REASONS.map((reason) => (
                    <Button
                      key={reason}
                      variant="destructive"
                      size="sm"
                      disabled={action.isPending}
                      onClick={() =>
                        action.mutate(() =>
                          kitchenApi.decline(ticket.id, reason),
                        )
                      }
                      data-testid={`decline-${reason}`}
                    >
                      {reasonLabel(reason)}
                    </Button>
                  ))}
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setDeclining(false)}
                  >
                    Vazgeç
                  </Button>
                </div>
              </div>
            ) : (
              <Button
                variant="outline"
                className="self-start"
                onClick={() => setDeclining(true)}
                data-testid="decline-ticket"
              >
                Reddet
              </Button>
            )}
          </div>
        )}
        {ticket.state === "ACCEPTED" && (
          <LoadingButton
            loading={action.isPending}
            onClick={() => action.mutate(() => kitchenApi.preparing(ticket.id))}
            data-testid="start-preparing"
          >
            Hazırlamaya başla
          </LoadingButton>
        )}
        {ticket.state === "PREPARING" && (
          <LoadingButton
            loading={action.isPending}
            onClick={() => action.mutate(() => kitchenApi.ready(ticket.id))}
            data-testid="mark-ready"
          >
            Hazır
          </LoadingButton>
        )}
      </CardContent>
    </Card>
  )
}
