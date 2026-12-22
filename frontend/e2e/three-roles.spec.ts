import { type Browser, expect, type Page, test } from "@playwright/test"

import { PASSWORD, setupWorld } from "./setup"

async function signIn(browser: Browser, email: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage()
  await page.goto("/login")
  await page.getByTestId("email-input").fill(email)
  await page.getByTestId("password-input").fill(PASSWORD)
  await page.getByRole("button", { name: "Giriş yap" }).click()
  await expect(page).not.toHaveURL(/\/login/)
  return page
}

const status = (page: Page, label: string | RegExp) =>
  expect(
    page.getByTestId("order-status").filter({ hasText: label }).first(),
  ).toBeVisible()

test("üç rol bir siparişi arayüzden teslim eder", async ({
  browser,
  request,
}) => {
  const world = await setupWorld(request)
  try {
    const kitchen = await signIn(browser, world.owner.email)
    await expect(kitchen).toHaveURL(/\/kitchen$/)
    const courier = await signIn(browser, world.courier.email)
    await expect(courier).toHaveURL(/\/courier$/)
    await courier.getByTestId("toggle-availability").click()
    await expect(courier.getByTestId("availability")).toHaveText("Müsait")

    // Customer: restaurant -> menu -> cart -> order
    const customer = await signIn(browser, world.customer.email)
    await expect(customer).toHaveURL(/\/restaurants$/)
    await customer
      .getByTestId("restaurant-card")
      .filter({ hasText: world.restaurantName })
      .click()
    const add = (name: string) =>
      customer
        .getByTestId("menu-item")
        .filter({ hasText: name })
        .getByRole("button", { name: /bir ekle/ })
        .click()
    await add("Lahmacun")
    await add("Lahmacun")
    await add("Ayran")
    await customer.getByRole("link", { name: /Sepete git/ }).click()
    await expect(customer.getByTestId("cart-total")).toHaveText("₺200,00")
    await customer
      .getByTestId("address-input")
      .fill("Yıldız Teknik Üniversitesi, Davutpaşa")
    await customer.getByTestId("card-input").fill("4111 1111 1111 1111")
    await customer.getByTestId("place-order").click()
    await expect(customer).toHaveURL(/\/orders\/[0-9a-f-]+$/)
    await status(customer, "Restoranın onayı bekleniyor")

    // Restaurant: notification, accept, prepare
    await expect(kitchen.getByText("Yeni sipariş")).toBeVisible()
    const ticket = kitchen.getByTestId("ticket-card").first()
    await ticket.getByTestId("accept-ticket").click()
    await status(customer, "Restoran kabul etti")

    // Courier: assigned, but cannot pick up before the restaurant marks it ready. If an old
    // unfinished delivery exists in the stack, the first available courier gets it: fail with a
    // clear message.
    await expect(
      courier.getByTestId("current-delivery"),
      "teslimat bu testin restoranına ait olmalı (eski teslimat varsa: make clean && make up)",
    ).toContainText(world.restaurantName)
    await expect(courier.getByTestId("pickup")).toBeDisabled()

    await ticket.getByTestId("start-preparing").click()
    await status(customer, "Hazırlanıyor")
    await ticket.getByTestId("mark-ready").click()
    await status(customer, /^Hazır/)

    await expect(courier.getByTestId("pickup")).toBeEnabled()
    await courier.getByTestId("pickup").click()
    await status(customer, "Yolda")
    await courier.getByTestId("deliver").click()
    await expect(courier.getByTestId("delivery-history-row")).toHaveCount(1)

    await status(customer, "Teslim edildi")
    await expect(customer.getByTestId("courier")).toHaveText(
      `Kurye: ${world.courier.name}`,
    )
    await expect(customer.getByTestId("timeline").locator("li")).toHaveCount(9)
  } finally {
    await world.cleanup()
  }
})
