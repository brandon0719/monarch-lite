import { useState, type PointerEvent } from 'react'
import type { ReportMonth } from '../api'
import { formatCents, formatDate } from '../format'

const W = 600
const H = 220

export default function RunningTotalChart({ points }: { points: ReportMonth['running'] }) {
  const [hover, setHover] = useState<number | null>(null)
  const first = points[0]
  const last = points[points.length - 1]

  const values = points.map((p) => p.total_cents)
  const min = Math.min(...values)
  const max = Math.max(...values)
  const pad = (max - min) * 0.05 || 100
  const xOf = (i: number) => points.length === 1 ? W / 2 : i * W / (points.length - 1)
  const yOf = (cents: number) => H * (max + pad - cents) / (max - min + 2 * pad)
  const onMove = (e: PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect()
    const x = Math.min(1, Math.max(0, (e.clientX - box.left) / box.width))
    setHover(Math.round(x * (points.length - 1)))
  }
  // A refetch can shorten the series while a later day is still hovered.
  const index = Math.min(hover ?? points.length - 1, points.length - 1)
  const x = xOf(index)
  const active = points[index]

  return (
    <div className="nwc">
      <div className="nwc-body">
        <div className="nwc-y" aria-hidden="true">
          <span style={{ top: `${yOf(max) / H * 100}%` }}>{formatCents(max)}</span>
          {min !== max && <span style={{ top: `${yOf(min) / H * 100}%` }}>{formatCents(min)}</span>}
        </div>
        <div className="nwc-plot" onPointerMove={onMove} onPointerLeave={() => setHover(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img"
            aria-label={`Running expenses excluding rent from ${formatDate(first.date)} to ${formatDate(last.date)}, ending at ${formatCents(last.total_cents)}`}>
            <polyline className="nwc-net" points={values.map((v, i) => `${xOf(i)},${yOf(v)}`).join(' ')} />
            {hover !== null && <line className="nwc-cross" x1={x} x2={x} y1={0} y2={H} />}
            <path className="nwc-dot" d={`M${x},${yOf(active.total_cents)}h0`} />
          </svg>
          {hover !== null && (
            <div className="nwc-tip" style={{ left: `${x / W * 100}%` }} data-side={x > W / 2 ? 'left' : 'right'} aria-hidden="true">
              <b>{formatDate(active.date)}</b>
              <span>{formatCents(active.total_cents)}</span>
            </div>
          )}
        </div>
        <div className="nwc-x muted" aria-hidden="true">
          <span>{formatDate(first.date)}</span>
          {points.length > 1 && <span>{formatDate(last.date)}</span>}
        </div>
      </div>
      <details className="nw-data">
        <summary>Show data</summary>
        <div className="table-wrap">
          <table aria-label="Daily running expenses excluding rent">
            <thead><tr><th>Date</th><th className="num">Running total</th></tr></thead>
            <tbody>
              {points.map((p) => <tr key={p.date}><td>{formatDate(p.date)}</td><td className="num">{formatCents(p.total_cents)}</td></tr>)}
            </tbody>
          </table>
        </div>
      </details>
    </div>
  )
}
