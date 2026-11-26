import { useEffect, useRef, useState } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { api } from './api'
import type { RunState } from './api'
import { GATES, initials, setMe, useLoad, useMe } from './ui'

const KEY = 'proofline.tour'
const JOSE = 'Jose Anaya'
const OMER = 'Omer Ersin'
const GANAVI = 'Ganavi Karthikeyan'
const ROLE: Record<string, string> = { [JOSE]: 'Model developer', [OMER]: 'Independent validator', [GANAVI]: 'Approver' }

/** What each signer would write at a gate. The tour fills the form with it; the visitor can change it and still signs. */
const SAYS: Record<string, Record<string, { comment: string; opinion?: string; rationale?: string }>> = {
  G1: {
    model_developer: { comment: 'Code facts match the source; inventory record confirmed.' },
    independent_validator: { comment: 'Tier 1 confirmed: the claimed Tier 3 is understated. Thresholds approved as listed.' },
  },
  G2: { model_developer: { comment: 'Regenerated document accepted; the drift items go to validation as findings.' } },
  G3: { model_developer: { comment: 'Detector diagnosis agreed. Approve the corrected event ordering.' } },
  G4: {
    independent_validator: {
      comment: 'Findings reviewed; opinion recorded with conditions.',
      opinion: 'fit_with_conditions',
      rationale:
        'High findings (the undocumented adjustment and drift between the document and the code) must be remediated before the next annual review; fairness monitoring by age band continues.',
    },
  },
  G5: { approver: { comment: 'Report released for the model risk committee pack.' } },
}

/** The tour's draft for a gate and role, while the tour is running. */
export function tourSays(gate: string, role: string | undefined) {
  return localStorage.getItem(KEY) != null && role ? (SAYS[gate]?.[role] ?? null) : null
}

type Step = {
  title: string
  body: string
  /** the page the step happens on */
  to: string
  /** what to point at: the first selector found */
  target?: string[]
  /** who the viewer acts as; the tour switches to them */
  as?: string
  /** the step is over once this holds for the review; without it, the viewer presses Next or clicks the target */
  done?: (passed: number, run: RunState | null) => boolean
  click?: boolean
}

const APPROVE = ['[data-tour="approve"]']

/** The guided tour: M1's re-validation from the breach to the remediation issue, one step at a time. It points at
 * the control to use, switches the viewer to the person who signs, and moves on when the review does. */
function steps(review: string): Step[] {
  return [
    {
      title: 'A breach opens a review',
      body: 'Proofline watches every model in use. When one drifts past its limit, it opens a re-validation by itself.',
      to: '/monitoring',
      target: ['[data-tour="breach-m1"]', '[data-tour="breach-tile"]'],
    },
    {
      title: 'G1 Inventory',
      body: 'An agent reads the legacy code and drafts the model’s purpose; code extracts the facts and computes the risk tier. You are the model developer: approve.',
      to: review,
      target: APPROVE,
      as: JOSE,
      done: (passed, run) => passed > 0 || !!run?.pending?.some((p) => p.gate === 'G1' && p.role === 'model_developer'),
    },
    {
      title: 'A second signature',
      body: 'Nothing runs until named people approve. This gate needs two: you are now the independent validator. Approve.',
      to: review,
      target: APPROVE,
      as: OMER,
      done: (passed) => passed > 0,
    },
    {
      title: 'G2 Documentation',
      body: 'An agent rewrites the model document from the code. Every claim cites evidence, and where the old document disagrees with the code, both are shown. Approve.',
      to: review,
      target: APPROVE,
      as: JOSE,
      done: (passed) => passed > 1,
    },
    {
      title: 'G3 Rebuild',
      body: 'An agent translates the model to Python, and code proves it is the same model, down to every decision. A detector named why the first try failed. Approve the fix.',
      to: review,
      target: APPROVE,
      as: JOSE,
      done: (passed) => passed > 2,
    },
    {
      title: 'G4 Validation',
      body: 'Code runs the performance, stability and fairness tests. Whoever signed the rebuild cannot validate it, so you are the validator again. Open a finding’s proof.',
      to: review,
      target: ['[data-tour="proof"]'],
      as: OMER,
      click: true,
      done: (passed) => passed > 3,
    },
    {
      title: 'The opinion',
      body: 'Agents never write the opinion: the validator chooses it, and code keeps it at or above the floor the findings set. Approve.',
      to: review,
      target: APPROVE,
      as: OMER,
      done: (passed) => passed > 3,
    },
    {
      title: 'G5 Report',
      body: 'Only the approver releases the report, and every sign-off goes into a tamper-evident audit log. Approve.',
      to: review,
      target: APPROVE,
      as: GANAVI,
      done: (passed) => passed > 4,
    },
    {
      title: 'The report',
      body: 'Released. Open the report.',
      to: review,
      target: ['[data-tour="report"]'],
      as: GANAVI,
      click: true,
    },
    {
      title: 'Evidence behind every number',
      body: 'Every number links to the result it came from, so a reviewer checks claims instead of redoing the work.',
      to: `${review}/report`,
    },
    {
      title: 'From findings to fixes',
      body: 'The conditions become one issue for the model owner, a task per finding.',
      to: '/models/m1',
      target: ['[data-tour="issue"]'],
    },
    {
      title: 'How the tests work',
      body: 'Every test has a threshold fixed in advance, and code computes the result: same data, same numbers. Open a test to see what it checks and why.',
      to: '/models/m1',
    },
    {
      title: 'Why the agents can be trusted',
      body: 'Five AI agents read the code, write the documents, translate the model and draft the findings. Code computes every number and a named person signs each gate.',
      to: '/models/m1',
    },
    {
      title: 'Proven on planted defects',
      body: 'On practice models with planted defects, the rebuild matched real SAS output and all 20 planted wrong numbers were blocked, with no false alarms.',
      to: '/models/m1',
    },
    {
      title: 'Version history',
      body: 'Each registry version shows the Git commit it was built from and the review that covered it.',
      to: '/models/m1',
      target: ['[data-tour="versions"]'],
    },
    {
      title: 'Value',
      body: 'Review time by stage, cost per review and time saved. The history shown here is seeded for the demo.',
      to: '/value',
    },
    {
      title: 'Who signs what',
      body: 'Rules assign each gate by model and role. Whoever signed the rebuild never gets its validation.',
      to: '/settings?tab=assignment',
    },
    {
      title: 'Context for the agents',
      body: 'The bank writes notes for each stage and model, and picks the AI model per stage. Changes are approved at the next review’s first gate.',
      to: '/settings?tab=stages',
    },
    {
      title: 'Integrations',
      body: 'Proofline reads models from the bank’s Git repository and MLflow registry, and records each review on the exact version it checked.',
      to: '/settings?tab=sources',
    },
  ]
}

