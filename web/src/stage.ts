import type { Health, Rag } from './api'
import { GATES, gateStates } from './ui'

export type Stage = 'due' | 'review' | 'remediation' | 'validated'
export type Action = { label: string; kind: 'sign' | 'start' | 'issues'; run?: string }

export const comp = (h: Health, name: string) => h.components.find((c) => c.name === name)
export const done = (h: Health) => comp(h, 'Governance')?.detail === 'Every gate signed'
export const line = (h: Health) =>
  gateStates({ done: done(h), started: !!h.latest_run, at: h.pending_gate, stopped: h.escalated })
export const gateAt = (h: Health) => GATES.findIndex((g) => g.id === h.pending_gate)
export const rank: Record<Rag, number> = { Red: 0, Amber: 1, Green: 2, 'N/A': 3 }

/** In review, overdue, fixing what the last validation found, due soon, or validated. */
export function stageOf(h: Health): Stage {
  if (h.latest_run && !done(h)) return 'review'
  const r = comp(h, 'Review current')?.rag
  if (r === 'Red') return 'due'
  if (h.remediation?.total) return 'remediation'
  return r === 'Amber' ? 'due' : 'validated'
}

/** The one thing to do next for a model, if any. */
export function actionFor(h: Health): Action | null {
  if (h.pending_gate && h.latest_run)
    return { label: h.escalated ? 'Open' : `Sign ${h.pending_gate}`, kind: 'sign', run: h.latest_run }
  const s = stageOf(h)
  if (s === 'remediation' && !h.remediation!.issue_url) return { label: 'Open issue', kind: 'issues' }
  if ((s === 'due' || (s === 'remediation' && h.remediation!.ready)) && !h.demo) return { label: 'Start review', kind: 'start' }
  return null
}

/** Who acts on the current step: the gate's assignees while in review, otherwise the model owner. */
export const stepPeople = (h: Health) => (stageOf(h) === 'review' ? Object.values(h.assigned) : h.owner ? [h.owner] : [])

export function due(h: Health) {
  if (!h.next_due) return h.validated_run ? '—' : 'Never reviewed'
  return new Date(h.next_due).toLocaleDateString('en-IE', { month: 'short', year: 'numeric' })
}

/** What waits on me: gates assigned to me, and the models I own that need a review or a fix. */
export const tasksFor = (data: Health[], me: string) =>
  data.filter((h) => {
    const s = stageOf(h)
    if (s === 'review') return Object.values(h.assigned).includes(me)
    return h.owner === me && (s === 'due' || s === 'remediation')
  })

/** The portfolio status shown on Overview and Models. Due-soon models count as validated until their review date passes. */
export type Status = 'validated' | 'review' | 'fixing' | 'overdue'
export function statusOf(h: Health): Status {
  const s = stageOf(h)
  if (s === 'review') return 'review'
  if (s === 'remediation') return 'fixing'
  if (s === 'due' && comp(h, 'Review current')?.rag === 'Red') return 'overdue'
  return 'validated'
}
