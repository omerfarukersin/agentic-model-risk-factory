import { api } from '../api'
import type { Metrics } from '../api'
import { days, GATES, Help, Loading, pct, Stat, useLoad } from '../ui'

type Any = any

/** Elapsed time of a manual validation: the middle of the 8–12 weeks in the challenge brief, in calendar days. */
const MANUAL_DAYS = 70
/** Approximate rates: the benchmark is priced in dollars and the business case in pounds. */
const USD_EUR = 0.92
const GBP_EUR = 1.17
const num = (x: number | null | undefined, d = 0) => (x == null ? '—' : x.toFixed(d))

/** One value per year, labelled on the bar. */
function Bars({ title, rows, unit }: { title: string; rows: { year: string; value: number }[]; unit: string }) {
  const W = 360, H = 180, T = 22, B = 24 // prettier-ignore
  const max = Math.max(...rows.map((r) => r.value), 1)
  const band = W / rows.length
  const bw = Math.min(44, band * 0.55)
  const y = (v: number) => T + (H - T - B) * (1 - Math.max(v, 0) / max)
  return (
    <figure className="val-chart">
      <figcaption className="stat-label">{title}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`${title}: ${rows.map((r) => `${r.year} ${Math.round(r.value)} ${unit}`).join(', ')}`} className="rt-chart">
        <line x1="0" x2={W} y1={H - B} y2={H - B} className="rt-grid" />
        {rows.map((r, i) => {
          const x = band * i + (band - bw) / 2
          return (
            <g key={r.year}>
              <rect x={x} y={y(r.value)} width={bw} height={H - B - y(r.value)} rx="3" className="val-bar" />
              <text x={x + bw / 2} y={y(r.value) - 6} textAnchor="middle" className="val-n">
                {Math.round(r.value)}
              </text>
              <text x={x + bw / 2} y={H - 6} textAnchor="middle">
                {r.year}
              </text>
            </g>
          )
        })}
      </svg>
    </figure>
  )
}

/* ------------------------------------------------------------------ review time */
const STAGE_COLOR = ['#b5ded8', '#7cc4ba', '#3f9e93', '#0b6b63', '#073f3a']

/** Days per released review, oldest first, stacked by stage; the legend gives each stage's median. */
function ReviewTime({ m }: { m: Metrics }) {
  const rows = m.cycle_trend ?? []
  if (!rows.length) return null
  const W = 720, H = 220, L = 32, B = 26, T = 18
  const target = m.review_target_days
  const max = Math.max(...rows.map((r) => r.days), target ?? 0) * 1.15
  const step = max > 40 ? 20 : max > 16 ? 10 : 5
  const y = (d: number) => T + (H - T - B) * (1 - d / max)
  const band = (W - L) / rows.length
  const bw = Math.min(36, band * 0.6)
  const label = rows.map((r) => `${r.released}: ${days(r.days)}`).join(', ')
  return (
    <section className="ov-card" aria-labelledby="ov-time">
      <div className="ov-head">
        <h2 id="ov-time" className="sec">
          Review time
          <Help>Days per released review, by stage. Seeded demo history, not a measured baseline.</Help>
        </h2>
        <ul className="rt-legend">
          {GATES.map((g, i) => (
            <li key={g.id}>
              <span style={{ background: STAGE_COLOR[i] }} />
              {g.id} {g.label} <strong>{days(m.stage_hours[g.id] == null ? null : m.stage_hours[g.id]! / 24)}</strong>
            </li>
          ))}
        </ul>
      </div>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`Days per review: ${label}`} className="rt-chart">
        {Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => i * step).map((t) => (
          <g key={t}>
            <line x1={L} x2={W} y1={y(t)} y2={y(t)} className="rt-grid" />
            <text x={L - 8} y={y(t) + 4} textAnchor="end">
              {t}
            </text>
          </g>
        ))}
        {rows.map((r, i) => {
          const x = L + band * i + (band - bw) / 2
          let at = 0
          return (
            <g key={i}>
              <title>{`${r.released}: ${days(r.days)}`}</title>
              {GATES.map((g, j) => {
                const d = r.stages[g.id] ?? 0
                const top = y(at + d)
                const h = y(at) - top
                at += d
                return <rect key={g.id} x={x} y={top} width={bw} height={Math.max(h - 1, 0)} fill={STAGE_COLOR[j]} />
              })}
              <text x={x + bw / 2} y={H - 8} textAnchor="middle">
                {new Date(r.released).toLocaleDateString('en-GB', { month: 'short', year: '2-digit' })}
              </text>
            </g>
          )
        })}
        {target != null && (
          <g>
            <line x1={L} x2={W} y1={y(target)} y2={y(target)} className="rt-target" />
            <text x={W} y={y(target) - 6} textAnchor="end" className="rt-target-label">
              Target {target}d
            </text>
          </g>
        )}
      </svg>
    </section>
  )
}

