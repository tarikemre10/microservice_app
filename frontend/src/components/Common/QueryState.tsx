import { AlertCircle, type LucideIcon, Utensils } from "lucide-react"

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Skeleton } from "@/components/ui/skeleton"

export function ListSkeleton({ rows = 3 }: { rows?: number }) {
  return (
    <div className="grid gap-3">
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-24 w-full" />
      ))}
    </div>
  )
}

export function ErrorAlert({ error }: { error: unknown }) {
  return (
    <Alert variant="destructive">
      <AlertCircle />
      <AlertTitle>Yüklenemedi</AlertTitle>
      <AlertDescription>
        {error instanceof Error ? error.message : String(error)}
      </AlertDescription>
    </Alert>
  )
}

export function EmptyState({
  children,
  icon: Icon = Utensils,
}: {
  children: React.ReactNode
  icon?: LucideIcon
}) {
  return (
    <div className="rounded-2xl border bg-card py-14 px-6 text-center text-muted-foreground">
      <Icon className="mx-auto mb-4 size-14 rounded-full bg-accent p-4 text-accent-foreground" />
      {children}
    </div>
  )
}
