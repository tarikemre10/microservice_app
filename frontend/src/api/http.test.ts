import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import {
  ApiError,
  api,
  errorMessage,
  setUnauthorizedHandler,
  TOKEN_KEY,
} from "./http"

const store = new Map<string, string>()
const fakeStorage = {
  getItem: (k: string) => store.get(k) ?? null,
  setItem: (k: string, v: string) => store.set(k, v),
  removeItem: (k: string) => store.delete(k),
}

function respond(status: number, body: unknown) {
  return vi.fn(
    async () =>
      new Response(body === null ? "" : JSON.stringify(body), { status }),
  )
}

beforeEach(() => {
  store.clear()
  vi.stubGlobal("localStorage", fakeStorage)
})
afterEach(() => vi.unstubAllGlobals())

describe("errorMessage", () => {
  it("reads FastAPI detail strings and validation lists", () => {
    expect(errorMessage(404, { detail: "Restoran bulunamadı." })).toBe(
      "Restoran bulunamadı.",
    )
    expect(
      errorMessage(422, {
        detail: [{ loc: ["body", "card_number"], msg: "geçersiz" }],
      }),
    ).toBe("card_number: geçersiz")
    expect(errorMessage(429, null)).toContain("Çok fazla istek")
    expect(errorMessage(500, null)).toContain("Sunucuda")
  })
})

describe("api", () => {
  it("sends the token and JSON body under /api", async () => {
    store.set(TOKEN_KEY, "t-1")
    const fetchMock = respond(201, { id: "o1" })
    vi.stubGlobal("fetch", fetchMock)
    const result = await api<{ id: string }>("/orders", {
      body: { a: 1 },
      headers: { "Idempotency-Key": "k" },
    })
    expect(result.id).toBe("o1")
    const [url, init] = fetchMock.mock.calls[0] as unknown as [
      string,
      RequestInit,
    ]
    expect(url).toBe("/api/orders")
    expect(init.method).toBe("POST")
    expect(init.headers).toMatchObject({
      Authorization: "Bearer t-1",
      "Idempotency-Key": "k",
      "Content-Type": "application/json",
    })
  })

  it("does not send the token on anonymous requests", async () => {
    store.set(TOKEN_KEY, "expired")
    const fetchMock = respond(200, { access_token: "x" })
    vi.stubGlobal("fetch", fetchMock)
    await api("/auth/login", {
      form: { username: "a", password: "b" },
      anonymous: true,
    })
    const init = (
      fetchMock.mock.calls[0] as unknown as [string, RequestInit]
    )[1]
    expect(init.headers).not.toHaveProperty("Authorization")
  })

  it("clears the token and notifies on 401", async () => {
    store.set(TOKEN_KEY, "t-1")
    const handler = vi.fn()
    setUnauthorizedHandler(handler)
    vi.stubGlobal("fetch", respond(401, { detail: "Geçersiz token." }))
    await expect(api("/auth/me")).rejects.toMatchObject({ status: 401 })
    expect(store.has(TOKEN_KEY)).toBe(false)
    expect(handler).toHaveBeenCalledOnce()
  })

  it("throws ApiError with the server message", async () => {
    vi.stubGlobal(
      "fetch",
      respond(409, { detail: "Bu e-posta zaten kayıtlı." }),
    )
    const error = await api("/auth/register", { body: {} }).catch((e) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error.message).toBe("Bu e-posta zaten kayıtlı.")
  })
})

describe("gateway cevapları", () => {
  it("JSON olmayan 404/503 servise ulaşılamadığını söyler", () => {
    expect(errorMessage(503, null)).toMatch(/ulaşılamıyor/)
    expect(errorMessage(404, null)).toMatch(/ulaşılamıyor/)
  })
  it("servisin kendi 404'ü (detail) olduğu gibi kalır", () => {
    expect(errorMessage(404, { detail: "Ticket bulunamadı." })).toBe(
      "Ticket bulunamadı.",
    )
  })
})
