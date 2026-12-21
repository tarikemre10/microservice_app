/** Restoran oluşturma ve menü düzenleme formlarının doğrulaması (backend kurallarıyla aynı). */
import { z } from "zod"

// "90", "90.5", "90,50" kabul edilir; API'ye "90.50" gider.
const money = (message: string) =>
  z
    .string()
    .trim()
    .transform((v) => v.replace(",", "."))
    .refine((v) => /^\d{1,8}(\.\d{1,2})?$/.test(v), { message })

export const menuItemSchema = z.object({
  id: z.string().optional(),
  name: z.string().trim().min(1, { message: "Ürün adı gerekli" }).max(255),
  price: money("Geçerli bir fiyat girin").refine((v) => Number(v) > 0, {
    message: "Fiyat 0'dan büyük olmalı",
  }),
})

export const menuSchema = z
  .array(menuItemSchema)
  .min(1, { message: "Menüde en az bir ürün olmalı" })
  .superRefine((items, ctx) => {
    const seen = new Map<string, number>()
    items.forEach((item, index) => {
      const key = item.name.trim().toLocaleLowerCase("tr-TR")
      if (seen.has(key))
        ctx.addIssue({
          code: "custom",
          message: "Bu isimde bir ürün zaten var",
          path: [index, "name"],
        })
      else seen.set(key, index)
    })
  })

export const menuFormSchema = z.object({ menu: menuSchema })

export const restaurantFormSchema = z.object({
  name: z.string().trim().min(1, { message: "Restoran adı gerekli" }).max(255),
  address: z.string().trim().min(1, { message: "Adres gerekli" }).max(500),
  minimum_order_amount: money("Geçerli bir tutar girin"),
  menu: menuSchema,
})

export type MenuFormInput = z.input<typeof menuFormSchema>
export type MenuFormOutput = z.output<typeof menuFormSchema>
export type RestaurantFormInput = z.input<typeof restaurantFormSchema>
export type RestaurantFormOutput = z.output<typeof restaurantFormSchema>
