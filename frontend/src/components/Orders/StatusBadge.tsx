import { Badge } from "@/components/ui/badge"
import { type StatusTone, statusTone } from "@/lib/format"
import { cn } from "@/lib/utils"

const TONES: Record<StatusTone, string> = {
  pending:
    "bg-amber-100 text-amber-900 dark:bg-amber-900/40 dark:text-amber-200",
  active: "bg-sky-100 text-sky-900 dark:bg-sky-900/40 dark:text-sky-200",
  success:
    "bg-emerald-100 text-emerald-900 dark:bg-emerald-900/40 dark:text-emerald-200",
  failed: "bg-red-100 text-red-900 dark:bg-red-900/40 dark:text-red-200",
}

/** Status badge. Without `tone` it is derived from the order status code (Order History). */
export function StatusBadge({
  status,
  testId = "order-status",
}: {
  status: { code: string; label: string; tone?: StatusTone }
  testId?: string
}) {
  return (
    <Badge
      data-testid={testId}
      data-status={status.code}
      className={cn(
        "border-transparent rounded-full py-1 px-3 font-semibold whitespace-normal before:size-1.5 before:rounded-full before:bg-current before:shrink-0",
        TONES[status.tone ?? statusTone(status.code)],
      )}
    >
      {status.label}
    </Badge>
  )
}
