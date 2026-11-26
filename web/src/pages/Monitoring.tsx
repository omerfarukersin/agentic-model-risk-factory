import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api } from '../api'
import type { Health, ModelTrends, Rag, RegisteredModel } from '../api'
import { rank, statusOf } from '../stage'
import type { Status } from '../stage'
import { PortfolioTrend } from '../trends'
import { Help, Loading, useLoad } from '../ui'

type Check = { label: string; rag: Rag }
type Row = {
  id: string
  name: string
  tier: number | null
  rag: Rag
  checks: Check[]
  to: string
  unvalidated: boolean
  changed: boolean
  startBy: Date | null
  fixes: { done: number; total: number } | null
  breach: boolean
}
type SignalId = 'breach' | 'unvalidated' | 'changed' | 'late' | 'fixes'

const LABEL: Record<string, string> = {
  'Review current': 'Review',
  Documentation: 'Docs',
  Findings: 'Findings',
  Opinion: 'Opinion',
  Parity: 'Parity',
  Governance: 'Gates',
}
const DAY = 86_400_000
const SHOWN = 3

const flagged = (rag: Rag | null | undefined): rag is Rag => rag === 'Red' || rag === 'Amber'
const worst = (rags: Rag[]) => rags.reduce((a, b) => (rank[b] < rank[a] ? b : a))
const short = (d: Date) => d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
const live = (r?: RegisteredModel) => r?.versions.find((v) => v.in_use)

/** An inventoried model: its failing checks, a performance breach until the re-validation it opened is released,
 * PSI from its latest measured version, and its review start-by date. */
function fromHealth(h: Health, cycle: number, reg?: RegisteredModel, mon?: ModelTrends): Row {
  const checks: Check[] = h.components.filter((c) => flagged(c.rag)).map((c) => ({ label: LABEL[c.name] ?? c.name, rag: c.rag }))
  const breach = !!mon?.breach && !mon.revalidated
  if (breach) checks.unshift({ label: mon!.breach!.label, rag: 'Red' })
  const psi = reg && [...reg.versions].reverse().find((v) => v.psi != null)?.psi_rag
  if (flagged(psi)) checks.push({ label: 'PSI', rag: psi })
  const v = live(reg)
  const rem = h.remediation
  return {
    id: h.model_key,
    name: h.name,
    tier: h.tier,
    rag: worst([h.overall, ...checks.map((c) => c.rag)]),
    checks,
    to: mon?.revalidation ? `/reviews/${mon.revalidation}` : `/models/${h.model_key}`,
    unvalidated: !!v?.flags?.includes('unvalidated'),
    changed: !!v?.flags?.includes('changed'),
    startBy: h.next_due ? new Date(new Date(h.next_due).getTime() - cycle * DAY) : null,
    fixes: rem && !rem.ready ? { done: rem.merged + rem.closed, total: rem.total } : null,
    breach,
  }
}

/** A model in use in the registry but missing from the inventory. */
function fromRegistry(r: RegisteredModel): Row {
  const checks: Check[] = [{ label: 'Registry', rag: 'Red' }]
  const unvalidated = !!live(r)?.flags?.includes('unvalidated')
  if (unvalidated) checks.push({ label: 'Review', rag: 'Red' })
  return { id: r.name, name: r.title, tier: null, rag: 'Red', checks, to: '/models', unvalidated, changed: false, startBy: null, fixes: null, breach: false }
}

const byRisk = (a: Row, b: Row) => rank[a.rag] - rank[b.rag] || (a.tier ?? 9) - (b.tier ?? 9)

function Item({ r, late }: { r: Row; late: boolean }) {
  const navigate = useNavigate()
  const checks = late && r.startBy ? [{ label: `Start by ${short(r.startBy)}`, rag: 'Red' as Rag }, ...r.checks] : r.checks
  return (
    <li className={`mon-row ${r.rag}`} data-tour={r.breach ? `breach-${r.id}` : undefined}>
      <div className="mon-what">
        <strong>{r.name}</strong>
        {checks.length > 0 && (
          <div className="mon-checks">
            {checks.map((c) => (
              <span key={c.label} className={`mon-check ${c.rag}`}>
                {c.label}
              </span>
            ))}
          </div>
        )}
      </div>
      <button className="sm" onClick={() => navigate(r.to)}>
        Open →
      </button>
    </li>
  )
}

