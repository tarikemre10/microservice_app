import { Minus, Plus } from "lucide-react"

import { Button } from "@/components/ui/button"

export function QuantityControl({
  quantity,
  onAdd,
  onRemove,
  canAdd = true,
  label,
}: {
  quantity: number
  onAdd: () => void
  onRemove: () => void
  canAdd?: boolean
  label: string
}) {
  return (
    <div className="flex items-center gap-2">
      <Button
        variant="outline"
        size="icon"
        className="size-9 rounded-full"
        onClick={onRemove}
        disabled={quantity === 0}
        aria-label={`${label}: bir azalt`}
      >
        <Minus />
      </Button>
      <span className="w-6 text-center tabular-nums" data-testid="quantity">
        {quantity}
      </span>
      <Button
        size="icon"
        className="size-9 rounded-full"
        onClick={onAdd}
        disabled={!canAdd}
        aria-label={`${label}: bir ekle`}
      >
        <Plus />
      </Button>
    </div>
  )
}
