import { Fragment, useEffect, useRef, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router'
import { api } from '../api'
import type { IssueDraft, ModelDetail, RegistryVersion, RunSummary, Source } from '../api'
import Tests from './Tests'
import { Ask, FindingTitle, RagIcon } from '../results'
import { Trends } from '../trends'
import { ProofView } from '../proof'
import { Commit, COMPONENTS, gateStates, Help, initials, Tip, Loading, OPINION, OPINION_TONE, ProofLine, Sev, SourceIcon, useLoad, when } from '../ui'

function Owner({ m }: { m: ModelDetail }) {
  const { data: team } = useLoad(api.team)
  const [owner, setOwner] = useState(m.owner)
  const [open, setOpen] = useState(false)
  const [err, setErr] = useState<string | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const close = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false)
    const esc = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('mousedown', close)
    document.addEventListener('keydown', esc)
    return () => {
      document.removeEventListener('mousedown', close)
      document.removeEventListener('keydown', esc)
    }
  }, [])
  async function change(name: string | null) {
    setOpen(false)
    setErr(null)
    try {
      setOwner((await api.setOwner(m.key, name)).owner)
    } catch (e) {
      setErr((e as Error).message)
    }
  }
  const claimed = m.claimed.owner ? String(m.claimed.owner) : null
  const options = [null, ...(team?.people.map((p) => p.name) ?? [])]
  return (
    <>
      {team?.people.length ? (
        <div className="owner" ref={ref}>
          <button className="owner-pill" onClick={() => setOpen(!open)} title={owner ?? 'No owner'} aria-label={`Owner: ${owner ?? 'none'}`} aria-haspopup="listbox" aria-expanded={open}>
            <span className="avatar">{owner ? initials(owner) : '?'}</span>
          </button>
          {open && (
            <ul className="owner-menu" role="listbox" aria-label="Owner">
              {options.map((name) => (
                <li key={name ?? ''} role="option" aria-selected={name === owner}>
                  <button className={name === owner ? 'on' : ''} onClick={() => change(name)}>
                    <span className="avatar">{name ? initials(name) : '?'}</span>
                    {name ?? 'No owner'}
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : (
        <Link to="/people">Add people</Link>
      )}
      {!owner && claimed && (
        <div className="muted small" title="From the old inventory; not confirmed">
          Old inventory: {claimed}
        </div>
      )}
      {err && <div className="flag">{err}</div>}
    </>
  )
}

const SOURCE_LABEL: Record<Source, string> = { git: 'Git', mlflow: 'MLflow' }

const FIX: Record<string, [string, string]> = {
  open: ['No issue', ''],
  issue: ['Issue open', ''],
  proposed: ['Fix in PR', 'amber'],
  merged: ['Fix merged', 'teal'],
  closed: ['Issue closed', 'teal'],
}

/** A finding's GitHub status; links to the PR if there is one, else the issue. */
function Fix({ r }: { r: { status: string; issue: string | null; pr: string | null } }) {
  const [label, tone] = FIX[r.status] ?? [r.status, '']
  const href = r.pr ?? r.issue
  const tag = <span className={`tag ${tone}`}>{label}</span>
  return href ? (
    <a href={href} target="_blank" rel="noreferrer" onClick={(e) => e.stopPropagation()} style={{ marginLeft: 'auto' }}>
      {tag}
    </a>
  ) : (
    <span style={{ marginLeft: 'auto' }}>{tag}</span>
  )
}

/** Proofline's draft of the review's issue, edited by the person who opens it. */
function IssueDialog({ modelKey, onClose, onOpened }: { modelKey: string; onClose: () => void; onOpened: () => void }) {
  const ref = useRef<HTMLDialogElement>(null)
  const [draft, setDraft] = useState<IssueDraft | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    if (!ref.current?.open) ref.current?.showModal()
    api.remediationDraft(modelKey).then(setDraft, (e: Error) => setErr(e.message))
  }, [modelKey])

  async function open() {
    if (!draft) return
    setBusy(true)
    setErr(null)
    try {
      await api.openRemediation(modelKey, draft)
      onOpened()
    } catch (e) {
      setErr((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <dialog ref={ref} className="issue-dialog" onClose={onClose}>
      <h2>Open issue</h2>
      {draft ? (
        <>
          <label>
            Title
            <input type="text" value={draft.title} onChange={(e) => setDraft({ ...draft, title: e.target.value })} />
          </label>
          <label>
            Description
            <textarea className="code" value={draft.body} onChange={(e) => setDraft({ ...draft, body: e.target.value })} />
          </label>
        </>
      ) : (
        !err && <p className="spinner">Loading…</p>
      )}
      {err && <div className="notice error">{err}</div>}
      <div className="row" style={{ justifyContent: 'flex-end' }}>
        <button onClick={() => ref.current?.close()}>Cancel</button>
        <button className="primary" onClick={open} disabled={!draft?.title.trim() || busy}>
          {busy ? 'Opening…' : 'Open on GitHub'}
        </button>
      </div>
    </dialog>
  )
}

function ReviewItem({ r }: { r: RunSummary }) {
  const done = r.status === 'completed'
  return (
    <Link to={`/reviews/${r.run_id}`} className="rel">
      <span className="row" style={{ justifyContent: 'space-between', flexWrap: 'nowrap' }}>
        <span>{when(r.started_at)}</span>
        {r.opinion ? (
          <span className={`tag ${OPINION_TONE[r.opinion] ?? ''}`}>{r.opinion}</span>
        ) : (
          <span className={`tag ${r.escalated ? 'red' : 'amber'}`}>{r.escalated ? 'Escalated' : `At ${r.gate}`}</span>
        )}
      </span>
      {!done && <ProofLine states={gateStates({ done, started: true, at: r.gate, stopped: r.escalated })} />}
    </Link>
  )
}

const FLAG = {
  changed: 'Code in Git has changed since this build',
  unvalidated: 'In use without a passing review',
}

/** One registry version: Git commit → review → aliases. Opens its review if there is one. */
function Version({ v }: { v: RegistryVersion }) {
  const flags = v.flags ?? []
  const body = (
    <>
      <span className="row" style={{ justifyContent: 'space-between', flexWrap: 'nowrap' }}>
        <span className="row" style={{ gap: 8 }}>
          <strong>v{v.version}</strong>
          {flags.length > 0 && (
            <span className="warn-icon" title={flags.map((f) => FLAG[f]).join('\n')} aria-label={flags.map((f) => FLAG[f]).join('. ')}>
              <svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor">
                <path d="M8 1.5 15 14H1L8 1.5Zm-.8 4.5v4h1.6V6H7.2Zm0 5.2v1.6h1.6v-1.6H7.2Z" />
              </svg>
            </span>
          )}
        </span>
        <span className="row" style={{ gap: 6 }}>
          {v.in_use && (
            <span className="tag violet" title="MLflow alias: production">
              In use
            </span>
          )}
          {v.validated && (
            <span className="tag teal" title="MLflow alias: validated">
              Validated
            </span>
          )}
        </span>
      </span>
      <span className="chain">
        {v.commit && (
          <>
            <Commit sha={v.commit} warn={flags.includes('changed')} />
            <span className="to">→</span>
          </>
        )}
        <span className={v.opinion ? '' : flags.includes('unvalidated') ? 'flag' : ''}>{OPINION[v.opinion ?? ''] ?? 'Not reviewed'}</span>
      </span>
    </>
  )
  return v.run_id ? (
    <Link to={`/reviews/${v.run_id}`} className="rel ver">
      {body}
    </Link>
  ) : (
    <div className="rel static ver">{body}</div>
  )
}

/** The model owner's notes for this model's agents (context.md in its folder). */
function Notes({ modelKey }: { modelKey: string }) {
  const { data, error, setData } = useLoad(() => api.modelNotes(modelKey), [modelKey])
  const [text, setText] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  if (error) return null // no model repo connected: nowhere to keep notes
  const value = text ?? data?.text ?? ''
  async function save() {
    try {
      await api.saveModelNotes(modelKey, value)
      setData({ text: value })
      setText(null)
      setMsg('Saved')
    } catch (e) {
      setMsg((e as Error).message)
    }
  }
  return (
    <section className="card" aria-label="Notes for agents">
      <h2 className="card-label">
        Notes for agents
        <Help>
          Background for this model’s agents, such as its history or known issues. Guides wording only, never numbers or severities. The
          validator never sees it.
        </Help>
      </h2>
      <div className="stack" style={{ gap: 8, padding: '6px 20px 16px' }}>
        <textarea value={value} onChange={(e) => (setMsg(null), setText(e.target.value))} placeholder="None" aria-label="Notes for agents" disabled={!data} />
        {(text !== null && text !== data?.text) || msg ? (
          <div className="row" style={{ gap: 8 }}>
            {text !== null && text !== data?.text && (
              <button className="sm primary" onClick={save}>
                Save
              </button>
            )}
            {msg && <span className="muted small">{msg}</span>}
          </div>
        ) : null}
      </div>
    </section>
  )
}

export default function Model() {
  const { key = '' } = useParams()
  const navigate = useNavigate()
  const { data: m, error, reload } = useLoad(() => api.model(key), [key], `model:${key}`)
  const [drafting, setDrafting] = useState(() => window.location.hash === '#issue')
  const { hash } = useLocation()
  useEffect(() => {
    if (hash === '#issue') setDrafting(true) // also when the tour links here from the same page
  }, [hash])
  const [busy, setBusy] = useState<string | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  const [tab, setTab] = useState<'tests' | 'findings' | 'drift' | 'performance'>('tests')
  const { data: monitoring } = useLoad(() => api.monitoring(key), [key], `monitoring:${key}`)
  const [focus, setFocus] = useState<string | null>(null)
  const [opened, setOpened] = useState<string[]>([])
  if (!m) return <Loading error={error} />
  const trends = monitoring?.models[0]

  const h = m.health
  const rem = h.remediation
  const fixing = !!rem?.total && !rem.ready
  const inv = (m.inventory ?? {}) as Record<string, unknown>
  const pending = m.runs.find((r) => r.status !== 'completed')
  const opinion = m.runs.find((r) => r.opinion)?.opinion ?? null

  async function start() {
    setBusy('Starting…')
    try {
      const run = await api.startRun(key, 'replay')
      navigate(`/reviews/${run.run_id}`)
    } catch (e) {
      setMsg((e as Error).message)
      setBusy(null)
    }
  }

  function closeDraft() {
    setDrafting(false)
    if (window.location.hash) window.history.replaceState(null, '', window.location.pathname)
  }

  return (
    <div className="stack" style={{ gap: 20 }}>
      <p className="muted small">
        <Link to="/models">Models</Link>
      </p>
      {msg && <div className="notice error">{msg}</div>}

      <header className="model-head">
        <div className="model-title">
          <h1>{m.name}</h1>
          <p className="muted">{String(inv.intended_use ?? m.claimed.intended_use ?? '')}</p>
          {m.provenance?.origin === 'third_party' && (
            <p className="small">
              <a href={m.provenance.url ?? undefined} target="_blank" rel="noreferrer">
                {m.provenance.source}
              </a>
              {m.provenance.licence && <span className="muted"> · {m.provenance.licence}</span>}
              <span className="muted"> · code Proofline has never seen</span>
            </p>
          )}
        </div>
        {pending ? (
          <Link to={`/reviews/${pending.run_id}`}>
            <button className="sign">{pending.escalated ? 'Open review' : `Sign ${pending.gate}`}</button>
          </Link>
        ) : (
          <div className="row">
            {h.validated_run && !rem?.issue_url && (
              <button className={fixing ? 'primary' : ''} data-tour="issue" onClick={() => setDrafting(true)}>
                Open issue
              </button>
            )}
            {rem?.issue_url && (
              <a href={rem.issue_url} target="_blank" rel="noreferrer">
                <button data-tour="issue">View issue</button>
              </a>
            )}
            {!fixing && (
              <button className="primary" onClick={start} disabled={!!busy}>
                {busy ?? 'Start review'}
              </button>
            )}
          </div>
        )}
        <dl className="model-facts">
          <div>
            <dt>Owner</dt>
            <dd>
              <Owner m={m} />
            </dd>
          </div>
          <div>
            <dt>Risk tier</dt>
            <dd>{h.tier ? <span className={`tier-badge t${h.tier}`}>Tier {h.tier}</span> : <span className="muted">None</span>}</dd>
          </div>
          <div>
            <dt>Category</dt>
            <dd>{h.category ?? <span className="muted">Unknown</span>}</dd>
          </div>
          <div>
            <dt>Location</dt>
            <dd className="row" style={{ gap: 12 }}>
              {h.sources.length ? (
                h.sources.map((s) => (
                  <span key={s} className="row" style={{ gap: 6 }}>
                    <SourceIcon s={s} />
                    {SOURCE_LABEL[s]}
                  </span>
                ))
              ) : (
                <span className="muted">Unknown</span>
              )}
            </dd>
          </div>
        </dl>
      </header>
      {drafting && h.validated_run && !rem?.issue_url && (
        <IssueDialog
          modelKey={key}
          onClose={closeDraft}
          onOpened={() => {
            closeDraft()
            reload()
          }}
        />
      )}

      <div className="model">
        <aside className="stack" style={{ gap: 16 }}>
          <section className="card" aria-label="Opinion">
            <div className={`verdict ${opinion ? (OPINION_TONE[opinion] ?? '') : ''}`}>{opinion ?? 'Not reviewed'}</div>
            <ul className="health-list">
              {COMPONENTS.map(([full]) => {
                const c = h.components.find((x) => x.name === full)
                return (
                  <Tip as="li" key={full} tip={c?.detail}>
                    {full}
                    <RagIcon rag={c?.rag ?? 'N/A'} />
                  </Tip>
                )
              })}
            </ul>
          </section>

          <section className="card" aria-label="History">
            <h2 className="card-label">Reviews</h2>
            {m.runs.length ? m.runs.map((r) => <ReviewItem key={r.run_id} r={r} />) : <p className="card-none">None yet.</p>}
            <h2 className="card-label sep" data-tour="versions">Versions</h2>
            {m.registry.length ? m.registry.map((v) => <Version key={v.version} v={v} />) : <p className="card-none">None yet.</p>}
          </section>

          <Notes modelKey={m.key} />
        </aside>

        <section className="card model-main">
          <div className="tabs" role="tablist">
            <button role="tab" aria-selected={tab === 'tests'} className={tab === 'tests' ? 'on' : ''} onClick={() => setTab('tests')}>
              Tests
            </button>
            <button role="tab" aria-selected={tab === 'findings'} className={tab === 'findings' ? 'on' : ''} onClick={() => setTab('findings')}>
              Findings <span className="count">{m.findings.length}</span>
            </button>
            <button role="tab" aria-selected={tab === 'drift'} className={tab === 'drift' ? 'on' : ''} onClick={() => setTab('drift')}>
              Document drift <span className="count">{m.drift.length}</span>
            </button>
            {trends && (
              <button role="tab" aria-selected={tab === 'performance'} className={tab === 'performance' ? 'on' : ''} onClick={() => setTab('performance')}>
                Performance
              </button>
            )}
          </div>
          <div className="model-tab">
            {tab === 'performance' && trends ? (
              <Trends t={trends} />
            ) : tab === 'tests' ? (
              <Tests
                modelKey={m.key}
                registry={m.registry}
                onFinding={(id) => {
                  setFocus(id)
                  setTab('findings')
                }}
              />
            ) : tab === 'findings' ? (
              m.findings.length === 0 ? (
                <div className="empty">None yet.</div>
              ) : (
                <ul className="tl-items">
                  {m.findings.map((f) => (
                    <li key={f.id}>
                      <details
                        style={{ flex: 1 }}
                        open={focus === f.id}
                        ref={(el) => { if (el && focus === f.id) el.scrollIntoView({ block: 'center' }) }}
                        onToggle={(e) => e.currentTarget.open && setOpened((o) => (o.includes(f.id) ? o : [...o, f.id]))}
                      >
                        <summary className="row" style={{ gap: 10 }}>
                          <Sev s={f.severity} />
                          <FindingTitle title={f.title} plain={f.plain} />
                          {f.status === 'rejected' && <span className="tag">Rejected at G4</span>}
                          {f.status === 'edited' && <span className="tag amber">Edited by {f.edited_by}</span>}
                          {f.remediation && <Fix r={f.remediation} />}
                        </summary>
                        <Ask items={[['Document says', f.plain?.doc_says], ['Code does', f.plain?.code_does]]} />
                        {!f.plain && (
                          <p className="muted" style={{ margin: '8px 0 0' }}>
                            {f.description}
                          </p>
                        )}
                        {h.validated_run && (opened.includes(f.id) || focus === f.id) && (
                          <ProofView runId={h.validated_run} findingId={f.id} />
                        )}
                      </details>
                    </li>
                  ))}
                </ul>
              )
            ) : m.drift.length === 0 ? (
              <div className="empty">None yet.</div>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th style={{ width: 110 }} />
                    <th>The document says</th>
                    <th>The code does</th>
                  </tr>
                </thead>
                <tbody>
                  {m.drift.map((d) => (
                    <Fragment key={d.id}>
                      <tr className="link" onClick={() => setFocus(focus === d.id ? null : d.id)} aria-expanded={focus === d.id}>
                        <td title={d.category}>
                          <div className="stack" style={{ gap: 4, alignItems: 'flex-start' }}>
                            <Sev s={d.severity} />
                            <FoundBy by={d.found_by} />
                          </div>
                        </td>
                        <td>{d.doc_says}</td>
                        <td>{d.code_does}</td>
                      </tr>
                      {focus === d.id && m.drift_run && (
                        <tr>
                          <td colSpan={3}>
                            <ProofView runId={m.drift_run} findingId={d.id} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </section>
      </div>
    </div>
  )
}

/** Who found a drift item: code comparing facts (teal), the Document agent (violet), or both. */
function FoundBy({ by }: { by?: 'rule' | 'agent' | 'both' }) {
  if (!by) return null
  return (
    <span className="row" style={{ gap: 4 }}>
      {by !== 'agent' && <span className="tag teal" title="Found by code comparing the document's facts with the code's">Rule</span>}
      {by !== 'rule' && <span className="tag violet" title="Found by the Document agent">Agent</span>}
    </span>
  )
}
