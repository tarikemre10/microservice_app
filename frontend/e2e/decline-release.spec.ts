import { expect, test } from "@playwright/test"

import {
  acceptOrder,
  finishDelivery,
  placeApprovedOrder,
  setAvailable,
  setupWorld,
  signIn,
} from "./setup"

test("restoran siparişi reddeder, müşteri nedeni görür", async ({
  browser,
  request,
}) => {
  const world = await setupWorld(request)
  try {
    const orderId = await placeApprovedOrder(request, world)
    const kitchen = await signIn(browser, world.owner.email)
    const card = kitchen
      .getByTestId("ticket-card")
      .filter({ hasText: orderId.slice(0, 8) })
    await card.getByTestId("decline-ticket").click()
    await card.getByTestId("decline-TOO_BUSY").click()
    await expect(card).toHaveCount(0)

    const customer = await signIn(browser, world.customer.email)
    await customer.goto(`/orders/${orderId}`)
    await expect(customer.getByTestId("decline-reason")).toContainText(
      "Restoran çok yoğun",
    )
  } finally {
    await world.cleanup()
  }
})

test("kurye teslimatı bırakır ve molaya geçer", async ({
  browser,
  request,
}) => {
  const world = await setupWorld(request)
  try {
    await setAvailable(request, world.courier.token, true)
    const orderId = await placeApprovedOrder(request, world)
    await acceptOrder(request, world, orderId)

    const courier = await signIn(browser, world.courier.email)
    await expect(courier.getByTestId("current-delivery")).toBeVisible()
    await courier.getByTestId("release-delivery").click()
    await courier.getByTestId("confirm-release").click()
    await expect(courier.getByTestId("availability")).toHaveText("Müsait değil")
    await expect(courier.getByTestId("no-delivery")).toBeVisible()

    // Clean up: the delivery waits; the courier takes it back and completes it.
    await setAvailable(request, world.courier.token, true)
    await finishDelivery(request, world, orderId)
  } finally {
    await world.cleanup()
  }
})
