import { useEffect, useRef, useState } from 'react'
import { Link, useParams } from 'react-router'
import { api } from '../api'
import type { Approval, Decision, GateId, GateItem, GatePayload, Person, Role, RunState, ThreadEntry } from '../api'
import { Diff, GATES, gateStates, Help, initials, Loading, OPINION, ROLE, setMe, Sev, SHORT_ROLE, useLoad, useMe, when } from '../ui'
import type { NodeState } from '../ui'
import { ParityPanel } from '../parity'
import { ProofView } from '../proof'
import { FindingTitle } from '../results'
import { tourSays } from '../tour'
import { useReviews } from './Reviews'

/** Who produced a line: shown as groups, the reviewer's own checks first. */
const GROUPS: [string, string][] = [
  ['check', 'Needs your check'],
  ['agent', 'Drafted by agent'],
  ['code', 'Verified by code'],
]

/** What approving each gate means. */
const WHAT: Record<GateId, string> = {
  G1: 'Confirm the model, its inputs and its risk tier.',
  G2: 'Confirm the regenerated document and where the old one drifted from the code.',
  G3: 'Confirm the Python rebuild reproduces the legacy model.',
  G4: 'Confirm the findings and give the validation opinion.',
  G5: 'Release the validation report.',
}

function Who({ a }: { a: Approval }) {
  return (
    <span className={`who ${a.decision}`} title={`${ROLE[a.role] ?? a.role}: ${a.decision === 'approve' ? 'approved' : 'rejected'}`}>
      <span className="avatar">{initials(a.reviewer)}</span>
      {a.reviewer}
    </span>
  )
}

/** "Label (qualifier): value" → label and value; the group already says who wrote it. */
function parts(text: string): [string | null, string] {
  const at = text.indexOf(': ')
  if (at < 1 || at > 60) return [null, text]
  return [text.slice(0, at).replace(/ \((LLM draft|claimed, untrusted|IV)\)| to approve/g, ''), text.slice(at + 2)]
}

function Item({ text }: { text: string }) {
  const [head, ...rest] = text.split('\n')
  const [label, value] = parts(head)
  const hash = /^hash ([0-9a-f]{8,})$/.exec(value)
  return (
    <li>
      {label && <span className="tl-label">{label}</span>}
      <div>
        {rest.length ? (
          <details>
            <summary>{value}</summary>
            <Diff text={rest.join('\n')} />
          </details>
        ) : hash ? (
          <>
            As set in Settings <Help>Configuration hash {hash[1]}</Help>
          </>
        ) : (
          value
        )}
      </div>
    </li>
  )
}

const FACTS = ['Model', 'Language', 'Target', 'Risk tier']

function Summary({ gate }: { gate: GatePayload }) {
  const text = gate.summary.replace(/\s*\[\^\d+\]/g, '')
  const facts = text.split(' · ')
  if (gate.gate !== 'G1' || facts.length !== FACTS.length) return <p className="tl-summary">{text}</p>
  return (
    <dl className="tl-facts">
      {facts.map((f, i) => (
        <div key={i}>
          <dt>{FACTS[i]}</dt>
          <dd>{f.replace(/^(target|Tier) /, '')}</dd>
        </div>
      ))}
    </dl>
  )
}

function GateBody({ run, gate }: { run: RunState; gate: GatePayload }) {
  const rows = (gate.items ?? []).map((it, i) => ({ it, source: gate.item_sources?.[i] ?? 'code' }))
  const lines = rows.filter((r): r is { it: string; source: string } => typeof r.it === 'string')
  const files = rows.flatMap((r) => (typeof r.it === 'string' ? [] : [r.it as Exclude<GateItem, string>]))
  const rebuild = gate.gate === 'G3' && lines.length > 0 // the parity panel replaces the text lines
  return (
    <div className="tl-part stack" style={{ gap: 16 }}>
      <div>
        <h3>{gate.title}</h3>
        <p className="muted">{WHAT[gate.gate]}</p>
      </div>
      {rebuild && <ParityPanel runId={run.run_id} signOff={false} />}
      {!rebuild && gate.summary && <Summary gate={gate} />}
      {gate.notice && <div className="notice info">{gate.notice}</div>}
      {(gate.warnings ?? []).length > 0 && (
        <div className="notice warn">
          {(gate.warnings ?? []).map((w) => (
            <div key={w}>{w}</div>
          ))}
        </div>
      )}
      {!rebuild &&
        GROUPS.map(([source, title]) => {
          const own = lines.filter((r) => r.source === source)
          return own.length === 0 ? null : (
            <section key={source} className={`tl-group ${source}`}>
              <h4>
                <span className={`src ${source}`} />
                {title}
              </h4>
              <ul className="tl-items">
                {own.map((r, i) => (
                  <Item key={i} text={r.it} />
                ))}
              </ul>
            </section>
          )
        })}
      {(files.length > 0 || (gate.evidence ?? []).length > 0) && (
        <div className="row" style={{ gap: 18 }}>
          {files.map((f) => (
            <Link key={f.file} to={`/reviews/${run.run_id}/report?file=${f.file}`}>
              {f.label}
            </Link>
          ))}
          {(gate.evidence ?? []).length > 0 && (
            <details className="tl-evidence">
              <summary className="muted small">Evidence {(gate.evidence ?? []).length}</summary>
              <div className="row" style={{ gap: 6, marginTop: 8 }}>
                {(gate.evidence ?? []).map((e) => (
                  <span key={e} className="ev">
                    {e}
                  </span>
                ))}
              </div>
            </details>
          )}
        </div>
      )}
    </div>
  )
}

