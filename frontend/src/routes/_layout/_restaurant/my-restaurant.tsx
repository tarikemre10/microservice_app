import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { createFileRoute } from "@tanstack/react-router"
import { Info } from "lucide-react"

import { ApiError } from "@/api/http"
import { myRestaurantApi, type RestaurantDetail } from "@/api/restaurants"
import { PageHeader } from "@/components/Common/PageHeader"
import { ErrorAlert, ListSkeleton } from "@/components/Common/QueryState"
import { RestaurantForm } from "@/components/Kitchen/RestaurantForm"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Card, CardContent } from "@/components/ui/card"
import type { RestaurantFormOutput } from "@/features/restaurant/menuSchema"
import { myRestaurantQuery } from "@/features/restaurant/queries"
import useCustomToast from "@/hooks/useCustomToast"

export const Route = createFileRoute("/_layout/_restaurant/my-restaurant")({
  component: MyRestaurant,
  head: () => ({ meta: [{ title: "Restoranım – Food Delivery" }] }),
})

const EMPTY = {
  name: "",
  address: "",
  minimum_order_amount: "0",
  menu: [{ name: "", price: "" }],
}

const toForm = (r: RestaurantDetail) => ({
  name: r.name,
  address: r.address,
  minimum_order_amount: r.minimum_order_amount,
  menu: r.menu.map((m) => ({ id: m.id, name: m.name, price: m.price })),
})

function MyRestaurant() {
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()
  const restaurant = useQuery(myRestaurantQuery)

  const save = useMutation({
    mutationFn: (data: RestaurantFormOutput) =>
      restaurant.data
        ? myRestaurantApi.reviseMenu(restaurant.data.id, data.menu)
        : myRestaurantApi.create(data),
    onSuccess: (saved) => {
      queryClient.setQueryData(myRestaurantQuery.queryKey, saved)
      queryClient.invalidateQueries({ queryKey: ["restaurants"] })
      showSuccessToast(
        restaurant.data ? "Menü güncellendi." : "Restoranınız oluşturuldu.",
      )
    },
    onError: (err) => showErrorToast(err.message),
  })

  if (restaurant.isPending) return <ListSkeleton />
  const notFound =
    restaurant.error instanceof ApiError && restaurant.error.status === 404
  if (restaurant.error && !notFound)
    return <ErrorAlert error={restaurant.error} />

  const existing = restaurant.data
  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Restoranım"
        description={
          existing
            ? "Menüye ürün ekleyebilir, ürün adlarını ve fiyatları değiştirebilirsiniz."
            : "Sipariş alabilmek için önce restoranınızı ve menünüzü oluşturun."
        }
      />
      <Alert>
        <Info />
        <AlertDescription>
          Değişiklikler birkaç saniye içinde müşterilere ve sipariş servisine
          yansır.
        </AlertDescription>
      </Alert>
      <Card>
        <CardContent>
          <RestaurantForm
            // After saving, the form is rebuilt from the menu returned by the server (with ids).
            key={
              existing
                ? `edit-${existing.menu.map((m) => m.id).join()}`
                : "create"
            }
            defaultValues={existing ? toForm(existing) : EMPTY}
            editMenuOnly={Boolean(existing)}
            submitLabel={existing ? "Menüyü kaydet" : "Restoranı oluştur"}
            loading={save.isPending}
            onSubmit={(data) => save.mutate(data)}
          />
        </CardContent>
      </Card>
    </div>
  )
}
