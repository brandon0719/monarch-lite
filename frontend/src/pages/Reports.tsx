import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type ReportCategory, type ReportMonth } from '../api'
import CategoryPie from '../components/CategoryPie'
import RunningTotalChart from '../components/RunningTotalChart'
import { formatCents, formatDate, monthLabel } from '../format'

const budgetLabel = (cents: number | null) => cents === null ? '—' : formatCents(cents)

function Comparison({ months, selected }: { months: ReportMonth[]; selected: string }) {
  const values = months.flatMap((m) => [m.income_cents, m.spent_cents, m.budget_cents ?? 0])
  const min = Math.min(0, ...values)
  const span = Math.max(0, ...values) - min || 1
  const position = (cents: number) => `${(cents - min) / span * 100}%`
  const bar = (cents: number) => ({ marginLeft: position(Math.min(0, cents)), width: `${Math.abs(cents) / span * 100}%` })

  return (
    <section className="card" aria-labelledby="rp-comparison">
      <h2 className="card-title" id="rp-comparison">Income vs expenses</h2>
      {months.every((m) => !m.income_cents && !m.spent_cents) && <p className="muted">No net income or spending in these months.</p>}
      <ul className="cf-list rp-months">
        {months.map((m) => (
          <li key={m.month}>
            <strong>{monthLabel(m.month)}</strong>
            {m.is_current && <span className="muted"> · so far</span>}
            {m.month === selected && <span className="muted"> · Selected</span>}
            <div className="cf-bars" aria-hidden="true">
              <span className="cf-bar income"><span style={bar(m.income_cents)} /></span>
              <span className="cf-bar spent"><span style={bar(m.spent_cents)} /></span>
              {m.budget_cents !== null && <span className="al-tick" style={{ left: position(m.budget_cents) }} />}
            </div>
            <div><span><i className="sw cf-income-sw" />Income</span>{formatCents(m.income_cents)}</div>
            <div><span><i className="sw cf-spent-sw" />Spent</span>{formatCents(m.spent_cents)}</div>
            <div><span>{m.budget_cents !== null && <i className="sw rp-tick" />}Budget</span>{budgetLabel(m.budget_cents)}</div>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Savings({ report }: { report: ReportMonth }) {
  return (
    <section className="card" aria-labelledby="rp-savings">
      <h2 className="card-title" id="rp-savings">Savings</h2>
      <table className="inc-table rp-table" aria-labelledby="rp-savings">
        <tbody>
          <tr><th scope="row">Moved to savings and investments</th><td className="num">{formatCents(report.savings_cents)}</td></tr>
          <tr>
            <th scope="row">401(k) contributions <span className="muted">· includes employer match</span></th>
            <td className="num">{formatCents(report.k401_cents)}</td>
          </tr>
          <tr className="rp-group"><th scope="row">Total saved</th><td className="num">{formatCents(report.savings_cents + report.k401_cents)}</td></tr>
        </tbody>
      </table>
    </section>
  )
}

function Expenses({ categories }: { categories: ReportCategory[] }) {
  return (
    <section className="card" aria-labelledby="rp-expenses">
      <h2 className="card-title" id="rp-expenses">Expenses</h2>
      {categories.length === 0 ? <p className="muted">No charges this month.</p> : (
        <div className="table-wrap">
          <table className="inc-table rp-table" aria-labelledby="rp-expenses">
            <thead><tr><th>Date</th><th>Merchant</th><th>Account</th><th className="num">Amount</th></tr></thead>
            {categories.map((c) => (
              <tbody key={c.category_id ?? c.name}>
                <tr className="rp-group">
                  <th scope="rowgroup" colSpan={3}>{c.name} subtotal</th>
                  <td className="num">{formatCents(c.spent_cents)}</td>
                </tr>
                {c.charges.map((t) => (
                  <tr key={t.id}>
                    <td>{formatDate(t.date)}</td><td>{t.merchant || '—'}</td><td>{t.account_name}</td>
                    <td className="num">{formatCents(t.cents)}</td>
                  </tr>
                ))}
              </tbody>
            ))}
          </table>
        </div>
      )}
    </section>
  )
}

export default function Reports() {
  const query = useQuery({ queryKey: ['report'], queryFn: api.report })
  const [selected, setSelected] = useState('')
  const months = query.data?.months ?? []
  const report = months.find((m) => m.month === selected) ?? months[0]
  const charged = report?.categories.filter((c) => c.charges.length > 0) ?? []

  return (
    <>
      <header className="page-head">
        <h1>Reports</h1>
        {report && <strong>{monthLabel(report.month)} spent{report.is_current && ' so far'} · {formatCents(report.spent_cents)}</strong>}
      </header>
      {query.isPending && <p className="muted" role="status">Loading…</p>}
      {query.isError && <p className="error" role="alert">{query.error.message}</p>}
      {report && (
        <>
          <div className="pills" role="group" aria-label="Report month">
            {months.map(({ month }) => (
              <button key={month} type="button" className={`pill${month === report.month ? ' active' : ''}`}
                aria-pressed={month === report.month} onClick={() => setSelected(month)}>{monthLabel(month)}</button>
            ))}
          </div>
          <section className="card" aria-labelledby="rp-pie">
            <h2 className="card-title" id="rp-pie">Spending by category</h2>
            <CategoryPie key={report.month} categories={report.categories} />
          </section>
          <Comparison months={months} selected={report.month} />
          <Savings report={report} />
          <section className="card" aria-labelledby="rp-running">
            <div className="card-head">
              <h2 className="card-title" id="rp-running">Expenses over time</h2>
              <span className="muted">Running total · rent {formatCents(report.rent_cents)} not included</span>
            </div>
            {charged.length === 0 ? <p className="muted">No expenses this month.</p> : (
              <RunningTotalChart key={report.month} points={report.running} />
            )}
          </section>
          <Expenses categories={charged} />
        </>
      )}
    </>
  )
}
