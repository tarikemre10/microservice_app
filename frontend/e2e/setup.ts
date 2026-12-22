/** Test data is created through the API; the UI test only drives the screens. */
import type { APIRequestContext, Browser, Page } from "@playwright/test"
import { expect } from "@playwright/test"

export const PASSWORD = "E2eTest1234!"
const SEED_COURIERS = ["ali.kurye@example.com", "zeynep.kurye@example.com"]

/** Retries after `Retry-After` on 429 (login rate limit). */
async function call(
  request: APIRequestContext,
  method: "get" | "post" | "put",
  url: string,
  options: Parameters<APIRequestContext["post"]>[1] = {},
) {
  for (;;) {
    const response = await request[method](`/api${url}`, options)
    if (response.status() !== 429) return response
    const wait = Number(response.headers()["retry-after"] ?? "5")
    await new Promise((r) => setTimeout(r, wait * 1000))
  }
}

async function login(
  request: APIRequestContext,
  email: string,
  password = PASSWORD,
) {
  const response = await call(request, "post", "/auth/login", {
    form: { username: email, password },
  })
  return response.ok() ? ((await response.json()).access_token as string) : null
}

/** Signs in through the login form; on 429 waits `Retry-After` and submits again. */
export async function signIn(browser: Browser, email: string): Promise<Page> {
  const page = await (await browser.newContext()).newPage()
  await page.goto("/login")
  await page.getByTestId("email-input").fill(email)
  await page.getByTestId("password-input").fill(PASSWORD)
  for (;;) {
    const [response] = await Promise.all([
      page.waitForResponse((r) => r.url().endsWith("/api/auth/login")),
      page.getByRole("button", { name: "Giriş yap" }).click(),
    ])
    if (response.status() !== 429) break
    const wait = Number(response.headers()["retry-after"] ?? "5")
    await page.waitForTimeout(wait * 1000)
  }
  await expect(page).not.toHaveURL(/\/login/)
  return page
}

const auth = (token: string) => ({ Authorization: `Bearer ${token}` })

async function register(
  request: APIRequestContext,
  role: string,
  name: string,
  suffix: string,
) {
  const email = `ui-${role}-${suffix}@example.com`
  const response = await call(request, "post", "/auth/register", {
    data: { email, password: PASSWORD, full_name: name, role },
  })
  expect(response.status(), await response.text()).toBe(201)
  const token = await login(request, email)
  if (!token) throw new Error(`giriş başarısız: ${email}`)
  return { email, name, token }
}

/** Waits for a replica created by an event (profile, restaurant copy). */
async function until200(
  request: APIRequestContext,
  url: string,
  token: string,
) {
  await expect
    .poll(
      async () =>
        (await call(request, "get", url, { headers: auth(token) })).status(),
      {
        timeout: 30_000,
      },
    )
    .toBe(200)
}

export async function setupWorld(request: APIRequestContext) {
  const suffix = Math.random().toString(36).slice(2, 10)

  // Send the delivery to the test courier: put seed couriers on a break (returns the ones to
  // restore).
  const restore: string[] = []
  for (const email of SEED_COURIERS) {
    const token = await login(request, email, "Demo1234!")
    if (!token) continue
    const me = await call(request, "get", "/delivery/couriers/me", {
      headers: auth(token),
    })
    if (me.ok() && (await me.json()).available) {
      await call(request, "put", "/delivery/couriers/me/availability", {
        headers: auth(token),
        data: { available: false },
      })
      restore.push(token)
    }
  }

  const owner = await register(
    request,
    "restaurant",
    `UI Sahip ${suffix}`,
    suffix,
  )
  const restaurantName = `UI Lokanta ${suffix}`
  const created = await call(request, "post", "/restaurants", {
    headers: auth(owner.token),
    data: {
      name: restaurantName,
      address: "Davutpaşa, Esenler",
      minimum_order_amount: "0",
      menu: [
        { name: "Lahmacun", price: "90.00" },
        { name: "Ayran", price: "20.00" },
      ],
    },
  })
  expect(created.status(), await created.text()).toBe(201)

  const customer = await register(
    request,
    "customer",
    `UI Müşteri ${suffix}`,
    suffix,
  )
  await until200(request, "/consumers/me", customer.token)
  const courier = await register(
    request,
    "courier",
    `UI Kurye ${suffix}`,
    suffix,
  )
  await until200(request, "/delivery/couriers/me", courier.token)

  // After the test: the test courier goes on a break (so later runs do not get deliveries) and seed
  // couriers come back.
  const restoreCouriers = async () => {
    await call(request, "put", "/delivery/couriers/me/availability", {
      headers: auth(courier.token),
      data: { available: false },
    })
    for (const token of restore)
      await call(request, "put", "/delivery/couriers/me/availability", {
        headers: auth(token),
        data: { available: true },
      })
  }
  const restaurant = (await created.json()) as {
    id: string
    menu: { id: string; name: string }[]
  }
  return {
    owner,
    customer,
    courier,
    restaurantName,
    restaurant,
    cleanup: restoreCouriers,
  }
}

