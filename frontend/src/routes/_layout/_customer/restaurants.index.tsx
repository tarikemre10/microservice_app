import { useQuery } from "@tanstack/react-query"
import { createFileRoute, Link } from "@tanstack/react-router"
import { ArrowUpRight, MapPin, Search, Store } from "lucide-react"
import { useState } from "react"

import { restaurantsApi } from "@/api/restaurants"
import {
  EmptyState,
  ErrorAlert,
  ListSkeleton,
} from "@/components/Common/QueryState"
import { Card, CardContent, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { formatMoney } from "@/lib/money"

export const Route = createFileRoute("/_layout/_customer/restaurants/")({
  component: Restaurants,
  head: () => ({ meta: [{ title: "Restoranlar – Food Delivery" }] }),
})

const colors = ["#cb4925", "#217761", "#ad6822", "#7e4769"]

function Restaurants() {
  const [search, setSearch] = useState("")
  const { data, isPending, error } = useQuery({
    queryKey: ["restaurants"],
    queryFn: restaurantsApi.list,
  })
  const term = search.trim().toLocaleLowerCase("tr")
  const results =
    data?.filter((r) =>
      `${r.name} ${r.address}`.toLocaleLowerCase("tr").includes(term),
    ) ?? []

  return (
    <div className="flex flex-col gap-6">
      <section className="relative isolate overflow-hidden rounded-3xl bg-[#104d40] p-6 sm:p-9 text-[#fff6df]">
        <img
          src="/pizza.svg"
          alt=""
          className="absolute -z-10 w-40 -right-14 -top-6 sm:w-[44%] sm:-right-[4%] sm:top-1/2 sm:-translate-y-1/2"
        />
        <h1 className="font-serif text-[2.1rem] sm:text-5xl leading-[1.06] tracking-tight">
          Bugün ne
          <br />
          <em className="text-[#ffcf83]">yesek?</em>
        </h1>
        <div className="relative mt-6 sm:w-[58%] max-w-md">
          <Search className="pointer-events-none absolute left-4 top-3.5 size-5 text-[#53655c]" />
          <Input
            aria-label="Restoran veya adres ara"
            type="search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Restoran veya adres ara"
            className="h-12 pl-12 rounded-xl bg-white dark:bg-white text-[#192f29] placeholder:text-[#626e67]"
          />
        </div>
      </section>
      <div className="flex items-center gap-3">
        <h2 className="text-2xl font-bold tracking-tight">Restoranlar</h2>
        {data && (
          <span
            aria-live="polite"
            className="rounded-full bg-muted px-3 py-1 text-sm font-semibold"
          >
            {results.length}
          </span>
        )}
      </div>
      {isPending ? (
        <ListSkeleton />
      ) : error ? (
        <ErrorAlert error={error} />
      ) : results.length === 0 ? (
        <EmptyState>
          {term
            ? "Bu aramayla eşleşen restoran bulunamadı."
            : "Henüz restoran yok."}
        </EmptyState>
      ) : (
        <div className="grid gap-5 grid-cols-[repeat(auto-fill,minmax(min(100%,16rem),1fr))]">
          {results.map((r) => (
            <Link
              key={r.id}
              to="/restaurants/$restaurantId"
              params={{ restaurantId: r.id }}
              data-testid="restaurant-card"
              className="min-w-0 rounded-2xl focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Card className="h-full gap-0 overflow-hidden p-0 transition hover:shadow-md hover:border-primary/40 motion-safe:hover:-translate-y-1">
                <div
                  className="storefront"
                  style={{
                    color: colors[r.name.charCodeAt(0) % colors.length],
                  }}
                >
                  <Store
                    className="size-14 rounded-full bg-white p-3 shadow-sm"
                    strokeWidth={1.7}
                  />
                </div>
                <CardContent className="flex flex-1 flex-col gap-2 p-5">
                  <CardTitle className="text-lg wrap-anywhere">
                    {r.name}
                  </CardTitle>
                  <p className="sm:mb-3 flex gap-1.5 text-sm text-muted-foreground wrap-anywhere">
                    <MapPin className="mt-0.5 size-4 shrink-0" />
                    {r.address}
                  </p>
                  <div className="mt-auto flex items-center justify-between gap-2 border-t pt-4">
                    <span className="text-xs text-muted-foreground">
                      Minimum sipariş{" "}
                      <strong className="block text-base text-foreground">
                        {formatMoney(r.minimum_order_amount)}
                      </strong>
                    </span>
                    <span className="flex items-center gap-1 text-sm font-semibold text-primary">
                      Menü <ArrowUpRight className="size-4" />
                    </span>
                  </div>
                </CardContent>
              </Card>
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
