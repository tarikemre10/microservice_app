import { createFileRoute } from "@tanstack/react-router"
import { Bike } from "lucide-react"

import { PageHeader } from "@/components/Common/PageHeader"
import { requireRole } from "@/lib/guards"

// Aşama 14'te doldurulacak.
export const Route = createFileRoute("/_layout/courier")({
  beforeLoad: ({ context }) => requireRole(context.queryClient, ["courier"]),
  component: Placeholder,
  head: () => ({ meta: [{ title: "Teslimatlar – Food Delivery" }] }),
})

function Placeholder() {
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title="Teslimatlar" />
      <div className="rounded-lg border border-dashed p-10 text-center text-muted-foreground">
        <Bike className="mx-auto mb-3 size-10" />
        Size atanan teslimatları alma ve teslim etme ekranı yakında burada.
      </div>
    </div>
  )
}