function Signed({ approvals }: { approvals: Approval[] }) {
  return (
    <div className="tl-part tl-signed">
      {approvals.map((a, i) => (
        <div key={i} className="tl-sig">
          <Who a={a} />
          <span className="muted small">{ROLE[a.role] ?? a.role}</span>
          <span className={`tag ${a.decision === 'approve' ? 'teal' : 'red'}`}>
            {a.decision === 'approve' ? 'Approved' : 'Rejected'}
          </span>
          {a.scripted && <span className="tag">Scripted</span>}
          {a.comment && <span className="tl-comment">{a.comment}</span>}
        </div>
      ))}
    </div>
  )
}

const norm = (n: string) => n.trim().toLowerCase()

const KIND: Record<string, [string, string]> = {
  approve: ['Approved', 'teal'],
  reject: ['Changes requested', 'red'],
}

/** A gate's conversation: comments, change requests and approvals, oldest first. */
function Thread({ entries }: { entries: ThreadEntry[] }) {
  if (!entries.length) return null
  return (
    <ol className="tl-part thread">
      {entries.map((e, i) => (
        <li key={i} className={e.kind}>
          <span className="avatar">{initials(e.author)}</span>
          <div>
            <div className="thread-head">
              <strong>{e.author}</strong>
              {e.role && <span className="muted small">{SHORT_ROLE[e.role] ?? e.role}</span>}
              {KIND[e.kind] && (
                <span className={`tag ${KIND[e.kind][1]}`}>{e.held ? 'Approved · waiting for others' : KIND[e.kind][0]}</span>
              )}
              {e.scripted && <span className="tag">Scripted</span>}
              <span className="muted small">{when(e.at)}</span>
            </div>
            {e.text && <p>{e.text}</p>}
          </div>
        </li>
      ))}
    </ol>
  )
}

