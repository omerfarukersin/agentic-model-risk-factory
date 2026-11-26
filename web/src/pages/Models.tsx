import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router'
import { api } from '../api'
import type { Health, RegisteredModel, Repo, Source } from '../api'
import { People } from '../board'
import { statusOf, stepPeople } from '../stage'
import type { Status } from '../stage'
import { lang, Loading, riskTier, SourceIcon, useLoad } from '../ui'

const STAGE: Record<Status, { label: string; tone: string; order: number }> = {
  overdue: { label: 'Overdue', tone: 'red', order: 0 },
  review: { label: 'In review', tone: 'amber', order: 1 },
  fixing: { label: 'Fixing', tone: 'orange', order: 2 },
  validated: { label: 'Validated', tone: 'teal', order: 3 },
}

/** Who the model is waiting on: the gate assignees in review, the owner when overdue or fixing. */
const waitingOn = (h: Health) => (statusOf(h) === 'validated' ? [] : stepPeople(h))

const reviewed = (h: Health) =>
  h.last_reviewed ? new Date(h.last_reviewed).toLocaleDateString('en-IE', { day: 'numeric', month: 'short', year: 'numeric' }) : 'Never'

/* ------------------------------------------------------------------ filters */
const FACETS: { key: string; label: string; of: (h: Health) => string | null }[] = [
  { key: 'owner', label: 'Owner', of: (h) => h.owner },
  { key: 'lang', label: 'Language', of: (h) => lang(h.language) },
  { key: 'tier', label: 'Risk tier', of: (h) => riskTier(h.tier) },
]
type Filters = Record<string, string[]>
const matches = (h: Health, f: Filters) => FACETS.every((x) => !f[x.key]?.length || f[x.key].includes(x.of(h) ?? ''))

function FilterMenu({ data, value, onChange }: { data: Health[]; value: Filters; onChange: (f: Filters) => void }) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])
  const count = Object.values(value).flat().length
  const toggle = (k: string, v: string) => {
    const cur = value[k] ?? []
    onChange({ ...value, [k]: cur.includes(v) ? cur.filter((x) => x !== v) : [...cur, v] })
  }
  return (
    <div className="filter" ref={ref}>
      <button className={`icon${count ? ' on' : ''}`} aria-label="Filter" title="Filter" onClick={() => setOpen((o) => !o)}>
        <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
          <path d="M2 4h12M4.5 8h7M7 12h2" />
        </svg>
        {count > 0 && <span className="badge">{count}</span>}
      </button>
      {open && (
        <div className="filter-pop">
          {FACETS.map((x) => {
            const opts = [...new Set(data.map((h) => x.of(h)).filter((v): v is string => !!v))].sort()
            return (
              <div key={x.key}>
                <h4>{x.label}</h4>
                <div className="chips">
                  {opts.map((v) => (
                    <button key={v} className={`chip${value[x.key]?.includes(v) ? ' on' : ''}`} onClick={() => toggle(x.key, v)}>
                      {v}
                    </button>
                  ))}
                </div>
              </div>
            )
          })}
          {count > 0 && (
            <button className="link" onClick={() => onChange({})}>
              Clear
            </button>
          )}
        </div>
      )}
    </div>
  )
}

/* ------------------------------------------------------------------ list */
type SortKey = 'name' | 'stage' | 'reviewed' | 'owner'
const SORTS: Record<SortKey, (a: Health, b: Health) => number> = {
  name: (a, b) => a.name.localeCompare(b.name),
  stage: (a, b) => STAGE[statusOf(a)].order - STAGE[statusOf(b)].order || (a.last_reviewed ?? '').localeCompare(b.last_reviewed ?? ''),
  reviewed: (a, b) => (a.last_reviewed ?? '').localeCompare(b.last_reviewed ?? ''),
  owner: (a, b) => (a.owner ?? '').localeCompare(b.owner ?? ''),
}

function Th({ k, sort, setSort, children, c }: {
  k: SortKey
  sort: { key: SortKey; desc: boolean }
  setSort: (s: { key: SortKey; desc: boolean }) => void
  children: React.ReactNode
  c?: boolean
}) {
  return (
    <th className={c ? 'c' : ''} aria-sort={sort.key === k ? (sort.desc ? 'descending' : 'ascending') : 'none'}>
      <button className="th-sort" onClick={() => setSort({ key: k, desc: sort.key === k ? !sort.desc : false })}>
        {children}
        <span className="arrow">{sort.key === k ? (sort.desc ? '↓' : '↑') : ''}</span>
      </button>
    </th>
  )
}

/** A source as an icon bubble; the name shows on hover. */
const Loc = ({ s, name }: { s: Source; name?: string }) => (
  <span className="loc-pill" title={`${s === 'git' ? 'Git' : 'MLflow'}: ${name ?? '—'}`}>
    <SourceIcon s={s} />
  </span>
)

/** A model can be put up for review when it has code and no review is open. */
const reviewable = (h: Health) => !h.demo && !h.pending_gate

