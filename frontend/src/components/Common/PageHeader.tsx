import type { ReactNode } from "react"

export function PageHeader({
  title,
  description,
  action,
}: {
  title: string
  description?: ReactNode
  action?: ReactNode
}) {
  return (
    <div className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight wrap-anywhere">
          {title}
        </h1>
        {description && (
          <p className="mt-2 text-sm sm:text-base text-muted-foreground wrap-anywhere">
            {description}
          </p>
        )}
      </div>
      {action}
    </div>
  )
}
