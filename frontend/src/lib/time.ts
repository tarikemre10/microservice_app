/** Restoranın "hazır olma saati" seçimi: saat alanı ("19:30") ↔ API'nin istediği mutlak zaman. */

const HALF_DAY_MS = 12 * 60 * 60 * 1000

const pad = (n: number) => String(n).padStart(2, "0")

/** Varsayılan değer: şimdiden `minutes` sonrası, 5 dakikaya yukarı yuvarlanmış ("HH:MM"). */
export function defaultReadyTime(now: Date, minutes = 30): string {
  const t = new Date(now.getTime() + minutes * 60_000)
  const rounded = Math.ceil(t.getMinutes() / 5) * 5
  t.setMinutes(rounded, 0, 0) // 60 olursa Date bir sonraki saate taşır
  return `${pad(t.getHours())}:${pad(t.getMinutes())}`
}

export type ReadyBy =
  { iso: string; error?: undefined } | { iso?: undefined; error: string }

/**
 * Bugünün o saatini (tarayıcının saat dilimi) ISO'ya çevirir. Gece yarısını aşan seçim
 * (ör. 23:50'de "00:20") yarına sayılır; kural backend'le aynı: gelecekte, en fazla 24 saat sonra.
 */
export function readyByFromTime(value: string, now: Date): ReadyBy {
  const match = /^(\d{2}):(\d{2})$/.exec(value)
  if (!match) return { error: "Saat seçin" }
  const [h, m] = [Number(match[1]), Number(match[2])]
  if (h > 23 || m > 59) return { error: "Geçersiz saat" }
  const target = new Date(now)
  target.setHours(h, m, 0, 0)
  // Az önce geçmiş bir saat (12 saatten yakın) hata; çok gerideyse ertesi günün saati sayılır.
  // Böylece sonuç her zaman en fazla 24 saat sonradır.
  if (target.getTime() <= now.getTime()) {
    if (now.getTime() - target.getTime() < HALF_DAY_MS)
      return { error: "Hazır olma saati gelecekte olmalı" }
    target.setDate(target.getDate() + 1)
  }
  return { iso: target.toISOString() }
}