function SignOff({ run, gate, people, onDone }: { run: RunState; gate: GatePayload; people: Person[]; onDone: (r: RunState) => void }) {
  const seen = useRef(Date.now())
  const me = useMe()
  const assigned = run.assigned ?? {}
  const held = (run.pending ?? []).filter((p) => p.gate === gate.gate)
  const heldRole = (r: string) => held.find((p) => p.role === r)
  // Separation of duties (C14): whoever signed G3 cannot sign G4; one person signs one role at a gate.
  const g3 = new Set(
    run.approvals.filter((a) => a.gate === 'G3' && a.decision === 'approve').map((a) => norm(a.reviewer)),
  )
  const barred = (name: string) => (gate.gate === 'G4' && g3.has(norm(name))) || held.some((p) => norm(p.reviewer) === norm(name))
  const open = gate.roles.filter((r) => !heldRole(r))
  const mine = people.length
    ? open.find((r) => !!me && !barred(me) && people.some((p) => p.name === me && p.roles.includes(r as Role)))
    : open[0]
  const [typed, setTyped] = useState(me)
  const author = people.length ? me : typed
  const [text, setText] = useState('')
  const [opinion, setOpinion] = useState('')
  const [rationale, setRationale] = useState('')
  const [rejected, setRejected] = useState<string[]>([])
  const [proofOf, setProofOf] = useState<string | null>(null)
  const [editing, setEditing] = useState<string | null>(null)
  const [texts, setTexts] = useState<Record<string, Record<string, string>>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const isG4 = gate.gate === 'G4'
  // on the tour, the form starts with what this signer would write
  useEffect(() => {
    const says = tourSays(gate.gate, mine)
    if (!says) return
    setText(says.comment)
    setOpinion(says.opinion ?? '')
    setRationale(says.rationale ?? '')
  }, [gate.gate, mine])
  const allowed = new Set(gate.allowed_opinions ?? [])
  const next = GATES[GATES.findIndex((g) => g.id === gate.gate) + 1]
  const othersLeft = open.filter((r) => r !== mine)

  async function act(fn: () => Promise<void>) {
    setError(null)
    if (!author.trim()) return setError('Choose who you are first.')
    setBusy(true)
    try {
      await fn()
      setText('')
    } catch (err) {
      setError((err as Error).message)
    }
    setBusy(false)
  }

  const comment = () =>
    act(async () => {
      if (!text.trim()) throw new Error('Write a comment first.')
      const thread = await api.comment(run.run_id, { gate: gate.gate, author: author.trim(), text, role: mine })
      onDone({ ...run, thread })
    })

  const decide = (decision: 'approve' | 'reject') =>
    act(async () => {
      if (!mine) return
      if (decision === 'reject' && !text.trim()) throw new Error('Say what should change.')
      const edits: Record<string, unknown> = {}
      if (isG4 && mine === 'independent_validator' && decision === 'approve') {
        edits.opinion = opinion || null
        edits.opinion_rationale = rationale
      }
      if (isG4 && rejected.length) edits.findings = Object.fromEntries(rejected.map((id) => [id, 'rejected']))
      if (isG4 && Object.keys(texts).length) edits.finding_text = texts
      const d: Decision = {
        gate: gate.gate,
        role: mine,
        reviewer: author.trim(),
        decision,
        comment: text,
        edits,
        seconds_spent: Math.round((Date.now() - seen.current) / 1000),
      }
      if (!me && !people.length) setMe(author)
      const res = await api.decide(run.run_id, [d])
      if (res.gate?.gate === gate.gate && res.gate.error) setError(res.gate.error)
      onDone(res)
    })

  return (
    <form className="tl-part tl-form stack" onSubmit={(e) => e.preventDefault()} style={{ gap: 14 }}>
      <div className="roles" data-tour="signers">
        {gate.roles.map((role) => {
          const h = heldRole(role)
          const who = h?.reviewer ?? (role === mine ? author : assigned[role]) ?? ''
          return (
            <span key={role} className={`role-chip${h ? ' done' : role === mine ? ' you' : ''}`} title={ROLE[role] ?? role}>
              <span className="avatar">{who ? initials(who) : '?'}</span>
              {who || (SHORT_ROLE[role] ?? role)}
              <span className="muted small">{h ? 'Approved' : role === mine ? 'You' : 'Waiting'}</span>
            </span>
          )
        })}
      </div>

      {!people.length && (
        <label>
          Your name
          <input type="text" value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="name" />
        </label>
      )}
      <textarea
        rows={2}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={mine ? 'Comment, or say what should change' : 'Comment'}
        aria-label="Comment"
      />

      {isG4 && mine && (
        <div className="stack" style={{ gap: 12 }}>
          <label>
            Validation opinion
            <select value={opinion} onChange={(e) => setOpinion(e.target.value)}>
              <option value="">Choose</option>
              {(gate.opinions ?? []).map((o) => (
                <option key={o} value={o}>
                  {OPINION[o]}
                  {allowed.size > 0 && !allowed.has(o) ? ' (below the floor if all findings stand)' : ''}
                </option>
              ))}
            </select>
          </label>
          <label>
            Rationale
            <textarea rows={2} value={rationale} onChange={(e) => setRationale(e.target.value)} />
          </label>
          {gate.findings && (
            <label>
              Findings you reject
              <div className="checks">
                {gate.findings.map((f) => (
                  <label key={f.id}>
                    <input
                      type="checkbox"
                      checked={rejected.includes(f.id)}
                      onChange={(e) =>
                        setRejected((r) => (e.target.checked ? [...r, f.id] : r.filter((x) => x !== f.id)))
                      }
                    />
                    <span>
                      <Sev s={f.severity} /> {f.id} {texts[f.id]?.title ?? <FindingTitle title={f.title} plain={f.plain} />}
                      {texts[f.id] && <span className="tag amber">Edited</span>}
                    </span>
                    <button
                      type="button"
                      className="link small"
                      aria-expanded={editing === f.id}
                      onClick={(e) => {
                        e.preventDefault()
                        setEditing(editing === f.id ? null : f.id)
                      }}
                    >
                      Edit
                    </button>
                    <button
                      type="button"
                      className="link small"
                      data-tour="proof"
                      aria-expanded={proofOf === f.id}
                      onClick={(e) => {
                        e.preventDefault()
                        setProofOf(proofOf === f.id ? null : f.id)
                      }}
                    >
                      Proof
                    </button>
                  </label>
                ))}
              </div>
              {editing && <FindingEdit f={gate.findings.find((f) => f.id === editing)!} value={texts[editing]} onChange={(v) => setTexts((t) => {
                const { [editing]: _, ...rest } = t
                return v ? { ...rest, [editing]: v } : rest
              })} />}
              {proofOf && <ProofView runId={run.run_id} findingId={proofOf} />}
            </label>
          )}
        </div>
      )}

      {error && <div className="notice error">{error}</div>}
      {!author && people.length > 0 && <p className="muted small">Choose who you are in the sidebar.</p>}
      <div className="row" style={{ justifyContent: 'flex-end' }}>
        {mine && <span className="muted small" style={{ marginRight: 'auto' }}>Signing as {ROLE[mine] ?? mine}</span>}
        <button type="button" onClick={comment} disabled={busy || !text.trim()}>
          Comment
        </button>
        {mine && (
          <>
            <button type="button" className="danger" onClick={() => decide('reject')} disabled={busy}>
              Request changes
            </button>
            <button type="button" className="sign" data-tour="approve" onClick={() => decide('approve')} disabled={busy}>
              {busy ? 'Recording…' : othersLeft.length || !next ? 'Approve' : `Approve and start ${next.label}`}
            </button>
          </>
        )}
      </div>
    </form>
  )
}