function List({ data, unlinked, repo, selected, setSelected }: {
  data: Health[]
  unlinked: RegisteredModel[]
  repo: Repo | null
  selected: Set<string>
  setSelected: (s: Set<string>) => void
}) {
  const navigate = useNavigate()
  const [sort, setSort] = useState<{ key: SortKey; desc: boolean }>({ key: 'stage', desc: false })
  const rows = [...data].sort((a, b) => (sort.desc ? -1 : 1) * SORTS[sort.key](a, b))
  const th = { sort, setSort }
  const open = rows.filter(reviewable)
  const all = open.length > 0 && open.every((h) => selected.has(h.model_key))
  const toggle = (key: string) => {
    const next = new Set(selected)
    if (next.has(key)) next.delete(key)
    else next.add(key)
    setSelected(next)
  }
  return (
    <table className="inv cat">
      <thead>
        <tr>
          <th className="pick">
            <input type="checkbox" checked={all} disabled={!open.length} onChange={() => setSelected(all ? new Set() : new Set(open.map((h) => h.model_key)))} aria-label="Select all" />
          </th>
          <Th k="name" {...th}>Model</Th>
          <Th k="stage" {...th}>Stage</Th>
          <th>Waiting on</th>
          <Th k="owner" {...th}>Owner</Th>
          <Th k="reviewed" {...th}>Last reviewed</Th>
          <th>Location</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((h) => {
          const s = STAGE[statusOf(h)]
          return (
            <tr key={h.model_key} className="link" onClick={() => navigate(`/models/${h.model_key}`)}>
              <td className="pick" onClick={(e) => e.stopPropagation()}>
                <input type="checkbox" checked={selected.has(h.model_key)} disabled={!reviewable(h)} onChange={() => toggle(h.model_key)} aria-label={`Select ${h.name}`} />
              </td>
              <td>
                <span className="row" style={{ gap: 8, flexWrap: 'nowrap' }}>
                  <strong>{h.name}</strong>
                  {h.language && <span className="lang">{lang(h.language)}</span>}
                  {h.provenance?.origin === 'third_party' && (
                    <span className="tag" title={[h.provenance.source, h.provenance.licence].filter(Boolean).join(' · ')}>
                      Third party
                    </span>
                  )}
                </span>
              </td>
              <td>
                <span className={`tag ${s.tone}`}>{s.label}</span>
              </td>
              <td>{waitingOn(h).length ? <People names={waitingOn(h)} /> : <span className="muted">—</span>}</td>
              <td>
                <People names={h.owner ? [h.owner] : []} />
              </td>
              <td className="muted">{reviewed(h)}</td>
              <td>
                <span className="loc">
                  <Loc s="git" name={repo?.name ?? 'legacy_models'} />
                  {h.sources.includes('mlflow') && <Loc s="mlflow" name={repo?.registry} />}
                </span>
              </td>
            </tr>
          )
        })}
        {unlinked.map((r) => (
          <tr key={r.name} className="off" title="In MLflow only: no code or documents in Git to review">
            <td className="pick">
              <input type="checkbox" disabled aria-label={`Select ${r.title}`} />
            </td>
            <td>
              <strong>{r.title}</strong>
            </td>
            <td>
              <span className="tag red">Not in Git</span>
            </td>
            <td className="muted">—</td>
            <td className="muted">—</td>
            <td className="muted">Never</td>
            <td>
              <span className="loc">
                <Loc s="mlflow" name={repo?.registry} />
              </span>
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** Active filters as removable pills. */
function Pills({ value, onChange }: { value: Filters; onChange: (f: Filters) => void }) {
  const pills = FACETS.flatMap((x) => (value[x.key] ?? []).map((v) => ({ k: x.key, label: x.label, v })))
  if (!pills.length) return null
  return (
    <div className="chips">
      {pills.map((p) => (
        <button key={`${p.k}-${p.v}`} className="chip on pill" onClick={() => onChange({ ...value, [p.k]: value[p.k].filter((x) => x !== p.v) })} aria-label={`Remove ${p.label} ${p.v}`}>
          {p.label}: {p.v} <span aria-hidden>×</span>
        </button>
      ))}
    </div>
  )
}

export default function Models() {
  const navigate = useNavigate()
  const { data, error } = useLoad(api.portfolio, [], 'portfolio')
  const { data: registry } = useLoad(api.registry, [], 'registry')
  const { data: repo } = useLoad(api.repo, [], 'repo')
  const [q, setQ] = useState('')
  const [filters, setFilters] = useState<Filters>({})
  const [selected, setSelected] = useState<Set<string>>(new Set())
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState<string | null>(null)
  if (!data) return <Loading error={error} />

  const shown = data.filter(
    (h) =>
      matches(h, filters) &&
      `${h.name} ${h.model_key} ${h.language} ${h.owner ?? ''} ${h.category ?? ''} ${h.model_type ?? ''} ${h.description ?? ''}`.toLowerCase().includes(q.trim().toLowerCase()),
  )

  const filtering = Object.values(filters).flat().length > 0
  const unlinked = filtering
    ? []
    : (registry ?? []).filter((r) => !r.key && `${r.title} ${r.name}`.toLowerCase().includes(q.trim().toLowerCase()))

  async function startReviews() {
    setBusy(true)
    setMsg(null)
    const failed: string[] = []
    for (const key of selected) {
      try {
        await api.startRun(key, 'replay')
      } catch (e) {
        failed.push(`${key.toUpperCase()}: ${(e as Error).message}`)
      }
    }
    setBusy(false)
    if (failed.length) setMsg(failed.join(' · '))
    else navigate('/reviews')
  }

  return (
    <div className="stack" style={{ gap: 16 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h1>Models</h1>
        {selected.size > 0 && (
          <button className="primary" onClick={startReviews} disabled={busy}>
            {busy ? 'Starting…' : `Start ${selected.size} review${selected.size > 1 ? 's' : ''}`}
          </button>
        )}
      </div>
      <div className="row">
        <input type="search" placeholder="Search models" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search models" />
        <FilterMenu data={data} value={filters} onChange={setFilters} />
        <Pills value={filters} onChange={setFilters} />
      </div>
      {msg && <div className="notice error">{msg}</div>}
      {shown.length + unlinked.length === 0 ? (
        <div className="empty">{data.length ? 'No match.' : 'No models in the repo.'}</div>
      ) : (
        <List data={shown} unlinked={unlinked} repo={repo} selected={selected} setSelected={setSelected} />
      )}
    </div>
  )
}
