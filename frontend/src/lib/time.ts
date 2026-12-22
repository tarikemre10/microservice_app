/** Ready time picker: time field ("19:30") <-> the absolute time the API expects. */

const HALF_DAY_MS = 12 * 60 * 60 * 1000

const pad = (n: number) => String(n).padStart(2, "0")

/** Default value: `minutes` from now, rounded up to 5 minutes ("HH:MM"). */
export function defaultReadyTime(now: Date, minutes = 30): string {
  const t = new Date(now.getTime() + minutes * 60_000)
  const rounded = Math.ceil(t.getMinutes() / 5) * 5
  t.setMinutes(rounded, 0, 0) // Date rolls 60 over into the next hour
  return `${pad(t.getHours())}:${pad(t.getMinutes())}`
}

export type ReadyBy =
  { iso: string; error?: undefined } | { iso?: undefined; error: string }

/**
 * Converts today's time (browser time zone) to ISO. A choice past midnight (e.g. "00:20" at
 * 23:50) counts as tomorrow; same rule as the backend: in the future, at most 24 hours ahead.
 */
export function readyByFromTime(value: string, now: Date): ReadyBy {
  const match = /^(\d{2}):(\d{2})$/.exec(value)
  if (!match) return { error: "Saat seçin" }
  const [h, m] = [Number(match[1]), Number(match[2])]
  if (h > 23 || m > 59) return { error: "Geçersiz saat" }
  const target = new Date(now)
  target.setHours(h, m, 0, 0)
  // A time that just passed (less than 12 hours ago) is an error; one far behind means tomorrow, so
  // the result is always at most 24 hours ahead.
  if (target.getTime() <= now.getTime()) {
    if (now.getTime() - target.getTime() < HALF_DAY_MS)
      return { error: "Hazır olma saati gelecekte olmalı" }
    target.setDate(target.getDate() + 1)
  }
  return { iso: target.toISOString() }
}