type EditableFinding = { id: string; title: string; description: string; recommendation: string }
const FIELDS = ['title', 'description', 'recommendation'] as const

/** The independent validator's rewrite of one finding; only changed fields are sent, severity stays with the rules. */
function FindingEdit({ f, value, onChange }: { f: EditableFinding; value?: Record<string, string>; onChange: (v: Record<string, string> | null) => void }) {
  const set = (k: (typeof FIELDS)[number], text: string) => {
    const next = { ...value, [k]: text }
    if (text === f[k]) delete next[k]
    onChange(Object.keys(next).length ? next : null)
  }
  return (
    <div className="stack" style={{ gap: 8 }}>
      {FIELDS.map((k) => (
        <label key={k}>
          {k[0].toUpperCase() + k.slice(1)}
          <textarea rows={k === 'title' ? 1 : 3} value={value?.[k] ?? f[k]} onChange={(e) => set(k, e.target.value)} />
        </label>
      ))}
      <p className="muted small">Numbers stay as {'{{E:…}}'} references.</p>
    </div>
  )
}

/** Why the review exists, before the gates. */
function Origin({ run }: { run: RunState }) {
  const t = run.trigger
  const month = t && new Date(`${t.month}-01`).toLocaleDateString('en-IE', { month: 'short', year: 'numeric' })
  return (
    <dl className="tl-facts origin">
      <div>
        <dt>Reason</dt>
        <dd>
          {t ? (
            <>
              <span className="tag red">Monitoring breach</span> {t.metric} {t.value.toFixed(2)} in {month}
              {t.simulated && <span className="muted"> (simulated data)</span>}
            </>
          ) : run.started_by ? (
            <span className="who">
              <span className="avatar">{initials(run.started_by)}</span>
              Started by {run.started_by}
            </span>
          ) : (
            'Started by a person'
          )}
        </dd>
      </div>
      <div>
        <dt>Model owner</dt>
        <dd>{run.owner ?? 'Not set'}</dd>
      </div>
      <div>
        <dt>Started</dt>
        <dd title={run.run_id}>{when(run.started_at)}</dd>
      </div>
    </dl>
  )
}

