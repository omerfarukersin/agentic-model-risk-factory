import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router'
import { api } from '../api'
import type { ContextFile, RepoSettings, SettingsForm } from '../api'
import { Help, Loading, Pencil, SaveBar, SourceIcon, Trash, useLoad } from '../ui'
import Assignment from './Assignment'

type Msg = { ok: boolean; text: string } | null
const SAVED_SETTINGS = 'Saved · the validator approves the change at the next G1'

/* ------------------------------------------------------------------ sources */
const KINDS = {
  git: { label: 'Git', placeholder: '/path/to/model-repo', help: 'A folder holding the bank’s models, one folder each under models/. Its proofline.yaml and context notes are edited on this page.' },
  mlflow: { label: 'MLflow', placeholder: 'sqlite:///mlflow.db · https://… · databricks · azureml://…', help: 'An MLflow tracking URI: a local file, an MLflow server, Databricks or an Azure ML workspace. Read only.' },
} as const
type Kind = keyof typeof KINDS

function SourceList({ onChange }: { onChange: () => void }) {
  const { data, error, setData } = useLoad(api.sources)
  const [editing, setEditing] = useState<Kind | null>(null)
  const [draft, setDraft] = useState('')
  const [removing, setRemoving] = useState<Kind | null>(null)
  const [msg, setMsg] = useState<string | null>(null)
  if (!data) return <Loading error={error} />

  async function save(kind: Kind, value: string | null) {
    try {
      setData(await api.saveSource(kind, value))
      setEditing(null)
      setRemoving(null)
      setMsg(null)
      onChange()
    } catch (e) {
      setMsg((e as Error).message)
    }
  }
  const open = (kind: Kind, value: string | null | undefined) => (setEditing(kind), setDraft(value ?? ''), setMsg(null))
  const rows: { kind: Kind; on: boolean; name: React.ReactNode; value: string; models: number }[] = []
  if (data.git.connected || editing === 'git')
    rows.push({
      kind: 'git',
      on: data.git.connected,
      name: data.git.remote ? <a href={data.git.remote} target="_blank" rel="noreferrer">{data.git.name}</a> : data.git.name,
      value: data.git.path ?? '',
      models: data.git.models,
    })
  if (data.registry.connected || editing === 'mlflow')
    rows.push({ kind: 'mlflow', on: data.registry.connected, name: data.registry.kind === KINDS.mlflow.label ? 'Model registry' : data.registry.kind, value: data.registry.uri ?? '', models: data.registry.models })
  const missing = (Object.keys(KINDS) as Kind[]).filter((k) => !rows.some((r) => r.kind === k))

  return (
    <section className="stack" style={{ gap: 12 }}>
      <div className="sentences">
        {rows.map((r) => (
          <div className="conn" key={r.kind}>
            <span className={`hdot sm ${r.on ? 'Green' : 'NA'}`} />
            <SourceIcon s={r.kind} />
            <strong style={{ minWidth: 92, whiteSpace: 'nowrap' }}>
              {KINDS[r.kind].label}
              <Help>{KINDS[r.kind].help}</Help>
            </strong>
            {editing === r.kind ? (
              <>
                <input type="text" value={draft} onChange={(e) => setDraft(e.target.value)} placeholder={KINDS[r.kind].placeholder} aria-label={`${KINDS[r.kind].label} location`} autoFocus />
                <span className="end">
                  <button onClick={() => setEditing(null)}>Cancel</button>
                  <button className="primary" disabled={!draft.trim()} onClick={() => save(r.kind, draft)}>
                    Connect
                  </button>
                </span>
              </>
            ) : (
              <>
                <span title={r.value}>{r.name}</span>
                <span className="muted">{r.models} models</span>
                <span className="end">
                  {removing === r.kind ? (
                    <>
                      <button onClick={() => setRemoving(null)}>Keep</button>
                      <button className="danger" onClick={() => save(r.kind, null)}>
                        Disconnect
                      </button>
                    </>
                  ) : (
                    <>
                      <button className="icon" onClick={() => open(r.kind, r.value)} aria-label={`Edit ${KINDS[r.kind].label}`} title="Edit">
                        <Pencil />
                      </button>
                      <button className="icon danger" onClick={() => setRemoving(r.kind)} aria-label={`Disconnect ${KINDS[r.kind].label}`} title="Disconnect">
                        <Trash />
                      </button>
                    </>
                  )}
                </span>
              </>
            )}
          </div>
        ))}
        {!rows.length && <div className="conn muted">Nothing connected: showing the built-in example models.</div>}
      </div>
      {missing.length > 0 && !editing && (
        <div className="row">
          {missing.map((k) => (
            <button key={k} className="sm" onClick={() => open(k, '')}>
              <SourceIcon s={k} /> Connect {KINDS[k].label}
            </button>
          ))}
        </div>
      )}
      {msg && <div className="notice error">{msg}</div>}
    </section>
  )
}

