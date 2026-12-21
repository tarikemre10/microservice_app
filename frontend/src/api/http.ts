/**
 * Gateway'e (Traefik) giden tüm isteklerin ortak sarmalayıcısı.
 *
 * Arayüz ve API aynı adresten sunulur (`/` → frontend, `/api` → servisler), bu yüzden
 * göreli yol yeterli ve CORS gerekmez. Token localStorage'da tutulur.
 */

export const TOKEN_KEY = "access_token"

export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = "ApiError"
    this.status = status
  }
}

export const getToken = () => localStorage.getItem(TOKEN_KEY)
export const setToken = (token: string) =>
  localStorage.setItem(TOKEN_KEY, token)
export const clearToken = () => localStorage.removeItem(TOKEN_KEY)

// 401 gelince ne yapılacağı (main.tsx login sayfasına yönlendirir); testlerde değiştirilebilir.
let onUnauthorized: () => void = () => {}
export const setUnauthorizedHandler = (handler: () => void) => {
  onUnauthorized = handler
}

type RequestOptions = {
  method?: string
  body?: unknown
  form?: Record<string, string>
  headers?: Record<string, string>
  // Giriş isteği token taşımaz: süresi dolmuş bir token gateway'de 401 aldırırdı (S11).
  anonymous?: boolean
}

/** FastAPI hata gövdesini okunur bir mesaja çevirir (`detail` metin ya da doğrulama listesi). */
export function errorMessage(status: number, body: unknown): string {
  if (status === 429)
    return "Çok fazla istek gönderildi, lütfen biraz bekleyin."
  const detail = (body as { detail?: unknown } | null)?.detail
  if (typeof detail === "string") return detail
  if (Array.isArray(detail) && detail.length > 0) {
    const first = detail[0] as { msg?: string; loc?: unknown[] }
    const field = first.loc?.at(-1)
    return field
      ? `${String(field)}: ${first.msg}`
      : (first.msg ?? "Geçersiz istek.")
  }
  // Gövde JSON değilse cevap servisten değil gateway'den gelmiştir: servis kapalı/yeniden başlıyor.
  if (body === null && [404, 502, 503, 504].includes(status))
    return "Servise şu an ulaşılamıyor, lütfen biraz sonra tekrar deneyin."
  if (status >= 500) return "Sunucuda bir hata oluştu, lütfen tekrar deneyin."
  return `İstek başarısız (${status}).`
}

export async function api<T>(
  path: string,
  options: RequestOptions = {},
): Promise<T> {
  const headers: Record<string, string> = { ...options.headers }
  let body: BodyInit | undefined
  if (options.form) {
    body = new URLSearchParams(options.form)
    headers["Content-Type"] = "application/x-www-form-urlencoded"
  } else if (options.body !== undefined) {
    body = JSON.stringify(options.body)
    headers["Content-Type"] = "application/json"
  }
  const token = options.anonymous ? null : getToken()
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch(`/api${path}`, {
    method: options.method ?? (body ? "POST" : "GET"),
    headers,
    body,
  })
  const text = await response.text()
  let data: unknown = null
  if (text) {
    try {
      data = JSON.parse(text)
    } catch {
      data = null
    }
  }
  if (!response.ok) {
    if (response.status === 401 && token) {
      clearToken()
      onUnauthorized()
    }
    throw new ApiError(response.status, errorMessage(response.status, data))
  }
  return data as T
}
