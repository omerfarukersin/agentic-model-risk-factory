import { useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api'
import type { GateId, Health, Person, Role, Rule, Team } from '../api'
import { GATES, Help, lang, Loading, ROLE, SaveBar, SHORT_ROLE, Trash, useLoad } from '../ui'

const SIGNS: Record<Role, GateId[]> = { model_developer: ['G1', 'G2', 'G3'], independent_validator: ['G1', 'G4'], approver: ['G5'] }

/** One sentence: "<person> signs <gates> for <conditions>". Null gates: every gate the person's role signs. */
interface Sentence {
  person: string
  gates: GateId[] | null
  model_key: string | null
  tier: number | null
  language: string | null
}
type Cond = 'model_key' | 'tier' | 'language'
const CONDS: { key: Cond; label: string }[] = [
  { key: 'model_key', label: 'Model' },
  { key: 'tier', label: 'Risk tier' },
  { key: 'language', label: 'Language' },
]

const roleOf = (people: Person[], name: string): Role | undefined => people.find((p) => p.name === name)?.roles[0]
const sameConds = (a: Sentence | Rule, b: Sentence | Rule) =>
  a.person === b.person && a.model_key === b.model_key && a.tier === b.tier && a.language === b.language

/** Rules → sentences: neighbouring rules for the same person and conditions become one sentence. */
function fromRules(rules: Rule[]): Sentence[] {
  const out: Sentence[] = []
  for (const r of rules) {
    const gates = r.gate ? [r.gate] : SIGNS[r.role]
    const last = out[out.length - 1]
    if (last && sameConds(last, r)) {
      last.gates = r.gate && last.gates ? [...new Set([...last.gates, ...gates])] : null
    } else {
      out.push({ person: r.person, gates: r.gate ? gates : null, model_key: r.model_key, tier: r.tier, language: r.language })
    }
  }
  return out
}

/** Sentences → rules, in order: one rule for every gate, or one per chosen gate. */
function toRules(sentences: Sentence[], people: Person[]): Rule[] {
  return sentences.flatMap((s): Rule[] => {
    const role = roleOf(people, s.person)!
    const conds = { person: s.person, model_key: s.model_key, tier: s.tier, language: s.language }
    const all = !s.gates || SIGNS[role].every((g) => s.gates!.includes(g))
    return all ? [{ role, gate: null, ...conds }] : s.gates!.map((gate) => ({ role, gate, ...conds }))
  })
}

/** Ordered sentences that assign each gate to a person; the top one that matches wins (D-062). */
export default function Assignment() {
  const { data, error } = useLoad(api.team)
  const { data: models } = useLoad(api.portfolio, [], 'portfolio')
  return data ? <Editor saved={data} models={models ?? []} /> : <Loading error={error} />
}

function Editor({ saved, models }: { saved: Team; models: Health[] }) {
  const signers = saved.people.filter((p) => p.roles.length)
  const [base, setBase] = useState(() => fromRules(saved.rules))
  const [rows, setRows] = useState(base)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const dirty = JSON.stringify(rows) !== JSON.stringify(base)
  const languages = [...new Set(models.map((m) => m.language.toLowerCase()))]
  const values: Record<Cond, { v: string | number; label: string }[]> = {
    model_key: models.map((m) => ({ v: m.model_key, label: m.model_key.toUpperCase() })),
    tier: [1, 2, 3].map((t) => ({ v: t, label: `Tier ${t}` })),
    language: languages.map((l) => ({ v: l, label: lang(l) })),
  }

  const change = (next: Sentence[]) => {
    setMsg(null)
    setRows(next)
  }
  const set = (i: number, patch: Partial<Sentence>) => change(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)))
  function move(i: number, by: number) {
    const next = [...rows]
    ;[next[i], next[i + by]] = [next[i + by], next[i]]
    change(next)
  }
  function toggleGate(i: number, g: GateId) {
    const all = SIGNS[roleOf(saved.people, rows[i].person)!]
    const on = rows[i].gates ?? all
    const next = on.includes(g) ? on.filter((x) => x !== g) : [...on, g]
    if (next.length) set(i, { gates: next.length === all.length ? null : all.filter((x) => next.includes(x)) })
  }
  async function save() {
    const missing = rows.findIndex((r) => !r.person)
    if (missing >= 0) return setMsg({ ok: false, text: `Choose a person for rule ${missing + 1}` })
    try {
      const next = await api.saveTeamPart({ rules: toRules(rows, saved.people) })
      const s = fromRules(next.rules)
      setBase(s)
      setRows(s)
      setMsg({ ok: true, text: 'Saved' })
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message })
    }
  }

  if (!signers.length)
    return (
      <div className="empty">
        Add people first, on <Link to="/people">People</Link>.
      </div>
    )

  return (
    <section className="stack" style={{ gap: 12 }}>
      <div className="sentences">
        {rows.map((r, i) => {
          const role = roleOf(saved.people, r.person)
          const unused = CONDS.filter((c) => r[c.key] === null && values[c.key].length)
          return (
            <div className="sentence" key={i}>
              <span className="n">{i + 1}</span>
              <select
                className="person"
                value={r.person}
                onChange={(e) => {
                  const same = roleOf(saved.people, e.target.value) === role
                  set(i, { person: e.target.value, gates: same ? r.gates : null })
                }}
                aria-label="Person"
              >
                <option value="">Choose a person</option>
                {signers.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name}
                  </option>
                ))}
              </select>
              {role && (
                <span className="tag amber" title={ROLE[role]}>
                  {SHORT_ROLE[role]}
                </span>
              )}
              <span className="word">signs</span>
              <span className="chips">
                {GATES.map(({ id: g, label, who }) => {
                  const can = !!role && SIGNS[role].includes(g)
                  const on = can && (!r.gates || r.gates.includes(g))
                  return (
                    <button
                      key={g}
                      type="button"
                      className={`chip${on ? ' on' : ''}`}
                      aria-pressed={on}
                      disabled={!can}
                      title={can ? label : `${label}: signed by ${who.toLowerCase()}`}
                      onClick={() => toggleGate(i, g)}
                    >
                      {g}
                    </button>
                  )
                })}
              </span>
              {CONDS.some((c) => r[c.key] !== null) && <span className="word">for</span>}
              {CONDS.filter((c) => r[c.key] !== null).map((c) => (
                <span className="cond" key={c.key}>
                  <select
                    value={String(r[c.key])}
                    onChange={(e) => set(i, { [c.key]: c.key === 'tier' ? Number(e.target.value) : e.target.value })}
                    aria-label={c.label}
                  >
                    {values[c.key].map((x) => (
                      <option key={x.v} value={x.v}>
                        {x.label}
                      </option>
                    ))}
                  </select>
                  <button type="button" onClick={() => set(i, { [c.key]: null })} aria-label={`Remove ${c.label}`}>
                    ✕
                  </button>
                </span>
              ))}
              {unused.length > 0 && (
                <select
                  className="add-cond"
                  value=""
                  onChange={(e) => {
                    const key = e.target.value as Cond
                    set(i, { [key]: values[key][0].v })
                  }}
                  aria-label="Add condition"
                >
                  <option value="">+</option>
                  {unused.map((c) => (
                    <option key={c.key} value={c.key}>
                      {c.label}
                    </option>
                  ))}
                </select>
              )}
              <span className="end">
                <button className="sm" disabled={i === 0} onClick={() => move(i, -1)} aria-label="Move up">
                  ↑
                </button>
                <button className="sm" disabled={i === rows.length - 1} onClick={() => move(i, 1)} aria-label="Move down">
                  ↓
                </button>
                <button className="icon danger" onClick={() => change(rows.filter((_, j) => j !== i))} aria-label="Remove rule" title="Remove">
                  <Trash />
                </button>
              </span>
            </div>
          )
        })}
        <div className="sentence">
          <button className="link" onClick={() => change([...rows, { person: '', gates: null, model_key: null, tier: null, language: null }])}>
            + Add rule
          </button>
          <span className="end muted small">
            Top rule wins
            <Help>For each gate, the first rule that matches the model assigns it. Put specific rules above general ones. Whoever signed G3 is never assigned G4.</Help>
          </span>
        </div>
      </div>
      <SaveBar dirty={dirty} msg={msg} onSave={save} onDiscard={() => change(base)} />
    </section>
  )
}
