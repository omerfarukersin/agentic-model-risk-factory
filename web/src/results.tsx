import { useState } from 'react'
import type { Plain, Rag, TestRow } from './api'

export const RESULT: Record<Rag, string> = { Red: 'Fail', Amber: 'Warning', Green: 'Pass', 'N/A': 'Not rated' }
const ORDER: Record<Rag, number> = { Red: 0, Amber: 1, Green: 2, 'N/A': 3 }
const SPLIT: Record<string, string> = { dev: 'Development', holdout: 'Holdout', oot: 'Out of time' }

/** Status as an icon: tick, warning, cross, or an empty ring when the test is not rated. */
export function RagIcon({ rag }: { rag: Rag }) {
  const path = {
    Green: 'M5 8.2l2 2 4-4.4',
    Amber: 'M8 4.8v3.6M8 10.8v.4',
    Red: 'M5.6 5.6l4.8 4.8M10.4 5.6l-4.8 4.8',
    'N/A': '',
  }[rag]
  return (
    <svg className={`rag-icon ${rag === 'N/A' ? 'NA' : rag}`} width="16" height="16" viewBox="0 0 16 16" fill="none" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-label={rag}>
      <circle cx="8" cy="8" r="6.6" />
      {path && <path d={path} />}
    </svg>
  )
}

/** A finding's title in plain words; the stored title stays on hover. */
export function FindingTitle({ title, plain }: { title: string; plain?: Plain | null }) {
  if (!plain) return <span>{title}</span>
  return (
    <span title={title}>
      {plain.title}
      {(plain.count ?? 0) > 1 && <span className="muted"> · {plain.count} results flagged</span>}
    </span>
  )
}

/** Two short labelled lines: what a test checks and why, or what the document says and the code does. */
export function Ask({ items }: { items: [string, string | null | undefined][] }) {
  const shown = items.filter(([, text]) => text)
  if (!shown.length) return null
  return (
    <dl className="ask">
      {shown.map(([k, text]) => (
        <div key={k}>
          <dt>{k}</dt>
          <dd>{text}</dd>
        </div>
      ))}
    </dl>
  )
}

/** A test's results: what it checks and why, then each result with its sample, pass line and plain reading.
 * Details adds the confidence interval, why the rating, and the evidence ID. */
export function Results({ id, about, why, rows }: { id: string; about: string; why: string; rows: TestRow[] }) {
  const [tech, setTech] = useState(false)
  const sorted = [...rows].sort((a, b) => ORDER[a.rag] - ORDER[b.rag])
  return (
    <div className="results">
      <Ask items={[['Checks', about], ['Why', why]]} />
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th>Result</th>
              <th>Sample</th>
              <th className="num">Value</th>
              {tech && <th className="num">95% CI</th>}
              <th>Pass line</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((r, i) => {
              const rag = r.excluded ? 'N/A' : r.rag
              const note = r.excluded ?? r.note
              return (
                <tr key={r.evidence_id ?? i}>
                  <td>
                    {r.label ?? r.name}
                    {note && <small>{note}</small>}
                    {tech && r.why_rating && <small>Rating: {r.why_rating}</small>}
                    {tech && r.evidence_id && <small className="mono">{r.evidence_id}</small>}
                  </td>
                  <td className="muted">{r.split ? SPLIT[r.split] ?? r.split : 'All data'}</td>
                  <td className="num">
                    <span className={`res ${rag === 'N/A' ? 'NA' : rag}`}>
                      <RagIcon rag={rag} />
                      {r.value ?? '—'}
                    </span>
                    <small>{RESULT[rag]}</small>
                  </td>
                  {tech && <td className="num muted">{r.ci ? `${r.ci[0]} – ${r.ci[1]}` : '—'}</td>}
                  <td className="muted">{r.target ?? '—'}</td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <button type="button" className="link" aria-expanded={tech} onClick={() => setTech(!tech)}>
        {tech ? 'Hide details' : 'Details'}
      </button>
      {tech && <span className="muted small mono"> {id}</span>}
    </div>
  )
}
