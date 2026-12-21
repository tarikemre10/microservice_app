import { createFileRoute } from "@tanstack/react-router"
import { ChefHat } from "lucide-react"

import { PageHeader } from "@/components/Common/PageHeader"
import { requireRole } from "@/lib/guards"

// Aşama 14'te doldurulacak.
export const Route = createFileRoute("/_layout/kitchen")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["restaurant"]),
  component: Placeholder,
  head: () => ({ meta: [{ title: "Mutfak – Food Delivery" }] }),
})

function Placeholder() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Mutfak" />
      <div className="rounded-lg border border-dashed p-10 text-center text-muted-foreground">
        <ChefHat className="mx-auto mb-3 size-10" />
        Restoranınıza gelen siparişleri kabul etme ve hazırlık ekranı yakında
        burada.
      </div>
    </div>
  )
}