/* ------------------------------------------------------------------ stages */
const STAGES = [
  { key: 'discover', gate: 'G1', label: 'Inventory', role: 'fast' },
  { key: 'document', gate: 'G2', label: 'Documentation', role: 'strong' },
  { key: 'redevelop', gate: 'G3', label: 'Rebuild', role: 'coder' },
  { key: 'validate', gate: 'G4', label: 'Validation', role: 'validator' },
  { key: 'report', gate: 'G5', label: 'Report', role: 'strong' },
] as const

const NOTES_HELP = {
  global: 'Background every agent reads, such as the bank’s products or house style. It guides wording and focus only: it never changes a number, a severity or the evidence.',
  stage: 'Background this stage’s agent reads. It guides wording and focus only: it never changes a number, a severity or the evidence.',
}

function Stages({ form, files }: { form: SettingsForm; files: ContextFile[] }) {
  const { options } = form
  const [base, setBase] = useState({ settings: form.settings, notes: Object.fromEntries(files.map((f) => [f.path, f.text])) })
  const [draft, setDraft] = useState(base)
  const [sel, setSel] = useState('context/global.md')
  const [msg, setMsg] = useState<Msg>(null)
  const s = draft.settings
  const settingsDirty = JSON.stringify(s) !== JSON.stringify(base.settings)
  const dirty = settingsDirty || JSON.stringify(draft.notes) !== JSON.stringify(base.notes)

  const setS = (patch: Partial<RepoSettings>) => (setMsg(null), setDraft({ ...draft, settings: { ...s, ...patch } }))
  const setNote = (text: string) => (setMsg(null), setDraft({ ...draft, notes: { ...draft.notes, [sel]: text } }))

  async function save() {
    try {
      let settings = base.settings
      if (settingsDirty) {
        const { llm, thresholds, rules } = s
        settings = (await api.saveSettingsPart({ llm, thresholds, rules })).settings
      }
      for (const [path, text] of Object.entries(draft.notes)) if (text !== base.notes[path]) await api.saveContext(path, text)
      const next = { settings, notes: draft.notes }
      setBase(next)
      setDraft(next)
      setMsg({ ok: true, text: settingsDirty ? SAVED_SETTINGS : 'Saved' })
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message })
    }
  }

  const stage = STAGES.find((x) => `context/${x.key}.md` === sel)
  const custom = (path: string) => {
    const st = STAGES.find((x) => `context/${x.key}.md` === path)
    return (
      !!draft.notes[path]?.trim() ||
      (!!st && !!s.llm[st.role]) ||
      (st?.key === 'document' && Object.keys(s.rules.drift_severity).length > 0) ||
      (st?.key === 'validate' && s.thresholds.length > 0)
    )
  }
  const navItem = (path: string, label: React.ReactNode) => (
    <button key={path} className={sel === path ? 'on' : ''} onClick={() => setSel(path)}>
      <span>{label}</span>
      {custom(path) && <span className="set-dot" aria-label="Has custom settings" />}
    </button>
  )
  const floors = Object.entries(s.rules.drift_severity)
  const setFloors = (rows: [string, string][]) => setS({ rules: { ...s.rules, drift_severity: Object.fromEntries(rows) } })

  return (
    <section className="grid-2" style={{ gridTemplateColumns: '220px 1fr', alignItems: 'start' }}>
      <nav className="stage-nav" aria-label="Stages">
        {navItem('context/global.md', 'All stages')}
        <span className="sep" />
        {STAGES.map((x) => navItem(`context/${x.key}.md`, `${x.gate} ${x.label}`))}
      </nav>

      <div className="stack" style={{ gap: 20 }}>
        <h2>{stage ? `${stage.gate} ${stage.label}` : 'All stages'}</h2>

        {stage && (
          <label className="field">
            <span>
              AI model
              <Help>
                The model this stage’s agent uses. Default: {options.llm[stage.role]}.
                {stage.role === 'strong' && ' Documentation and Report share this setting.'}
              </Help>
            </span>
            <select
              value={s.llm[stage.role] ?? ''}
              onChange={(e) => {
                const { [stage.role]: _, ...rest } = s.llm
                setS({ llm: e.target.value ? { ...rest, [stage.role]: e.target.value } : rest })
              }}
            >
              <option value="">Default · {options.llm[stage.role]}</option>
              {options.models.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
        )}

        <label className="field">
          <span>
            Notes for the agent
            <Help>
              {stage ? NOTES_HELP.stage : NOTES_HELP.global} Notes for one model are on its Model page. New notes change the prompts, so
              recorded replays no longer match: run the next review with a Gemini key.
            </Help>
          </span>
          <textarea value={draft.notes[sel] ?? ''} onChange={(e) => setNote(e.target.value)} placeholder="None" />
        </label>

        {stage?.key === 'document' && (
          <div className="field">
            <span>
              Minimum severity by drift type
              <Help>Drift is where the documentation and the code disagree. A floor raises the severity of that type of drift; it can never lower it.</Help>
            </span>
            {floors.length > 0 && (
              <table className="mini">
                <tbody>
                  {floors.map(([cat, sev], i) => (
                    <tr key={i}>
                      <td>
                        <select value={cat} onChange={(e) => setFloors(floors.map((f, j) => (j === i ? [e.target.value, sev] : f)))} aria-label="Drift type">
                          {options.drift_categories.filter((c) => c === cat || !s.rules.drift_severity[c]).map((c) => (
                            <option key={c}>{c}</option>
                          ))}
                        </select>
                      </td>
                      <td>
                        <select value={sev} onChange={(e) => setFloors(floors.map((f, j) => (j === i ? [cat, e.target.value] : f)))} aria-label="Minimum severity">
                          {options.severities.map((x) => (
                            <option key={x}>{x}</option>
                          ))}
                        </select>
                      </td>
                      <td style={{ width: 40 }}>
                        <button className="icon danger" onClick={() => setFloors(floors.filter((_, j) => j !== i))} aria-label="Remove" title="Remove">
                          <Trash />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {floors.length < options.drift_categories.length && (
              <div>
                <button
                  className="link"
                  onClick={() => setFloors([...floors, [options.drift_categories.find((c) => !s.rules.drift_severity[c])!, 'High']])}
                >
                  + Add floor
                </button>
              </div>
            )}
          </div>
        )}

        {stage?.key === 'validate' && (
          <div className="field">
            <span>
              Threshold overrides
              <Help>
                Replace a metric’s Green and Amber bands, for example “&gt;= 0.45”. Outside Amber is Red. Each change names the decision that
                approved it, such as D-101.
              </Help>
            </span>
            {s.thresholds.length > 0 && (
              <table className="mini">
                <thead>
                  <tr className="muted small">
                    <td>Metric</td>
                    <td>Green</td>
                    <td>Amber</td>
                    <td>Decision</td>
                    <td>Reason</td>
                    <td />
                  </tr>
                </thead>
                <tbody>
                  {s.thresholds.map((t, i) => {
                    const def = options.metrics.find((m) => m.key === t.metric)
                    const set = (patch: Partial<typeof t>) => setS({ thresholds: s.thresholds.map((x, j) => (j === i ? { ...x, ...patch } : x)) })
                    return (
                      <tr key={i}>
                        <td>
                          <select value={t.metric} onChange={(e) => set({ metric: e.target.value })} aria-label="Metric">
                            {options.metrics.map((m) => (
                              <option key={m.key}>{m.key}</option>
                            ))}
                          </select>
                        </td>
                        <td>
                          <input type="text" value={t.green} placeholder={def?.green} onChange={(e) => set({ green: e.target.value })} aria-label="Green" />
                        </td>
                        <td>
                          <input type="text" value={t.amber} placeholder={def?.amber} onChange={(e) => set({ amber: e.target.value })} aria-label="Amber" />
                        </td>
                        <td style={{ width: 100 }}>
                          <input type="text" value={t.decision} placeholder="D-101" onChange={(e) => set({ decision: e.target.value })} aria-label="Decision" />
                        </td>
                        <td>
                          <input type="text" value={t.reason} onChange={(e) => set({ reason: e.target.value })} aria-label="Reason" />
                        </td>
                        <td style={{ width: 40 }}>
                          <button className="icon danger" onClick={() => setS({ thresholds: s.thresholds.filter((_, j) => j !== i) })} aria-label="Remove" title="Remove">
                            <Trash />
                          </button>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            )}
            <div>
              <button
                className="link"
                onClick={() => {
                  const m = options.metrics[0]
                  setS({ thresholds: [...s.thresholds, { metric: m.key, green: m.green, amber: m.amber, decision: '', reason: '' }] })
                }}
              >
                + Add override
              </button>
            </div>
          </div>
        )}
      </div>
      <SaveBar dirty={dirty} msg={msg} onSave={save} onDiscard={() => (setMsg(null), setDraft(base))} />
    </section>
  )
}

/* ------------------------------------------------------------------ schedule */
function Schedule({ form }: { form: SettingsForm }) {
  const pick = (x: RepoSettings) => ({ revalidation_months: x.revalidation_months, due_soon_days: x.due_soon_days, review_target_days: x.review_target_days })
  const [base, setBase] = useState(pick(form.settings))
  const [s, setDraft] = useState(base)
  const [msg, setMsg] = useState<Msg>(null)
  const set = (patch: Partial<typeof s>) => (setMsg(null), setDraft({ ...s, ...patch }))
  const num = (v: string) => (v === '' ? null : Number(v))

  async function save() {
    try {
      const next = pick((await api.saveSettingsPart(s)).settings)
      setBase(next)
      setDraft(next)
      setMsg({ ok: true, text: SAVED_SETTINGS })
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message })
    }
  }

  return (
    <section className="stack" style={{ gap: 20, maxWidth: 560 }}>
      <div className="field">
        <span>
          Revalidate every
          <Help>Months between validations for each risk tier. Empty: the tier has no schedule.</Help>
        </span>
        <div className="row" style={{ gap: 16 }}>
          {['1', '2', '3'].map((t) => (
            <label key={t} style={{ width: 120 }}>
              Tier {t}
              <input
                type="number"
                min={1}
                value={s.revalidation_months[t] ?? ''}
                placeholder="—"
                onChange={(e) => {
                  const { [t]: _, ...rest } = s.revalidation_months
                  const v = num(e.target.value)
                  set({ revalidation_months: v ? { ...rest, [t]: v } : rest })
                }}
              />
            </label>
          ))}
          <span className="muted small" style={{ alignSelf: 'end', paddingBottom: 10 }}>
            months
          </span>
        </div>
      </div>
      <label className="field">
        <span>
          Due soon
          <Help>A model shows as due soon this many days before its revalidation date.</Help>
        </span>
        <input type="number" min={0} value={s.due_soon_days} onChange={(e) => set({ due_soon_days: Number(e.target.value) })} style={{ width: 120 }} />
      </label>
      <label className="field">
        <span>
          Target review length
          <Help>Days one review should take. A review is late to start once its due date is closer than this. Empty: the median of past reviews.</Help>
        </span>
        <input type="number" min={1} value={s.review_target_days ?? ''} placeholder="Median" onChange={(e) => set({ review_target_days: num(e.target.value) })} style={{ width: 120 }} />
      </label>
      <SaveBar dirty={JSON.stringify(s) !== JSON.stringify(base)} msg={msg} onSave={save} onDiscard={() => (setMsg(null), setDraft(base))} />
    </section>
  )
}

/* ------------------------------------------------------------------ proofline.yaml */
function SettingsFile() {
  const { data, error, setData } = useLoad(api.settings)
  const [text, setText] = useState('')
  const [msg, setMsg] = useState<Msg>(null)
  useEffect(() => {
    if (data) setText(data.text)
  }, [data])
  if (!data) return <Loading error={error} />

  async function save() {
    try {
      setData(await api.saveSettings(text))
      setMsg({ ok: true, text: SAVED_SETTINGS })
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message })
    }
  }

  return (
    <section className="stack" style={{ gap: 12 }}>
      <textarea className="code" value={text} onChange={(e) => (setMsg(null), setText(e.target.value))} spellCheck={false} aria-label="proofline.yaml" />
      <SaveBar dirty={text !== data.text} msg={msg} onSave={save} onDiscard={() => setText(data.text)} />
    </section>
  )
}

/** Stages and Schedule edit proofline.yaml as fields; an invalid file opens as text. */
function SettingsTab({ tab }: { tab: 'stages' | 'schedule' }) {
  const form = useLoad(api.settingsForm)
  const files = useLoad(api.context)
  if (form.error) return <div className="stack" style={{ gap: 12 }}><div className="notice error">{form.error}</div><SettingsFile /></div>
  if (!form.data || !files.data) return <Loading error={files.error} />
  return tab === 'stages' ? <Stages form={form.data} files={files.data.filter((f) => f.path.startsWith('context/'))} /> : <Schedule form={form.data} />
}

const TABS = [
  { key: 'sources', label: 'Integrations' },
  { key: 'assignment', label: 'Assignment' },
  { key: 'stages', label: 'Stages' },
  { key: 'schedule', label: 'Schedule' },
  { key: 'yaml', label: 'proofline.yaml' },
] as const

/** Demo only: put this visitor's workspace back to the seeded start. Their live-review count is kept. */
function StartOver() {
  const [asking, setAsking] = useState(false)
  const [busy, setBusy] = useState(false)
  async function reset() {
    setBusy(true)
    await api.resetWorkspace()
    window.location.assign('/')
  }
  return (
    <div className="row start-over">
      {asking ? (
        <>
          <span>Delete your reviews, sign-offs and team changes?</span>
          <button className="danger" onClick={reset} disabled={busy}>
            {busy ? 'Starting over…' : 'Start over'}
          </button>
          <button onClick={() => setAsking(false)} disabled={busy}>
            Cancel
          </button>
        </>
      ) : (
        <button onClick={() => setAsking(true)}>Start over</button>
      )}
    </div>
  )
}

export default function Settings() {
  const { data: repo, reload } = useLoad(api.repo)
  const { data: ws } = useLoad(api.workspace)
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((t) => t.key === params.get('tab'))?.key ?? 'assignment'
  const needsRepo = tab === 'stages' || tab === 'schedule' || tab === 'yaml'
  return (
    <div className="stack" style={{ gap: 20 }}>
      <div className="row" style={{ justifyContent: 'space-between' }}>
        <h1>Settings</h1>
        {ws?.demo && <StartOver />}
      </div>
      <div className="tabs" role="tablist" style={{ marginBottom: 0 }}>
        {TABS.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            className={`${tab === t.key ? 'on' : ''}${t.key === 'yaml' ? ' muted' : ''}`}
            style={t.key === 'yaml' ? { marginLeft: 'auto', fontFamily: 'var(--mono)', fontSize: 13 } : undefined}
            onClick={() => setParams({ tab: t.key })}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === 'sources' ? (
        <SourceList onChange={reload} />
      ) : tab === 'assignment' ? (
        <Assignment />
      ) : needsRepo && repo && !repo.connected ? (
        <div className="empty">
          Connect a Git model repo first, on <button className="link" onClick={() => setParams({ tab: 'sources' })}>Integrations</button>.
        </div>
      ) : tab === 'yaml' ? (
        <SettingsFile />
      ) : (
        <SettingsTab key={tab} tab={tab} />
      )}
    </div>
  )
}