function Timeline({ run, states, people, onDone }: { run: RunState; states: NodeState[]; people: Person[]; onDone: (r: RunState) => void }) {
  const [open, setOpen] = useState<Set<GateId>>(new Set(run.gate ? [run.gate.gate] : []))
  const payloads = new Map([...run.history, ...(run.gate ? [run.gate] : [])].map((p) => [p.gate, p]))
  const toggle = (g: GateId) =>
    setOpen((s) => {
      const n = new Set(s)
      if (n.has(g)) n.delete(g)
      else n.add(g)
      return n
    })
  return (
    <ol className="tl">
      {GATES.map((g, i) => {
        const state = states[i]
        const payload = payloads.get(g.id)
        const signs = run.approvals.filter((a) => a.gate === g.id)
        const latest = signs.filter((a) => a.decision === 'approve')
        const isOpen = !!payload && open.has(g.id)
        const current = run.gate?.gate === g.id
        return (
          <li key={g.id} className={`tl-gate ${state}${isOpen ? ' open' : ''}`} data-tour={g.id}>
            <span className="tl-dot" />
            <button
              className="tl-head"
              onClick={() => payload && toggle(g.id)}
              disabled={!payload}
              aria-expanded={payload ? isOpen : undefined}
            >
              <span className="tl-title">
                {g.id} {g.label}
              </span>
              <span className="row" style={{ gap: 14 }}>
                {current ? (
                  <span className="tag amber">
                    {run.gate!.roles.map((r) => run.assigned?.[r] ?? ROLE[r] ?? r).join(' and ')}
                  </span>
                ) : state === 'stopped' ? (
                  <span className="tag red">Stopped</span>
                ) : (
                  latest.map((a, k) => <Who key={k} a={a} />)
                )}
                {payload && <span className="tl-chev" aria-hidden />}
              </span>
            </button>
            {isOpen && payload && (
              <div className="tl-body">
                <GateBody run={run} gate={payload} />
                {run.thread ? (
                  <Thread entries={run.thread.filter((e) => e.gate === g.id)} />
                ) : (
                  signs.length > 0 && <Signed approvals={signs} />
                )}
                {current && (
                  <SignOff key={`${g.id}-${run.approvals.length}-${run.pending?.length ?? 0}-${run.thread?.length ?? 0}`} run={run} gate={payload} people={people} onDone={onDone} />
                )}
              </div>
            )}
          </li>
        )
      })}
    </ol>
  )
}

export default function Review() {
  const { id = '' } = useParams()
  const { data: run, error, setData, reload } = useLoad(() => api.run(id), [id])
  const { data: team } = useLoad(api.team)
  const list = useReviews()
  const [busy, setBusy] = useState(false)
  const at = run?.gate?.gate
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [at])
  if (!run) return <Loading error={error} />

  const done = run.status === 'completed'
  const stopped = run.status === 'escalated'
  const lastApproved = [...run.approvals].reverse().find((a) => a.decision === 'approve')
  const stoppedAt = stopped ? GATES[Math.min(GATES.findIndex((g) => g.id === lastApproved?.gate) + 1, 4)].id : null
  const states = gateStates({ done, started: true, at: at ?? stoppedAt, stopped })

  const onDone = (r: RunState) => {
    setData(r)
    list?.refresh()
  }

  async function retry() {
    setBusy(true)
    try {
      setData(await api.retry(id))
    } catch {
      reload()
    }
    setBusy(false)
  }

  return (
    <div className="stack" style={{ gap: 24 }}>
      <div className="page-head" style={{ marginBottom: 0 }}>
        <div>
          <h1>
            <Link to={`/models/${run.model_key}`} style={{ color: 'inherit' }}>
              {run.model_key.toUpperCase()} · {run.model_name ?? ''}
            </Link>
          </h1>
        </div>
        <div className="row">
          {run.scripted && <span className="tag">Scripted</span>}
          {run.files.includes('report.html') && (
            <Link to={`/reviews/${run.run_id}/report`}>
              <button className="primary" data-tour="report">Report</button>
            </Link>
          )}
        </div>
      </div>

      <Origin run={run} />

      {done && (
        <div className="notice ok">
          Opinion: <strong>{run.opinion ?? '—'}</strong>
        </div>
      )}
      {stopped && <div className="notice error">Stopped at {stoppedAt}. A person decides what happens next.</div>}
      {run.status === 'stopped in a stage' && (
        <div className="notice error row" style={{ justifyContent: 'space-between' }}>
          Stopped inside a stage (AI quota or network).
          <button onClick={retry} disabled={busy}>
            Retry
          </button>
        </div>
      )}
      {run.status === 'no checkpoint' && <div className="notice info">No checkpoint on this machine; saved files only.</div>}

      {team && <Timeline key={at ?? 'none'} run={run} states={states} people={team.people} onDone={onDone} />}
    </div>
  )
}
