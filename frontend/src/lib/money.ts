/**
 * Para hesapları kuruş (tam sayı) üzerinden yapılır: API fiyatları metin olarak verir
 * ("90.50") ve 0.1 + 0.2 gibi kayan nokta hataları toplamı bozmasın.
 */

export function toCents(amount: string | number): number {
  const [whole, fraction = ""] = String(amount).trim().split(".")
  const sign = whole.startsWith("-") ? -1 : 1
  const cents =
    Math.abs(Number(whole)) * 100 + Number(fraction.padEnd(2, "0").slice(0, 2))
  return sign * cents
}

const formatter = new Intl.NumberFormat("tr-TR", {
  style: "currency",
  currency: "TRY",
})

export function formatMoney(
  amount: string | number | null | undefined,
): string {
  if (amount === null || amount === undefined || amount === "") return "–"
  return formatter.format(toCents(amount) / 100)
}

export function formatCents(cents: number): string {
  return formatter.format(cents / 100)
}