type World = Awaited<ReturnType<typeof setupWorld>>

/** Places an order through the API and waits until the Create Order Saga approved it. */
export async function placeApprovedOrder(
  request: APIRequestContext,
  world: World,
) {
  const body = {
    restaurant_id: world.restaurant.id,
    line_items: [{ menu_item_id: world.restaurant.menu[0].id, quantity: 1 }],
    delivery_address: "Yıldız Teknik Üniversitesi",
    card_number: "4111111111111111",
  }
  let orderId = ""
  // Order learns about the restaurant via an event: 404 until the copy exists.
  await expect
    .poll(
      async () => {
        const response = await call(request, "post", "/orders", {
          headers: auth(world.customer.token),
          data: body,
        })
        if (response.status() === 201) orderId = (await response.json()).id
        return response.status()
      },
      { timeout: 30_000 },
    )
    .toBe(201)
  await expect
    .poll(
      async () => {
        const response = await call(request, "get", `/orders/${orderId}`, {
          headers: auth(world.customer.token),
        })
        return (await response.json()).state
      },
      { timeout: 30_000 },
    )
    .toBe("APPROVED")
  return orderId
}

const ticketVisible = async (
  request: APIRequestContext,
  token: string,
  orderId: string,
) => {
  const response = await call(request, "get", "/kitchen/tickets", {
    headers: auth(token),
  })
  const tickets = (await response.json()) as { id: string }[]
  return tickets.some((t) => t.id === orderId)
}

/** The restaurant accepts the order through the API (the ticket appears a moment later). */
export async function acceptOrder(
  request: APIRequestContext,
  world: World,
  orderId: string,
) {
  await expect
    .poll(() => ticketVisible(request, world.owner.token, orderId), {
      timeout: 30_000,
    })
    .toBe(true)
  const readyBy = new Date(Date.now() + 30 * 60_000).toISOString()
  const response = await call(
    request,
    "post",
    `/kitchen/tickets/${orderId}/accept`,
    { headers: auth(world.owner.token), data: { ready_by: readyBy } },
  )
  expect(response.status(), await response.text()).toBe(200)
}

/** Takes the courier's delivery to the end so no unfinished delivery is left behind. */
export async function finishDelivery(
  request: APIRequestContext,
  world: World,
  orderId: string,
) {
  const owner = { headers: auth(world.owner.token) }
  const courier = { headers: auth(world.courier.token) }
  await call(request, "post", `/kitchen/tickets/${orderId}/preparing`, owner)
  await call(request, "post", `/kitchen/tickets/${orderId}/ready`, owner)
  await expect
    .poll(
      async () => {
        const response = await call(
          request,
          "post",
          `/delivery/deliveries/${orderId}/pickup`,
          courier,
        )
        return response.status()
      },
      { timeout: 30_000 },
    )
    .toBe(200)
  const delivered = await call(
    request,
    "post",
    `/delivery/deliveries/${orderId}/deliver`,
    courier,
  )
  expect(delivered.status(), await delivered.text()).toBe(200)
}

export async function setAvailable(
  request: APIRequestContext,
  token: string,
  available: boolean,
) {
  await call(request, "put", "/delivery/couriers/me/availability", {
    headers: auth(token),
    data: { available },
  })
}
