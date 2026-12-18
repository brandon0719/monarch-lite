import type { SpendingRow } from './api'

const TOP_N = 6

/** Top rows by spend, the remainder folded into one "Other" row. */
export function topWithOther(rows: SpendingRow[]): SpendingRow[] {
  const sorted = [...rows].sort((a, b) => b.cents - a.cents)
  if (sorted.length <= TOP_N) return sorted
  const rest = sorted.slice(TOP_N).reduce((sum, r) => sum + r.cents, 0)
  return [...sorted.slice(0, TOP_N), { category_id: null, name: 'Other', cents: rest }]
}
