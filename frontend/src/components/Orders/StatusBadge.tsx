import type { StatusOut } from "@/api/orderHistory"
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

export function StatusBadge({ status }: { status: StatusOut }) {
  return (
    <Badge
      data-testid="order-status"
      data-status={status.code}
      className={cn("border-transparent", TONES[statusTone(status.code)])}
    >
      {status.label}
    </Badge>
  )
}
