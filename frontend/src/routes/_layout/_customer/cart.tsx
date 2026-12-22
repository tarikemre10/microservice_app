import { zodResolver } from "@hookform/resolvers/zod"
import { useMutation } from "@tanstack/react-query"
import { createFileRoute, Link, useNavigate } from "@tanstack/react-router"
import { ShoppingBasket, Trash2 } from "lucide-react"
import { useForm } from "react-hook-form"
import { z } from "zod"

import { ordersApi } from "@/api/orders"
import { PageHeader } from "@/components/Common/PageHeader"
import { EmptyState } from "@/components/Common/QueryState"
import { QuantityControl } from "@/components/Restaurants/QuantityControl"
import { Alert, AlertDescription } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import {
  Form,
  FormControl,
  FormDescription,
  FormField,
  FormItem,
  FormLabel,
  FormMessage,
} from "@/components/ui/form"
import { Input } from "@/components/ui/input"
import { LoadingButton } from "@/components/ui/loading-button"
import { useCart } from "@/features/cart/CartProvider"
import {
  MAX_QUANTITY,
  missingForMinimum,
  totalCents,
} from "@/features/cart/cart"
import useCustomToast from "@/hooks/useCustomToast"
import { formatCents, formatMoney, toCents } from "@/lib/money"

const formSchema = z.object({
  delivery_address: z
    .string()
    .trim()
    .min(5, { message: "Teslimat adresini girin" })
    .max(500),
  card_number: z
    .string()
    .transform((v) => v.replace(/[\s-]/g, ""))
    .refine((v) => /^\d{16}$/.test(v), {
      message: "Kart numarası 16 haneden oluşmalı",
    }),
})

type FormInput = z.input<typeof formSchema>
type FormOutput = z.output<typeof formSchema>

export const Route = createFileRoute("/_layout/_customer/cart")({
  component: CartPage,
  head: () => ({ meta: [{ title: "Sepet – Food Delivery" }] }),
})

function CartPage() {
  const { cart, dispatch } = useCart()
  const navigate = useNavigate()
  const { showErrorToast, showSuccessToast } = useCustomToast()
  const form = useForm<FormInput, unknown, FormOutput>({
    resolver: zodResolver(formSchema),
    mode: "onBlur",
    defaultValues: { delivery_address: "", card_number: "" },
  })

  const createOrder = useMutation({
    mutationFn: (data: FormOutput) =>
      ordersApi.create(
        {
          restaurant_id: cart.restaurantId as string,
          line_items: cart.lines.map((l) => ({
            menu_item_id: l.menuItemId,
            quantity: l.quantity,
          })),
          ...data,
        },
        cart.idempotencyKey,
      ),
    onSuccess: (order) => {
      dispatch({ type: "clear" })
      showSuccessToast("Siparişiniz alındı.")
      navigate({ to: "/orders/$orderId", params: { orderId: order.id } })
    },
    onError: (err) => showErrorToast(err.message),
  })

  if (cart.lines.length === 0) {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader title="Sepet" />
        <EmptyState icon={ShoppingBasket}>
          Sepetiniz boş.{" "}
          <Link
            to="/restaurants"
            className="text-primary underline underline-offset-4"
          >
            Restoranlara göz atın
          </Link>
          .
        </EmptyState>
      </div>
    )
  }

  const missing = missingForMinimum(cart)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title="Sepet"
        description={
          <Link
            to="/restaurants/$restaurantId"
            params={{ restaurantId: cart.restaurantId as string }}
            className="underline underline-offset-4"
          >
            {cart.restaurantName}
          </Link>
        }
        action={
          <Button variant="ghost" onClick={() => dispatch({ type: "clear" })}>
            <Trash2 /> Sepeti boşalt
          </Button>
        }
      />
      <div className="grid items-start gap-6 xl:grid-cols-[1fr_380px]">
        <Card className="pt-0">
          <CardContent className="divide-y p-0">
            {cart.lines.map((line) => (
              <div
                key={line.menuItemId}
                className="flex items-center justify-between gap-2 px-4 sm:px-6 py-5"
                data-testid="cart-line"
              >
                <div>
                  <div className="font-semibold wrap-anywhere">{line.name}</div>
                  <div className="text-sm text-muted-foreground">
                    {formatMoney(line.price)} × {line.quantity} ={" "}
                    {formatCents(toCents(line.price) * line.quantity)}
                  </div>
                </div>
                <QuantityControl
                  label={line.name}
                  quantity={line.quantity}
                  canAdd={line.quantity < MAX_QUANTITY}
                  onAdd={() =>
                    dispatch({
                      type: "add",
                      restaurant: {
                        id: cart.restaurantId as string,
                        name: cart.restaurantName as string,
                        minimumOrderAmount: cart.minimumOrderAmount,
                      },
                      item: {
                        id: line.menuItemId,
                        name: line.name,
                        price: line.price,
                      },
                    })
                  }
                  onRemove={() =>
                    dispatch({ type: "decrement", menuItemId: line.menuItemId })
                  }
                />
              </div>
            ))}
            <div className="flex justify-between mx-4 mt-2 rounded-xl bg-muted px-4 py-4 text-lg font-bold">
              <span>Toplam</span>
              <span data-testid="cart-total">
                {formatCents(totalCents(cart))}
              </span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Teslimat ve ödeme</CardTitle>
          </CardHeader>
          <CardContent>
            <Form {...form}>
              <form
                onSubmit={form.handleSubmit((data) => createOrder.mutate(data))}
                className="flex flex-col gap-4"
              >
                <FormField
                  control={form.control}
                  name="delivery_address"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Teslimat adresi</FormLabel>
                      <FormControl>
                        <Input
                          data-testid="address-input"
                          placeholder="Mahalle, sokak, no"
                          {...field}
                        />
                      </FormControl>
                      <FormMessage className="text-xs" />
                    </FormItem>
                  )}
                />
                <FormField
                  control={form.control}
                  name="card_number"
                  render={({ field }) => (
                    <FormItem>
                      <FormLabel>Kart numarası</FormLabel>
                      <FormControl>
                        <Input
                          data-testid="card-input"
                          inputMode="numeric"
                          autoComplete="cc-number"
                          placeholder="4111 1111 1111 1111"
                          {...field}
                        />
                      </FormControl>
                      <FormDescription className="text-xs">
                        Yalnızca son 4 hane saklanır. Deneme: …0002 reddedilir.
                      </FormDescription>
                      <FormMessage className="text-xs" />
                    </FormItem>
                  )}
                />
                {missing > 0 && (
                  <Alert data-testid="minimum-warning">
                    <AlertDescription>
                      Minimum sipariş tutarı{" "}
                      {formatMoney(cart.minimumOrderAmount)}.{" "}
                      {formatCents(missing)} daha ekleyin.
                    </AlertDescription>
                  </Alert>
                )}
                <LoadingButton
                  type="submit"
                  loading={createOrder.isPending}
                  disabled={missing > 0}
                  data-testid="place-order"
                >
                  Siparişi ver · {formatCents(totalCents(cart))}
                </LoadingButton>
              </form>
            </Form>
          </CardContent>
        </Card>
      </div>
    </div>
  )
}
