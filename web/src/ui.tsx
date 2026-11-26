import { useCallback, useEffect, useState, useSyncExternalStore } from 'react'
import type { GateId, Health, Rag, Source } from './api'

export const GATES: { id: GateId; label: string; who: string }[] = [
  { id: 'G1', label: 'Inventory', who: 'Model developer and independent validator' },
  { id: 'G2', label: 'Documentation', who: 'Model developer' },
  { id: 'G3', label: 'Rebuild', who: 'Model developer' },
  { id: 'G4', label: 'Validation', who: 'Independent validator' },
  { id: 'G5', label: 'Report', who: 'Approver' },
]

export const ROLE: Record<string, string> = {
  model_developer: 'Model developer',
  independent_validator: 'Independent validator',
  approver: 'Approver',
}

export const SHORT_ROLE: Record<string, string> = {
  model_developer: 'Developer',
  independent_validator: 'Validator',
  approver: 'Approver',
}

export const OPINION: Record<string, string> = {
  fit_for_use: 'Fit for use',
  fit_with_conditions: 'Fit with conditions',
  fit_for_restricted_use: 'Fit for restricted use',
  not_fit: 'Not fit',
}

export type NodeState = 'signed' | 'waiting' | 'stopped' | 'next'

/** Where each gate stands, from the gate a run waits at (null when done or not started). */
export function gateStates(opts: { done: boolean; started: boolean; at: GateId | null; stopped?: boolean }): NodeState[] {
  if (opts.done) return GATES.map(() => 'signed')
  if (!opts.started || !opts.at) return GATES.map(() => 'next')
  const i = GATES.findIndex((g) => g.id === opts.at)
  return GATES.map((_, j) => (j < i ? 'signed' : j === i ? (opts.stopped ? 'stopped' : 'waiting') : 'next'))
}