/* ------------------------------------------------------------------ review status */
const STATUS: { key: Status; label: string; color: string }[] = [
  { key: 'validated', label: 'Validated', color: 'var(--teal)' },
  { key: 'review', label: 'In review', color: '#d4a72c' },
  { key: 'fixing', label: 'Fixing', color: 'var(--orange)' },
  { key: 'overdue', label: 'Overdue', color: 'var(--red)' },
]

function ReviewStatus({ data }: { data: Health[] }) {
  const n = Object.fromEntries(STATUS.map((s) => [s.key, 0])) as Record<Status, number>
  data.forEach((h) => n[statusOf(h)]++)
  const total = data.length
  const current = n.validated + n.review
  const R = 84
  const C = 2 * Math.PI * R
  const shown = STATUS.filter((s) => n[s.key] > 0)
  const gap = shown.length > 1 ? 4 : 0
  let at = 0
  const arcs = shown.map((s) => {
    const len = (n[s.key] / total) * C
    const arc = { ...s, dash: Math.max(len - gap, 0), offset: -at }
    at += len
    return arc
  })
  const label = `${current} of ${total} models current: ${STATUS.map((s) => `${s.label.toLowerCase()} ${n[s.key]}`).join(', ')}`

  return (
    <section className="ov-card ov-status" aria-labelledby="ov-status">
      <div className="ov-head">
        <h2 id="ov-status" className="sec">Review status</h2>
        {n.overdue > 0 && (
          <span className="ov-badge">
            <span />
            {n.overdue} overdue
          </span>
        )}
      </div>
      <div className="ov-status-body">
        <div className="ov-ring">
          <svg viewBox="0 0 220 220" role="img" aria-label={label}>
            <g transform="rotate(-90 110 110)" fill="none" strokeWidth="20">
              {total === 0 && <circle cx="110" cy="110" r={R} stroke="var(--gray-bg)" />}
              {arcs.map((a) => (
                <circle key={a.key} cx="110" cy="110" r={R} stroke={a.color} strokeDasharray={`${a.dash} ${C}`} strokeDashoffset={a.offset} />
              ))}
            </g>
          </svg>
          <div className="ov-ring-center">
            <strong>
              {current}
              <span>/{total}</span>
            </strong>
            <span>models current</span>
          </div>
        </div>
        <ul className="ov-legend">
          {STATUS.map((s) => (
            <li key={s.key}>
              <Link to="/models">
                <span className="ov-swatch" style={{ background: s.color }} />
                <span className="ov-legend-label">{s.label}</span>
                <strong className={s.key === 'overdue' && n.overdue ? 'red' : ''}>{n[s.key]}</strong>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}

export default function Monitoring() {
  const { data, error } = useLoad(api.portfolio, [], 'portfolio')
  const { data: registry } = useLoad(api.registry, [], 'registry')
  const { data: metrics } = useLoad(api.metrics, [], 'metrics')
  const { data: monitoring } = useLoad(() => api.monitoring(), [], 'monitoring')
  const [filter, setFilter] = useState<SignalId | null>(null)
  const [all, setAll] = useState(false)
  const [now] = useState(() => new Date())
  if (!data) return <Loading error={error} />

  const target = metrics?.review_target_days ?? null
  const cycle = target ?? metrics?.cycle_days ?? 0
  const reg = new Map((registry ?? []).filter((r) => r.key).map((r) => [r.key!, r]))
  const unlinked = (registry ?? []).filter((r) => !r.key && live(r))
  const mon = new Map((monitoring?.models ?? []).map((m) => [m.model_key, m]))
  const rows = [...data.map((h) => fromHealth(h, cycle, reg.get(h.model_key), mon.get(h.model_key))), ...unlinked.map(fromRegistry)].sort(byRisk)
  const isLate = (r: Row) => !!r.startBy && r.startBy < now
  const act = rows.filter((r) => r.rag !== 'Green')
  const ok = rows.filter((r) => r.rag === 'Green')

  const fixRows = rows.filter((r) => r.fixes)
  const done = fixRows.reduce((s, r) => s + r.fixes!.done, 0)
  const total = fixRows.reduce((s, r) => s + r.fixes!.total, 0)
  const unvalidated = rows.filter((r) => r.unvalidated)
  const changed = rows.filter((r) => r.changed)
  const late = rows.filter(isLate)
  const breach = rows.filter((r) => r.breach)

  const signals: { id: SignalId; label: string; value: number; tip: string; rows: Row[]; rag: Rag }[] = [
    {
      id: 'breach',
      label: 'Performance breach',
      value: breach.length,
      tip: 'Models with a Red month of PSI, Gini or calibration against the approved thresholds. Monthly data is simulated. Each breach opens a re-validation review.',
      rows: breach,
      rag: breach.length ? 'Red' : 'Green',
    },
    {
      id: 'unvalidated',
      label: 'Unvalidated in production',
      value: unvalidated.length,
      tip: 'Models running in production without a passing review.',
      rows: unvalidated,
      rag: unvalidated.length ? 'Red' : 'Green',
    },
    {
      id: 'changed',
      label: 'To review',
      value: changed.length,
      tip: 'Models whose code in Git has changed since the version in production was built. Review the change before it is released.',
      rows: changed,
      rag: changed.length ? 'Amber' : 'Green',
    },
    {
      id: 'late',
      label: 'Late to start review',
      value: late.length,
      tip: `Models whose next review should already have started: the due date minus ${target ? 'our review target' : 'our median review time'} (${Math.round(cycle)} days).`,
      rows: late,
      rag: late.length ? 'Red' : 'Green',
    },
    {
      id: 'fixes',
      label: 'Fixes open',
      value: total - done,
      tip: 'Fixes for review findings that are not yet merged or closed.',
      rows: fixRows,
      rag: total - done ? 'Amber' : 'Green',
    },
  ]
  const active = signals.find((s) => s.id === filter)
  const queue = active ? active.rows : act
  const shown = active || all ? queue : queue.slice(0, SHOWN)

  return (
    <div className="stack" style={{ gap: 24 }}>
      <h1>Monitoring</h1>

      <div className="mon-tiles">
        {signals.map((s) => (
          <button
            key={s.id}
            className={`mon-tile ${s.rag}${filter === s.id ? ' on' : ''}`}
            onClick={() => setFilter(filter === s.id ? null : s.id)}
            aria-pressed={filter === s.id}
            data-tour={s.id === 'breach' ? 'breach-tile' : undefined}
          >
            <span className="mon-tile-label">
              {s.label}
              <Help>{s.tip}</Help>
            </span>
            <strong>{s.value}</strong>
            {s.id === 'fixes' && total > 0 && (
              <span className="mon-prog" aria-hidden>
                <i style={{ width: `${(done / total) * 100}%` }} />
              </span>
            )}
          </button>
        ))}
      </div>

      <div className="stack" style={{ gap: 12 }}>
        <div className="mon-qhead">
          <h2 className="sec">
            Needs action <span className="count">{queue.length}</span>
          </h2>
          {active && (
            <button className="mon-filter" onClick={() => setFilter(null)}>
              {active.label} ✕
            </button>
          )}
        </div>
        {queue.length === 0 ? (
          <div className="empty">Nothing here.</div>
        ) : (
          <ul className="mon-list">
            {shown.map((r) => (
              <Item key={r.id} r={r} late={isLate(r)} />
            ))}
          </ul>
        )}
        {!active && queue.length > SHOWN && (
          <button className="link" onClick={() => setAll(!all)}>
            {all ? 'Show less' : `Show all ${queue.length}`}
          </button>
        )}
      </div>

      {!active && ok.length > 0 && (
        <details className="mon-ok">
          <summary>{ok.length} healthy</summary>
          <ul className="mon-list">
            {ok.map((r) => (
              <Item key={r.id} r={r} late={isLate(r)} />
            ))}
          </ul>
        </details>
      )}

      {!active && monitoring?.portfolio && <PortfolioTrend months={monitoring.portfolio} total={data.length} />}

      <div className="ov-top">
        <ReviewStatus data={data} />
      </div>
    </div>
  )
}