export function Tour({ demo }: { demo: boolean }) {
  const [at, setAt] = useState<number | null>(() => {
    const saved = localStorage.getItem(KEY)
    return saved == null ? null : Number(saved)
  })
  const [tick, setTick] = useState(0)
  const [found, setFound] = useState(false)
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const me = useMe()
  const active = at != null

  const go = (i: number | null) => {
    if (i == null) localStorage.removeItem(KEY)
    else localStorage.setItem(KEY, String(i))
    setAt(i)
  }

  useEffect(() => {
    if (!active) return
    const t = setInterval(() => setTick((x) => x + 1), 1500) // the review moves on, and targets appear, without a page change
    return () => clearInterval(t)
  }, [active])

  const { data: mon } = useLoad(() => (active ? api.monitoring('m1') : Promise.resolve(null)), [active])
  const rid = mon?.models[0]?.revalidation ?? null
  const { data: run } = useLoad(() => (active && rid ? api.run(rid) : Promise.resolve(null)), [active, rid, pathname, tick])
  const list = steps(rid ? `/reviews/${rid}` : '/reviews')
  const step = active ? list[Math.min(at, list.length - 1)] : null
  // gates the review has passed: 0 at G1, 5 when released
  const passed = !run ? 0 : run.status === 'completed' ? 5 : Math.max(GATES.findIndex((g) => g.id === run.gate?.gate), 0)

  // move on when the review has: also skips what an earlier visit already signed
  useEffect(() => {
    if (step?.done && run && step.done(passed, run)) go(at! + 1)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [at, passed, run])

  // each step opens its page and switches to its person
  useEffect(() => {
    if (!step || (step.to.startsWith('/reviews') && !rid)) return
    if (step.as) setMe(step.as)
    navigate(step.to)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [at, rid])

  // when the current step began, in ticks
  const began = useRef({ at, tick })
  if (began.current.at !== at) began.current = { at, tick }
  useEffect(() => {
    document.querySelectorAll('[data-tour-on]').forEach((el) => el.removeAttribute('data-tour-on'))
  }, [at])
  // point at the step's control
  useEffect(() => {
    const el = step?.target?.map((s) => document.querySelector<HTMLElement>(s)).find(Boolean) ?? null
    setFound(!!el)
    if (!el) return
    const fresh = !el.hasAttribute('data-tour-on')
    el.setAttribute('data-tour-on', '')
    if (fresh) el.scrollIntoView({ block: 'center', behavior: 'smooth' })
    const next = () => go(at! + 1)
    if (step!.click) el.addEventListener('click', next)
    return () => {
      el.removeEventListener('click', next)
      if (!document.contains(el) || !step) el.removeAttribute('data-tour-on')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [at, tick, pathname])

  if (!step)
    return (
      <button className="tour-btn" onClick={() => go(0)}>
        Take the tour
      </button>
    )

  const last = at === list.length - 1
  // the viewer acts on the page; Next appears only if the control has not shown up after a few seconds
  const waits = !!step.done || !!step.click
  const away = pathname !== step.to.split('?')[0]
  return (
    <aside className="tour" aria-label="Tour" aria-live="polite">
      <div className="tour-top">
        <span>
          Step {at! + 1} of {list.length}
        </span>
        <button className="plain" onClick={() => go(null)} aria-label="End tour" title="End tour">
          ✕
        </button>
      </div>
      <div className="tour-bar" aria-hidden>
        <i style={{ width: `${((at! + 1) / list.length) * 100}%` }} />
      </div>
      <strong>{step.title}</strong>
      {step.as && me === step.as && (
        <div className="tour-as" key={step.as}>
          <span className="avatar">{initials(step.as)}</span>
          <span>
            {step.as}
            <small>{ROLE[step.as]}</small>
          </span>
        </div>
      )}
      <p>{step.body}</p>
      <div className="tour-actions">
        {away ? (
          <button className="tour-next" onClick={() => navigate(step.to)}>
            Back to this step
          </button>
        ) : waits && (found || !run || tick - began.current.tick < 3) ? null : (
          <button className="tour-next" onClick={() => go(last ? null : at! + 1)}>
            {last ? 'Finish' : 'Next'}
          </button>
        )}
        {last && demo && (
          <button
            className="plain"
            onClick={async () => {
              await api.resetWorkspace()
              localStorage.setItem(KEY, '0')
              window.location.assign('/')
            }}
          >
            Start over
          </button>
        )}
      </div>
    </aside>
  )
}
