import { zodResolver } from "@hookform/resolvers/zod"
import { Plus, Trash2 } from "lucide-react"
import { useFieldArray, useForm } from "react-hook-form"

import { Button } from "@/components/ui/button"
import {
  Form,
  FormControl,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  type RestaurantFormInput,
  type RestaurantFormOutput,
  restaurantFormSchema,
} from "@/features/restaurant/menuSchema"

/**
 * Restoran oluşturma ve menü düzenleme için tek form. `editMenuOnly` iken restoran bilgileri
 * salt okunurdur; yalnızca menü satırları değişir (id'ler korunur → PUT menu).
 */
export function RestaurantForm({
  defaultValues,
  editMenuOnly = false,
  submitLabel,
  loading,
  onSubmit,
}: {
  defaultValues: RestaurantFormInput
  editMenuOnly?: boolean
  submitLabel: string
  loading: boolean
  onSubmit: (data: RestaurantFormOutput) => void
}) {
  const form = useForm<RestaurantFormInput, unknown, RestaurantFormOutput>({
    resolver: zodResolver(restaurantFormSchema),
    mode: "onBlur",
    defaultValues,
  })
  const { fields, append, remove } = useFieldArray({
    control: form.control,
    name: "menu",
  })
  const menuError =
    form.formState.errors.menu?.root?.message ??
    form.formState.errors.menu?.message

  return (
    <Form {...form}>
      <form
        onSubmit={form.handleSubmit(onSubmit)}
        className="flex flex-col gap-6"
      >
        <div className="grid gap-4 md:grid-cols-2">
          <FormField
            control={form.control}
            name="name"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Restoran adı</FormLabel>
                <FormControl>
                  <Input
                    data-testid="restaurant-name"
                    disabled={editMenuOnly}
                    {...field}
                  />
                </FormControl>
                <FormMessage className="text-xs" />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="minimum_order_amount"
            render={({ field }) => (
              <FormItem>
                <FormLabel>Minimum sipariş (₺)</FormLabel>
                <FormControl>
                  <Input
                    data-testid="restaurant-minimum"
                    inputMode="decimal"
                    disabled={editMenuOnly}
                    {...field}
                  />
                </FormControl>
                <FormMessage className="text-xs" />
              </FormItem>
            )}
          />
          <FormField
            control={form.control}
            name="address"
            render={({ field }) => (
              <FormItem className="md:col-span-2">
                <FormLabel>Adres</FormLabel>
                <FormControl>
                  <Input
                    data-testid="restaurant-address"
                    disabled={editMenuOnly}
                    {...field}
                  />
                </FormControl>
                <FormMessage className="text-xs" />
              </FormItem>
            )}
          />
        </div>

        <div className="flex flex-col gap-3">
          <h2 className="font-semibold">Menü</h2>
          {fields.map((row, index) => (
            <div
              key={row.id}
              className="flex items-start gap-2"
              data-testid="menu-row"
            >
              <FormField
                control={form.control}
                name={`menu.${index}.name`}
                render={({ field }) => (
                  <FormItem className="flex-1">
                    <FormControl>
                      <Input
                        placeholder="Ürün adı"
                        aria-label="Ürün adı"
                        {...field}
                      />
                    </FormControl>
                    <FormMessage className="text-xs" />
                  </FormItem>
                )}
              />
              <FormField
                control={form.control}
                name={`menu.${index}.price`}
                render={({ field }) => (
                  <FormItem className="w-32">
                    <FormControl>
                      <Input
                        placeholder="Fiyat"
                        aria-label="Fiyat"
                        inputMode="decimal"
                        {...field}
                      />
                    </FormControl>
                    <FormMessage className="text-xs" />
                  </FormItem>
                )}
              />
              <Button
                type="button"
                variant="ghost"
                size="icon"
                onClick={() => remove(index)}
                disabled={fields.length === 1}
                aria-label="Ürünü sil"
              >
                <Trash2 />
              </Button>
            </div>
          ))}
          {menuError && <p className="text-xs text-destructive">{menuError}</p>}
          <Button
            type="button"
            variant="outline"
            className="self-start"
            onClick={() => append({ name: "", price: "" })}
            data-testid="add-menu-row"
          >
            <Plus /> Ürün ekle
          </Button>
        </div>

        <LoadingButton
          type="submit"
          loading={loading}
          className="self-start"
          data-testid="save-restaurant"
        >
          {submitLabel}
        </LoadingButton>
      </form>
    </Form>
  )
}
