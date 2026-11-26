import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { api } from './api'
import type { Health } from './api'
import { actionFor, gateAt, line, stageOf } from './stage'
import { GATES, initials, ProofLine } from './ui'

export function People({ names }: { names: string[] }) {
  if (!names.length) return <span className="muted">Unassigned</span>
  return (
    <span className="who" title={names.join(', ')}>
      {names.map((n) => (
        <span key={n} className="avatar">
          {initials(n)}
        </span>
      ))}
      {names.length === 1 && names[0]}
    </span>
  )
}

/** Start a review, or go to the model to draft its issue; `busy` is the model being acted on. */
export function useActions() {
  const navigate = useNavigate()
  const [busy, setBusy] = useState<string | null>(null)
  async function onStart(key: string) {
    setBusy(key)
    try {
      const run = await api.startRun(key, 'replay')
      navigate(`/reviews/${run.run_id}`)
    } catch {
      setBusy(null)
    }
  }
  const onIssues = (key: string) => navigate(`/models/${key}#issue`)
  return { busy, onStart, onIssues }
}

/* ------------------------------------------------------------------ task list */
const DAY = 86_400_000

/** Time left until a date, short: "5 days", "3 weeks", "2 months". */
function dueIn(iso: string | null) {
  if (!iso) return null
  const d = Math.round((new Date(iso).getTime() - Date.now()) / DAY)
  if (d < 0) return 'Overdue'
  if (d < 14) return `${d} day${d === 1 ? '' : 's'}`
  if (d < 60) return `${Math.round(d / 7)} weeks`
  return `${Math.round(d / 30)} months`
}

function dueTone(iso: string | null) {
  if (!iso) return ''
  const d = (new Date(iso).getTime() - Date.now()) / DAY
  return d < 0 ? 'red' : d < 14 ? 'amber' : ''
}

const byDue = (a: Health, b: Health) => (a.next_due ?? '9999').localeCompare(b.next_due ?? '9999')

/** Where the task stands and where clicking it goes. */
function step(h: Health) {
  const s = stageOf(h)
  if (s === 'review') {
    const g = GATES[gateAt(h)]
    const what = !g ? 'In review' : h.escalated ? `Stopped at ${g.id}` : `${g.id} ${g.label}`
    return { what, to: `/reviews/${h.latest_run}` }
  }
  if (s === 'remediation') {
    const r = h.remediation!
    return { what: r.ready ? 'Ready for re-review' : `${r.merged + r.closed} of ${r.total} fixed`, to: `/models/${h.model_key}` }
  }
  return { what: h.next_due ? 'Review due' : 'Never reviewed', to: `/models/${h.model_key}` }
}

export const Arrow = () => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M5 12h14M13 6l6 6-6 6" />
  </svg>
)

export function Empty({ me }: { me: string }) {
  return (
    <div className="ov-empty">
      {me ? (
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="var(--teal)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
          <circle cx="12" cy="12" r="9" />
          <path d="M8 12.5l2.5 2.5L16 9.5" />
        </svg>
      ) : (
        <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="var(--muted)" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true">
          <circle cx="12" cy="8" r="4" />
          <path d="M4 21c0-4 3.6-7 8-7s8 3 8 7" />
        </svg>
      )}
      <strong>{me ? 'Nothing waiting on you' : 'Choose who you are'}</strong>
    </div>
  )
}

/** Tasks sorted by due date. With `onStart`/`onIssues`, rows that need starting or a fix issue get a button instead of the arrow. */
export function TaskList({
  tasks,
  limit,
  onStart,
  onIssues,
}: {
  tasks: Health[]
  limit?: number
  onStart?: (key: string) => void
  onIssues?: (key: string) => void
}) {
  return (
    <ul className="tasks">
      {[...tasks].sort(byDue).slice(0, limit).map((h) => {
        const { what, to } = step(h)
        const a = actionFor(h)
        const act = a && a.kind !== 'sign' && (a.kind === 'start' ? onStart : onIssues)
        return (
          <li key={h.model_key}>
            <Link to={to} className="task-body">
              <span className="task-main">
                <strong>{h.name}</strong>
                <span className={`small ${h.escalated ? 'red' : 'muted'}`}>{what}</span>
              </span>
              <span className="task-line">
                <ProofLine states={line(h)} />
              </span>
              <span className={`task-due ${dueTone(h.next_due)}`}>{dueIn(h.next_due) ?? '—'}</span>
            </Link>
            {act ? (
              <button className="sm" onClick={() => act(h.model_key)}>
                {a.label}
              </button>
            ) : (
              <Link to={to} className="go" aria-label={`Go to ${h.name}`}>
                <Arrow />
              </Link>
            )}
          </li>
        )
      })}
    </ul>
  )
}
