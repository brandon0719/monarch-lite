import { useState, type PointerEvent } from 'react'
import type { ReportCategory } from '../api'
import { categoryColor, NEUTRAL } from '../colors'
import { formatCents, formatPct } from '../format'
import { topWithOther } from '../spending'

const point = (angle: number) => `${100 * Math.sin(angle)},${-100 * Math.cos(angle)}`

export default function CategoryPie({ categories }: { categories: ReportCategory[] }) {
  const [active, setActive] = useState<string | number | null>(null)
  const refunds = categories.filter((c) => c.spent_cents < 0)
  const rows = topWithOther(categories.filter((c) => c.spent_cents > 0).map((c) => ({
    category_id: c.category_id, name: c.name, cents: c.spent_cents,
  })))
  const total = rows.reduce((sum, r) => sum + r.cents, 0)
  let angle = 0
  const slices = rows.map((row) => {
    const share = row.cents / total
    const start = angle
    angle += share * 2 * Math.PI
    const mid = (start + angle) / 2
    const radius = rows.length === 1 ? 0 : 64
    const category = categories.find((c) => c.category_id === row.category_id)
    const color = row.category_id !== null && category?.bucket
      ? categoryColor({ id: row.category_id, bucket: category.bucket }) : NEUTRAL
    return {
      key: row.category_id ?? row.name,
      ...row, color, share, percent: share < 0.005 ? '<1%' : formatPct(Math.round(share * 100)),
      path: `M0,0 L${point(start)} A100,100 0 ${share > 0.5 ? 1 : 0} 1 ${point(angle)} Z`,
      x: radius * Math.sin(mid), y: -radius * Math.cos(mid),
    }
  })
  const activeSlice = slices.find((s) => s.key === active)
  const pointerProps = (key: string | number) => ({
    onPointerEnter: () => setActive(key),
    onPointerLeave: (e: PointerEvent) => {
      // Lifting a finger fires pointerleave, which would hide the tooltip immediately.
      if (e.pointerType !== 'touch') setActive(null)
    },
  })

  return (
    <>
      {slices.length === 0 ? <p className="muted">No spending to show this month.</p> : (
        <div className="rp-pie">
          <div className="rp-pie-plot">
            <svg viewBox="-101 -101 202 202" role="img" aria-label="Share of positive category totals, clockwise from the top in legend order">
              {slices.map((s) => (
                <g key={s.key} {...pointerProps(s.key)} className={activeSlice && activeSlice.key !== s.key ? 'dim' : undefined}>
                  {slices.length === 1 ? <circle r="100" fill={s.color} /> : <path d={s.path} fill={s.color} />}
                  {s.share >= 0.1 && <text x={s.x} y={s.y} textAnchor="middle" dominantBaseline="central">{s.percent}</text>}
                </g>
              ))}
            </svg>
            {activeSlice && (
              <div className="nwc-tip" style={{
                left: `${(activeSlice.x + 101) / 202 * 100}%`,
                top: `${(activeSlice.y + 101) / 202 * 100}%`,
              }} data-side={activeSlice.x > 0 ? 'left' : 'right'} aria-hidden="true">
                <b>{activeSlice.name}</b>
                <span>{formatCents(activeSlice.cents)} · {activeSlice.percent}</span>
              </div>
            )}
          </div>
          <ol className="rp-legend" aria-label="Categories clockwise from the top">
            {slices.map((s) => (
              <li key={s.key} {...pointerProps(s.key)}>
                <span><i className="sw" style={{ background: s.color }} />{s.name}</span>
                <span className="num">{formatCents(s.cents)}</span>
                <span className="num muted">{s.percent}</span>
              </li>
            ))}
          </ol>
        </div>
      )}
      {refunds.length > 0 && (
        <p className="muted sp-note">Net refunds reduce total spent and are left out of the pie.{' '}
          {refunds.map((c) => `${c.name} (${formatCents(c.spent_cents)})`).join(', ')}
        </p>
      )}
    </>
  )
}