export function ProofLine({ states, large, labels }: { states: NodeState[]; large?: boolean; labels?: boolean }) {
  const title = GATES.map((g, i) => `${g.id} ${g.label}: ${states[i]}`).join(', ')
  return (
    <div>
      <div className={`proofline${large ? ' large' : ''}`} role="img" aria-label={title} title={title}>
        {GATES.map((g, i) => (
          <span key={g.id} style={{ display: 'contents' }}>
            {i > 0 && <span className={`seg ${states[i] === 'signed' ? 'signed' : ''}`} />}
            <span className={`node ${states[i]}`} />
          </span>
        ))}
      </div>
      {labels && (
        <div className="proofline-labels">
          {GATES.map((g, i) => (
            <span key={g.id} className={states[i] === 'waiting' || states[i] === 'stopped' ? 'here' : ''}>
              {g.id} {g.label}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export function RagLabel({ rag, children }: { rag: Rag; children?: React.ReactNode }) {
  return <span className={`rag ${rag === 'N/A' ? 'NA' : rag}`}>{children ?? (rag === 'N/A' ? 'Not rated' : rag)}</span>
}

export function Sev({ s }: { s: string }) {
  return <span className={`sev ${s}`}>{s}</span>
}

/** The person using this browser. There is no login: the name is kept locally and recorded at each sign-off. */
const ME_KEY = 'proofline.me'
const meListeners = new Set<() => void>()
export function setMe(name: string) {
  localStorage.setItem(ME_KEY, name.trim())
  meListeners.forEach((l) => l())
}
export function useMe(): string {
  return useSyncExternalStore(
    (cb) => {
      meListeners.add(cb)
      return () => meListeners.delete(cb)
    },
    () => localStorage.getItem(ME_KEY) ?? '',
  )
}
export const initials = (name: string) =>
  name
    .split(/\s+/)
    .map((w) => w[0])
    .join('')
    .slice(0, 2)
    .toUpperCase()

/** Load data, with a reload function. With a `key`, the last answer is shown at once while the fresh one loads. */
const loaded = new Map<string, unknown>()
export function useLoad<T>(load: () => Promise<T>, deps: unknown[] = [], key?: string) {
  const [data, setData] = useState<T | null>(() => (key ? ((loaded.get(key) as T | undefined) ?? null) : null))
  const [error, setError] = useState<string | null>(null)
  const reload = useCallback(() => {
    setError(null)
    load()
      .then((d) => {
        if (key) loaded.set(key, d)
        setData(d)
      })
      .catch((e: Error) => setError(e.message))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps)
  useEffect(reload, [reload])
  return { data, error, reload, setData }
}

export function Loading({ error }: { error: string | null }) {
  return error ? <div className="notice error">{error}</div> : <p className="spinner">Loading…</p>
}

export function when(iso: string | null | undefined): string {
  if (!iso) return '—'
  const d = new Date(iso)
  return d.toLocaleString('en-IE', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
}

export const OPINION_TONE: Record<string, string> = {
  'Fit for use': 'teal',
  'Fit with conditions': 'amber',
  'Fit for restricted use': 'orange',
  'Not fit': 'red',
}

const LANG: Record<string, string> = { sas: 'SAS', r: 'R', python: 'Python' }
export const lang = (l: string) => LANG[l.toLowerCase()] ?? l
export const riskTier = (t: number | null) => (t ? `Risk tier ${t}` : 'No risk tier')

export function SaveBar({ dirty, msg, onSave, onDiscard }: {
  dirty: boolean
  msg: { ok: boolean; text: string } | null
  onSave: () => void
  onDiscard: () => void
}) {
  if (!dirty && !msg) return null
  return (
    <div className="savebar">
      {msg && <span className={msg.ok ? 'ok' : 'err'}>{msg.text}</span>}
      {dirty && (
        <>
          <button onClick={onDiscard}>Discard</button>
          <button className="primary" onClick={onSave}>
            Save
          </button>
        </>
      )}
    </div>
  )
}

export const COMPONENTS: [string, string][] = [
  ['Review current', 'Review'],
  ['Documentation', 'Docs'],
  ['Findings', 'Findings'],
  ['Opinion', 'Opinion'],
  ['Parity', 'Parity'],
  ['Governance', 'Gates'],
]

/** A model's overall health; its components on hover. */
export function Dot({ h }: { h: Health }) {
  return (
    <span className="hdot-wrap" tabIndex={0}>
      <span className={`hdot ${h.overall === 'N/A' ? 'NA' : h.overall}`} aria-label={`Health ${h.overall}`} />
      <span className="pop" role="tooltip">
        {h.components.map((c) => (
          <span key={c.name} className="pop-row">
            <span className={`hdot sm ${c.rag === 'N/A' ? 'NA' : c.rag}`} />
            <span>{c.name}</span>
            <span className="muted">{c.detail}</span>
          </span>
        ))}
      </span>
    </span>
  )
}


/* ------------------------------------------------------------------ sources */
const SOURCE_ICON: Record<Source, { title: string; path: string }> = {
  git: { title: 'Git', path: 'M5 3v10M5 13a1.6 1.6 0 1 0 0 .01M11 3a1.6 1.6 0 1 0 0 .01M11 4.6c0 3-6 2.4-6 5.4' },
  mlflow: { title: 'MLflow', path: 'M8 2l5.5 3v6L8 14l-5.5-3V5L8 2zM2.5 5L8 8l5.5-3M8 8v6' },
}

export function SourceIcon({ s, off }: { s: Source; off?: boolean }) {
  const i = SOURCE_ICON[s]
  return (
    <svg className={`src-icon${off ? ' off' : ''}`} width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" aria-label={i.title}>
      <title>{off ? `Not in ${i.title}` : i.title}</title>
      <path d={i.path} />
    </svg>
  )
}

export function Sources({ has }: { has: Source[] }) {
  return (
    <span className="srcs">
      {(['git', 'mlflow'] as Source[]).map((s) => (
        <SourceIcon key={s} s={s} off={!has.includes(s)} />
      ))}
    </span>
  )
}

export function Commit({ sha, warn }: { sha: string | null; warn?: boolean }) {
  if (!sha) return null
  return (
    <span className={`commit${warn ? ' warn' : ''}`} title={sha}>
      <SourceIcon s="git" />
      {sha.slice(0, 7)}
    </span>
  )
}


/* ------------------------------------------------------------------ icons */
const Icon = ({ d }: { d: string }) => (
  <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d={d} />
  </svg>
)
export const Pencil = () => <Icon d="M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4" />
export const Check = () => <Icon d="M5 12.5l4.5 4.5L19 7.5" />
export const Trash = () => <Icon d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" />

/** Shows `tip` on hover or focus, fixed to the window so a card's overflow never clips it. */
export function Tip({ tip, as: Tag = 'span', className, children }: { tip: React.ReactNode; as?: 'span' | 'li'; className?: string; children: React.ReactNode }) {
  const [at, setAt] = useState<{ top: number; left: number } | null>(null)
  const show = (e: React.SyntheticEvent<HTMLElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    setAt({ top: r.bottom + 6, left: Math.min(Math.max(r.left + r.width / 2 - 140, 8), window.innerWidth - 288) })
  }
  const hide = () => setAt(null)
  return (
    <Tag className={className} tabIndex={0} onMouseEnter={show} onFocus={show} onMouseLeave={hide} onBlur={hide}>
      {children}
      {at && tip && (
        <span className="tip" role="tooltip" style={at}>
          {tip}
        </span>
      )}
    </Tag>
  )
}

/** An ⓘ that explains the field next to it. */
export function Help({ children }: { children: React.ReactNode }) {
  return (
    <Tip tip={children} className="help">
      i
    </Tip>
  )
}

/** A unified diff, added and removed lines tinted. */
export function Diff({ text }: { text: string }) {
  return (
    <pre className="diff">
      {text.split('\n').map((l, i) => (
        <span key={i} className={/^(\+\+\+|---)/.test(l) ? 'hunk' : l[0] === '+' ? 'add' : l[0] === '-' ? 'del' : l.startsWith('@@') ? 'hunk' : ''}>
          {l || ' '}
        </span>
      ))}
    </pre>
  )
}

/** One headline number: its label, the value, and the explanation behind an ⓘ. */
export function Stat({ label, value, help, sub }: { label: string; value: React.ReactNode; help?: React.ReactNode; sub?: React.ReactNode }) {
  return (
    <div className="stat">
      <span className="stat-label">
        {label}
        {help && <Help>{help}</Help>}
      </span>
      <strong>{value}</strong>
      {sub && <span className="muted small">{sub}</span>}
    </div>
  )
}

export const pct = (x: number | null | undefined) => (x == null ? '—' : `${Math.round(x * 100)}%`)
export const days = (x: number | null | undefined) => (x == null ? '—' : `${x < 10 ? x.toFixed(1) : Math.round(x)}d`)
