import { useState } from 'react'
import { Link, Navigate, NavLink, Outlet, useLocation, useNavigate, useOutletContext } from 'react-router'
import { api } from '../api'
import type { RunSummary } from '../api'
import { GATES, Loading, useLoad, useMe } from '../ui'

type Ctx = { runs: RunSummary[]; mine: RunSummary[]; refresh: () => void }

/** Lets the open review refresh the list after a sign-off. */
export const useReviews = () => useOutletContext<Ctx | undefined>()

const day = (iso: string) =>
  new Date(iso).toLocaleDateString('en-IE', { day: 'numeric', month: 'short', year: 'numeric' })

const isMine = (r: RunSummary, me: string) => !!me && !!r.gate && Object.values(r.assigned).includes(me)

function Item({ r }: { r: RunSummary }) {
  return (
    <li>
      <NavLink to={`/reviews/${r.run_id}`} className={`rv-item${r.status === 'completed' ? ' done' : ''}`}>
        <strong>{r.model_name}</strong>
        <span className="muted small">
          {r.status === 'completed' ? (r.opinion ?? 'Completed') : r.gate ? `${r.gate} ${GATES.find((g) => g.id === r.gate)?.label}` : r.status}
          {' · '}
          {day(r.started_at)}
        </span>
      </NavLink>
    </li>
  )
}

function Group({ label, runs, tone }: { label: string; runs: RunSummary[]; tone?: string }) {
  if (!runs.length) return null
  return (
    <section className="rv-group">
      <h2 className="ov-label">
        {label} <span className={`ov-count ${tone ?? ''}`}>{runs.length}</span>
      </h2>
      <ul>
        {runs.map((r) => (
          <Item key={r.run_id} r={r} />
        ))}
      </ul>
    </section>
  )
}

export default function Reviews() {
  const { data: runs, error, reload } = useLoad(api.runs, [], 'runs')
  const [q, setQ] = useState('')
  const me = useMe()
  const { pathname } = useLocation()
  if (!runs) return <Loading error={error} />

  const match = (r: RunSummary) =>
    `${r.model_name} ${r.model_key} ${r.opinion ?? ''}`.toLowerCase().includes(q.trim().toLowerCase())
  const shown = runs.filter(match)
  const open = shown.filter((r) => r.status !== 'completed')
  const mine = open.filter((r) => isMine(r, me))
  const others = open.filter((r) => !isMine(r, me))
  const done = shown.filter((r) => r.status === 'completed')

  return (
    <div className="rv">
      <aside className="rv-list" aria-label="Reviews">
        <div className="rv-head">
          <h1>Reviews</h1>
          <Link to="/reviews/new" className={`rv-new${pathname === '/reviews/new' ? ' on' : ''}`} aria-label="New review" title="New review">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" aria-hidden="true">
              <path d="M12 5v14M5 12h14" />
            </svg>
          </Link>
        </div>
        <input type="search" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search reviews" />
        <Group label="Your turn" runs={mine} />
        <Group label="In progress" runs={others} tone="done" />
        <Group label="Completed" runs={done} tone="done" />
        {!shown.length && <p className="muted small">No reviews</p>}
      </aside>
      <div className="rv-pane">
        <Outlet context={{ runs, mine: runs.filter((r) => isMine(r, me)), refresh: reload } satisfies Ctx} />
      </div>
    </div>
  )
}

/** With nothing open, go straight to the first review waiting on you. */
export function ReviewsIndex() {
  const ctx = useReviews()
  if (ctx?.mine.length) return <Navigate to={`/reviews/${ctx.mine[0].run_id}`} replace />
  return (
    <div className="ov-empty rv-empty">
      <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="var(--teal)" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <path d="M8 12.5l2.5 2.5L16 9.5" />
      </svg>
      <strong>Nothing waiting on you</strong>
    </div>
  )
}

export function NewReview() {
  const navigate = useNavigate()
  const ctx = useReviews()
  const { data: models } = useLoad(api.portfolio, [], 'portfolio')
  const { data: repo } = useLoad(api.repo)
  const { data: ws } = useLoad(api.workspace)
  const [model, setModel] = useState('')
  const [mode, setMode] = useState('replay')
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)

  async function start(e: React.FormEvent) {
    e.preventDefault()
    setBusy(true)
    setMsg(null)
    try {
      const run = await api.startRun(model || models?.[0]?.model_key || '', mode)
      ctx?.refresh()
      navigate(`/reviews/${run.run_id}`)
    } catch (err) {
      setMsg((err as Error).message)
      setBusy(false)
    }
  }

  return (
    <form className="stack" style={{ gap: 18, maxWidth: 520 }} onSubmit={start}>
      <h1>New review</h1>
      <label>
        Model
        <select value={model} onChange={(e) => setModel(e.target.value)}>
          {models?.map((m) => (
            <option key={m.model_key} value={m.model_key}>
              {m.model_key.toUpperCase()} · {m.name}
            </option>
          ))}
        </select>
      </label>
      <label>
        AI answers
        <select value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="replay">Recorded</option>
          {!ws?.demo && (
            <option value="record" disabled={!repo?.has_gemini_key}>
              Record new
            </option>
          )}
          <option value="live" disabled={!repo?.has_gemini_key || (ws?.demo && !ws.live_left)}>
            {ws?.demo ? `Live (${ws.live_left ?? 0} left)` : 'Live'}
          </option>
        </select>
      </label>
      {msg && <div className="notice error">{msg}</div>}
      <div className="row" style={{ justifyContent: 'flex-end' }}>
        <button className="primary" type="submit" disabled={busy || !models?.length}>
          {busy ? 'Starting…' : 'Start'}
        </button>
      </div>
    </form>
  )
}
