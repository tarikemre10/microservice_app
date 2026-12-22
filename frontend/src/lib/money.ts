/**
 * Money is calculated in cents (integers): the API sends prices as strings ("90.50") and
 * floating point errors like 0.1 + 0.2 must not break totals.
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
