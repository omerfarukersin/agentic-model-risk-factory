import { useMemo, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { api } from '../api'
import { Loading, useLoad } from '../ui'

const TYPE_LABEL: Record<string, string> = {
  CODE: 'Legacy code',
  DOC: 'Documents',
  DATA: 'Data',
  MET: 'Metrics',
  PAR: 'Parity',
  TEST: 'Tests',
  APPROVAL: 'Sign-offs',
  FC: 'Fact-check',
  PLOT: 'Plots',
}

function Evidence({ runId }: { runId: string }) {
  const { data, error } = useLoad(() => api.evidence(runId), [runId])
  const [q, setQ] = useState('')
  const [type, setType] = useState('')
  const rows = useMemo(
    () =>
      (data ?? []).filter(
        (e) =>
          (!type || e.type === type) &&
          (!q || `${e.ref} ${e.title} ${e.display ?? ''}`.toLowerCase().includes(q.toLowerCase())),
      ),
    [data, q, type],
  )
  if (!data) return <Loading error={error} />
  const types = [...new Set(data.map((e) => e.type))]
  return (
    <div className="stack" style={{ gap: 14 }}>
      <p className="muted" style={{ maxWidth: '80ch' }}>
        Every number in the report comes from one of these {data.length} records. Code produced each one; the agents
        only cite them by reference.
      </p>
      <div className="row">
        <input type="text" placeholder="Search references and titles" value={q} onChange={(e) => setQ(e.target.value)} style={{ minWidth: 320 }} />
        <select value={type} onChange={(e) => setType(e.target.value)} aria-label="Evidence type">
          <option value="">All types</option>
          {types.map((t) => (
            <option key={t} value={t}>
              {TYPE_LABEL[t] ?? t}
            </option>
          ))}
        </select>
        <span className="muted small">{rows.length} shown</span>
      </div>
      <table>
        <thead>
          <tr>
            <th>Reference</th>
            <th>What it is</th>
            <th>Value</th>
            <th>Produced by</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((e) => (
            <tr key={e.id}>
              <td>
                <code>{e.ref}</code>
              </td>
              <td>{e.title}</td>
              <td>{e.display ?? ''}</td>
              <td className="muted small">
                {e.produced_by}
                <div>{e.source}</div>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Report() {
  const { id = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const { data: run, error } = useLoad(() => api.run(id), [id])
  if (!run) return <Loading error={error} />

  const tabs = [
    ...(run.files.includes('report.html') ? [{ key: 'report.html', label: 'Validation report' }] : []),
    ...(run.files.includes('model_doc.html') ? [{ key: 'model_doc.html', label: 'Model documentation' }] : []),
    { key: 'evidence', label: 'Evidence' },
  ]
  const tab = tabs.find((t) => t.key === params.get('file'))?.key ?? tabs[0].key

  return (
    <div className="stack" style={{ gap: 18 }}>
      <div>
        <p className="muted small">
          <Link to="/reviews">Reviews</Link> / <Link to={`/reviews/${id}`}>{run.model_key.toUpperCase()}</Link> / Report
        </p>
        <h1 style={{ marginTop: 6 }}>{run.model_key.toUpperCase()} report and evidence</h1>
      </div>
      <div className="tabs" role="tablist">
        {tabs.map((t) => (
          <button
            key={t.key}
            role="tab"
            aria-selected={tab === t.key}
            className={tab === t.key ? 'on' : ''}
            onClick={() => setParams({ file: t.key })}
          >
            {t.label}
          </button>
        ))}
      </div>
      {tab === 'evidence' ? (
        <Evidence runId={id} />
      ) : (
        <iframe className="frame" title={tab} src={api.fileUrl(id, tab)} sandbox="allow-same-origin allow-popups" />
      )}
    </div>
  )
}
