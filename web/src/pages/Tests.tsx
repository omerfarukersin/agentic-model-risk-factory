import { Fragment, useState } from 'react'
import { Link } from 'react-router'
import { api } from '../api'
import type { Rag, RegistryVersion, ValidationTest } from '../api'
import { ParityPanel } from '../parity'
import { RagIcon, RESULT, Results } from '../results'
import { Loading, RagLabel, Sev, useLoad, when } from '../ui'

function Detail({ t, versions, runId }: { t: ValidationTest; versions: Record<string, string>; runId: string }) {
  return (
    <div className="stack" style={{ gap: 20 }}>
      {t.id === 'PARITY' && runId ? (
        <ParityPanel runId={runId} />
      ) : (
        <Results id={t.id} about={t.about} why={t.why} rows={t.rows} />
      )}

      <section>
        <h3 className="sec">History</h3>
        <table>
          <thead>
            <tr>
              <th>Status</th>
              <th>Review</th>
              <th>Version</th>
              <th className="num">Value</th>
            </tr>
          </thead>
          <tbody>
            {t.history.map((h) => (
              <tr key={h.run_id}>
                <td>
                  <RagLabel rag={h.rag}>{RESULT[h.rag]}</RagLabel>
                </td>
                <td>
                  <Link to={`/reviews/${h.run_id}`}>{when(h.started_at)}</Link>
                </td>
                <td className="muted">{versions[h.run_id] ? `v${versions[h.run_id]}` : '—'}</td>
                <td className="num" title={h.name}>
                  {h.value ?? '—'}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}

const ORDER: Record<Rag, number> = { Red: 0, Amber: 1, Green: 2, 'N/A': 3 }

export default function Tests({ modelKey, registry, onFinding }: { modelKey: string; registry: RegistryVersion[]; onFinding: (id: string) => void }) {
  const { data, error } = useLoad(() => api.tests(modelKey), [modelKey])
  const [open, setOpen] = useState<string | null>(null)
  if (!data) return <Loading error={error} />
  if (!data.tests.length) return <div className="empty">No validation yet.</div>

  const versions = Object.fromEntries(registry.filter((v) => v.run_id).map((v) => [v.run_id!, v.version]))
  const tests = [...data.tests].sort((a, b) => ORDER[a.rag] - ORDER[b.rag])
  const toggle = (id: string) => setOpen(open === id ? null : id)

  return (
    <div className="scroll-x">
      <table className="tests">
        <thead>
          <tr>
            <th>Test</th>
            <th style={{ width: 130 }}>Result</th>
            <th style={{ width: 110 }}>Risk</th>
            <th style={{ width: 90 }}>Finding</th>
          </tr>
        </thead>
        <tbody>
          {tests.map((t) => (
            <Fragment key={t.id}>
              <tr className={`trow ${t.rag === 'N/A' ? 'NA' : t.rag}${open === t.id ? ' on' : ''}`} onClick={() => toggle(t.id)}>
                <td>
                  <button className="plain" aria-expanded={open === t.id} title={t.id} onClick={(e) => { e.stopPropagation(); toggle(t.id) }}>
                    {t.title}
                  </button>
                </td>
                <td>
                  <span className={`res ${t.rag === 'N/A' ? 'NA' : t.rag}`}>
                    <RagIcon rag={t.rag} />
                    {RESULT[t.rag]}
                  </span>
                </td>
                <td>{t.finding ? <Sev s={t.finding.severity} /> : <span className="muted">—</span>}</td>
                <td>
                  {t.finding ? (
                    <button className="link mono" onClick={(e) => { e.stopPropagation(); onFinding(t.finding!.id) }}>
                      {t.finding.id}
                    </button>
                  ) : (
                    <span className="muted">—</span>
                  )}
                </td>
              </tr>
              {open === t.id && (
                <tr className="tdetail">
                  <td colSpan={4}>
                    <Detail t={t} versions={versions} runId={data.run_id ?? ""} />
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  )
}
