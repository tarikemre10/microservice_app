import { Link } from "@tanstack/react-router"
import { UtensilsCrossed } from "lucide-react"

import { cn } from "@/lib/utils"

interface LogoProps {
  variant?: "full" | "icon" | "responsive"
  className?: string
  asLink?: boolean
}

export function Logo({
  variant = "full",
  className,
  asLink = true,
}: LogoProps) {
  const content = (
    <span
      className={cn(
        "flex items-center gap-2 font-semibold text-primary",
        className,
      )}
    >
      <UtensilsCrossed className="size-9 shrink-0 bg-[#cd431d] text-white rounded-xl p-2" />
      {variant !== "icon" && (
        <span
          className={cn(
            "text-foreground text-xl font-bold tracking-tight",
            variant === "responsive" && "group-data-[collapsible=icon]:hidden",
          )}
        >
          Food Delivery
        </span>
      )}
    </span>
  )
  return asLink ? <Link to="/">{content}</Link> : content
}
