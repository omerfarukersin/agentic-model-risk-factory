import { useState } from 'react'
import { api } from '../api'
import type { Person, Role, Team } from '../api'
import { Check, initials, Loading, Pencil, ROLE, SaveBar, SHORT_ROLE, Trash, useLoad } from '../ui'

const ROLES = Object.keys(ROLE) as Role[]

export default function People() {
  const { data, error } = useLoad(api.team)
  return data ? <Editor saved={data} /> : <Loading error={error} />
}

type Row = Person & { orig: string | null } // orig: the saved name, to carry renames into rules and owners

const rowsOf = (people: Person[]): Row[] => people.map((p) => ({ ...p, orig: p.name }))

function Editor({ saved }: { saved: Team }) {
  const [base, setBase] = useState(rowsOf(saved.people))
  const [people, setPeople] = useState(base)
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [editing, setEditing] = useState<number | null>(null)
  const dirty = JSON.stringify(people) !== JSON.stringify(base)

  const edit = (i: number, patch: Partial<Row>) => {
    setMsg(null)
    setPeople(people.map((p, j) => (j === i ? { ...p, ...patch } : p)))
  }
  // One role per person (D-069); none for a model owner who signs nothing.
  const toggle = (i: number, role: Role) => edit(i, { roles: people[i].roles.includes(role) ? [] : [role] })

  async function save() {
    try {
      // A renamed or removed person must not leave a rule or an ownership pointing at nobody.
      const latest = await api.team()
      const kept = people.filter((p) => p.name.trim())
      const names = new Map(kept.filter((p) => p.orig).map((p) => [p.orig!, p.name.trim()]))
      const rename = (n: string) => names.get(n) ?? ''
      const next = await api.saveTeam({
        people: kept.map(({ name, roles }) => ({ name, roles })),
        owners: Object.fromEntries(
          Object.entries(latest.owners)
            .map(([k, v]) => [k, rename(v)])
            .filter(([, v]) => v),
        ),
        rules: latest.rules.map((r) => ({ ...r, person: rename(r.person) })).filter((r) => r.person),
      })
      setEditing(null)
      setBase(rowsOf(next.people))
      setPeople(rowsOf(next.people))
      setMsg({ ok: true, text: 'Saved' })
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message })
    }
  }

  return (
    <div className="stack" style={{ gap: 24 }}>
      <h1>People</h1>
      {people.length > 0 && (
        <table className="inv team">
          <thead>
            <tr>
              <th>Name</th>
              <th>Role</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {people.map((p, i) => (
              <tr key={i}>
                <td>
                  <span className="row" style={{ flexWrap: 'nowrap', gap: 10 }}>
                    <span className="avatar">{initials(p.name) || '?'}</span>
                    {editing === i ? (
                      <input type="text" value={p.name} placeholder="Name" onChange={(e) => edit(i, { name: e.target.value })} aria-label="Name" autoFocus />
                    ) : (
                      p.name
                    )}
                  </span>
                </td>
                <td>
                  <span className="chips">
                    {editing === i
                      ? ROLES.map((r) => (
                          <button key={r} type="button" className={`chip${p.roles.includes(r) ? ' on' : ''}`} aria-pressed={p.roles.includes(r)} onClick={() => toggle(i, r)} title={ROLE[r]}>
                            {SHORT_ROLE[r]}
                          </button>
                        ))
                      : p.roles.map((r) => (
                          <span key={r} className="tag teal" title={ROLE[r]}>
                            {SHORT_ROLE[r]}
                          </span>
                        ))}
                  </span>
                </td>
                <td className="r">
                  <span className="row" style={{ flexWrap: 'nowrap', gap: 6, justifyContent: 'flex-end' }}>
                    <button
                      className={`icon${editing === i ? ' on' : ''}`}
                      onClick={() => setEditing(editing === i ? null : i)}
                      aria-label={editing === i ? 'Done' : `Edit ${p.name}`}
                      title={editing === i ? 'Done' : 'Edit'}
                    >
                      {editing === i ? <Check /> : <Pencil />}
                    </button>
                    <button
                      className="icon danger"
                      onClick={() => (setMsg(null), setEditing(null), setPeople(people.filter((_, j) => j !== i)))}
                      aria-label={`Remove ${p.name}`}
                      title="Remove"
                    >
                      <Trash />
                    </button>
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div>
        <button
          className="sm"
          onClick={() => {
            setPeople([...people, { name: '', roles: [], orig: null }])
            setEditing(people.length)
          }}
        >
          Add person
        </button>
      </div>
      <SaveBar dirty={dirty} msg={msg} onSave={save} onDiscard={() => (setPeople(base), setEditing(null), setMsg(null))} />
    </div>
  )
}