export default function Value() {
  const { data, error } = useLoad(api.impact)
  const { data: metrics } = useLoad(api.metrics, [], 'metrics')
  if (!data || !metrics) return <Loading error={error} />
  const bc = (data.business_case ?? {}) as Any

  const reviews = metrics.cycle_trend
  const mean = reviews.length ? reviews.reduce((s, r) => s + r.days, 0) / reviews.length : null
  const saved = reviews.reduce((s, r) => s + (MANUAL_DAYS - r.days), 0)
  const years = [...new Set(reviews.map((r) => r.released.slice(0, 4)))].sort()
  const byYear = (f: (days: number) => number) =>
    years.map((year) => ({ year, value: reviews.filter((r) => r.released.startsWith(year)).reduce((s, r) => s + f(r.days), 0) }))

  const costs = (Object.values(bc.benchmark?.models ?? {}) as Any[])
    .map((m) => m.median_llm_usd)
    .filter((v): v is number => v != null)
    .sort((a, b) => a - b)
  const cost = costs.length ? costs[Math.floor(costs.length / 2)] : null
  // validator time freed per review, at the day rate: the business case's central scenario
  const central = bc.scenarios?.central
  const perReview = central ? (central.capacity_value_gbp_per_year / central.validations_in_scope_per_year) * GBP_EUR : null
  const rate = (bc.inputs?.central?.day_rate_gbp ?? 0) * GBP_EUR
  const eur = (x: number) => (x >= 1000 ? `€${(x / 1000).toFixed(x >= 10_000 ? 0 : 1)}k` : `€${Math.round(x)}`)
  const seeded = metrics.includes_demo ? ' Includes seeded demo history.' : ''

  return (
    <div className="stack" style={{ gap: 28 }}>
      <h1>Value</h1>

      <div className="stats">
        <Stat
          label="Cost per review"
          value={cost == null ? '—' : `€${(cost * USD_EUR).toFixed(2)}`}
          help={`Median AI cost of one full review, measured on ${costs.length} models at list prices ($${cost?.toFixed(2)} at ${USD_EUR}). Reviewer time is not included.`}
        />
        <Stat
          label="Average review time"
          value={mean == null ? '—' : `${num(mean)} days`}
          help={`Mean days from start to released report, over ${reviews.length} released reviews. The industry average is 10 weeks, the middle of the 8–12 weeks a manual validation takes.${seeded}`}
        />
        <Stat
          label="Time saved"
          value={`${num(saved)} days`}
          help={`For each released review, ${MANUAL_DAYS} days minus the days it took, added up${mean == null ? '' : `: ${pct(1 - mean / MANUAL_DAYS)} faster per review`}.${seeded}`}
        />
        <Stat
          label="Money saved"
          value={perReview == null ? '—' : eur(perReview * reviews.length)}
          help={
            perReview == null
              ? undefined
              : `An estimate: about ${eur(perReview)} per review. Proofline absorbs about ${(perReview / rate).toFixed(1)} validator days per review (the business case's central scenario, averaged over risk tiers), valued at €${Math.round(rate)} a day (£${bc.inputs.central.day_rate_gbp} at ${GBP_EUR}), times ${reviews.length} released reviews. Before platform and hosting costs.`
          }
        />
        <Stat label="Reviews completed" value={reviews.length} help={`Reviews with a released validation report.${seeded}`} />
        <Stat
          label="SS1/23 coverage"
          value={pct(metrics.coverage)}
          help={`Share of assessable SS1/23 items covered, across ${metrics.coverage_models} validated models.`}
        />
      </div>

      <ReviewTime m={metrics} />

      {years.length > 0 && (
        <section className="stack" style={{ gap: 12 }}>
          <h2 className="sec">Time saved and reviews completed</h2>
          <div className="val-charts">
            <Bars title="Days saved by year" unit="days" rows={byYear((d) => MANUAL_DAYS - d)} />
            <Bars title="Reviews completed by year" unit="reviews" rows={byYear(() => 1)} />
          </div>
        </section>
      )}

    </div>
  )
}
