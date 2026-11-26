import type { ModelTrends, PortfolioMonth, TrendPoint } from './api'
import { pct, Stat } from './ui'

const W = 240, H = 110, L = 34, R = 8, T = 10, B = 20 // prettier-ignore
const COLOR: Record<string, string> = { Green: 'var(--teal)', Amber: 'var(--amber)', Red: 'var(--red)', 'N/A': 'var(--muted)' }
const fmt = (x: number) => (Math.abs(x) >= 10 ? x.toFixed(0) : x.toFixed(2))
const mon = (m: string) => new Date(`${m}-01`).toLocaleDateString('en-GB', { month: 'short' })

/** One metric by month: green and amber bands behind it, each month's point coloured by its rating. */
function Chart({ name, points, band }: { name: string; points: TrendPoint[]; band: ModelTrends['bands'][string] }) {
  const vals = points.flatMap((p) => [p.value, p.ci[0], p.ci[1]]).filter((v): v is number => v != null)
  const edges = [band.green, band.amber].flat().filter((v): v is number => v != null)
  let lo = Math.min(...vals, ...edges)
  let hi = Math.max(...vals, ...edges)
  const pad = (hi - lo) * 0.12 || 0.1
  lo = name === 'PSI' ? 0 : lo - pad
  hi += pad
  const y = (v: number) => T + (H - T - B) * (1 - (v - lo) / (hi - lo))
  const x = (i: number) => L + ((W - L - R) * (i + 0.5)) / points.length
  const rect = ([a, b]: [number | null, number | null]) => {
    const top = y(Math.min(b ?? hi, hi))
    return { y: top, height: Math.max(y(Math.max(a ?? lo, lo)) - top, 0) }
  }
  return (
    <figure className="trend">
      <figcaption>{name}</figcaption>
      <svg viewBox={`0 0 ${W} ${H}`} width="100%" role="img" aria-label={`${name} by month: ${points.map((p) => `${p.month} ${fmt(p.value)} ${p.rag}`).join(', ')}`}>
        <rect x={L} width={W - L - R} {...rect([lo, hi])} className="band red" />
        <rect x={L} width={W - L - R} {...rect(band.amber)} className="band amber" />
        <rect x={L} width={W - L - R} {...rect(band.green)} className="band green" />
        {[lo, hi].map((v) => (
          <text key={v} x={L - 6} y={y(v) + 4} textAnchor="end">
            {fmt(v)}
          </text>
        ))}
        <polyline points={points.map((p, i) => `${x(i)},${y(p.value)}`).join(' ')} className="line" />
        {points.map((p, i) => (
          <g key={p.month}>
            <title>{`${p.month}: ${fmt(p.value)} (${p.rag})${p.ci[0] != null ? `\n95% CI ${fmt(p.ci[0])} – ${fmt(p.ci[1]!)}` : ''}`}</title>
            <circle cx={x(i)} cy={y(p.value)} r="4" fill={COLOR[p.rag]} />
            <text x={x(i)} y={H - 5} textAnchor="middle">
              {mon(p.month)}
            </text>
          </g>
        ))}
      </svg>
    </figure>
  )
}

/** A model's monitored metrics by month, labelled as simulated. */
export function Trends({ t, title }: { t: ModelTrends; title?: boolean }) {
  return (
    <div className="trends">
      <div className="row" style={{ gap: 8 }}>
        {title && <strong>{t.name}</strong>}
        <span className="tag" title={t.how}>
          Simulated
        </span>
        {t.breach && <span className="tag red">{t.breach.label}</span>}
      </div>
      <div className="trend-row">
        {Object.entries(t.series).map(([name, points]) => (
          <Chart key={name} name={name} points={points} band={t.bands[name]} />
        ))}
      </div>
    </div>
  )
}

const STATUS: ['green' | 'amber' | 'red', string][] = [
  ['green', 'Green'],
  ['amber', 'Amber'],
  ['red', 'Red'],
]

/** The monitored portfolio by month: models by their worst rating, and the share within tolerance. */
export function PortfolioTrend({ months, total }: { months: PortfolioMonth[]; total: number }) {
  if (!months.length) return null
  const first = months[0]
  const last = months[months.length - 1]
  const monitored = last.green + last.amber + last.red
  const PW = 720, PH = 200, PL = 28, PT = 22, PB = 24 // prettier-ignore
  const band = (PW - PL) / months.length
  const bw = Math.min(56, band * 0.5)
  const y = (n: number) => PT + (PH - PT - PB) * (1 - n / monitored)
  return (
    <section className="stack" style={{ gap: 12 }} aria-labelledby="mon-perf">
      <h2 id="mon-perf" className="sec">
        Portfolio performance
        <span className="count">
          {monitored} of {total} models monitored
        </span>
      </h2>
      <div className="pf">
        <Stat
          label="Models within tolerance"
          value={pct(last.within)}
          help={`Share of monitored models with no Red month of PSI, Gini or calibration against the approved thresholds. It was ${pct(first.within)} in ${mon(first.month)}. Monthly data is simulated. Each model's own charts are on its page, under Performance.`}
        />
        <div className="pf-chart">
          <ul className="rt-legend">
            {STATUS.map(([k, label]) => (
              <li key={k}>
                <span className={`pf-${k}`} />
                {label}
              </li>
            ))}
          </ul>
          <svg
            viewBox={`0 0 ${PW} ${PH}`}
            width="100%"
            role="img"
            aria-label={`Models by status per month: ${months.map((m) => `${m.month} ${m.green} green, ${m.amber} amber, ${m.red} red`).join('; ')}`}
            className="rt-chart"
          >
            {Array.from({ length: monitored + 1 }, (_, n) => (
              <g key={n}>
                <line x1={PL} x2={PW} y1={y(n)} y2={y(n)} className="rt-grid" />
                <text x={PL - 8} y={y(n) + 4} textAnchor="end">
                  {n}
                </text>
              </g>
            ))}
            {months.map((m, i) => {
              const x = PL + band * i + (band - bw) / 2
              let at = 0
              return (
                <g key={m.month}>
                  <title>{`${m.month}: ${m.green} green, ${m.amber} amber, ${m.red} red · ${pct(m.within)} within tolerance`}</title>
                  {STATUS.map(([k]) => {
                    const top = y(at + m[k])
                    const h = y(at) - top
                    at += m[k]
                    return <rect key={k} x={x} y={top} width={bw} height={Math.max(h - 1, 0)} className={`pf-${k}`} />
                  })}
                  {m.breaches.length > 0 && (
                    <text x={x + bw / 2} y={y(at) - 6} textAnchor="middle" className="pf-breach">
                      {m.breaches.map((k) => k.toUpperCase()).join(', ')} breach
                    </text>
                  )}
                  <text x={x + bw / 2} y={PH - 6} textAnchor="middle">
                    {mon(m.month)}
                  </text>
                </g>
              )
            })}
          </svg>
        </div>
      </div>
    </section>
  )
}
