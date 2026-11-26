import { api } from './api'
import type { ParityCell, ParityView } from './api'
import { RagIcon } from './results'
import { Diff, initials, useLoad } from './ui'

const LEVEL: Record<string, string> = { L0: 'WoE', L1: 'Coefficients', L2: 'Probabilities', L3: 'Scores', L4: 'Decisions' }

function Cell({ c }: { c: ParityCell | undefined }) {
  if (!c) return <td className="pcell none">—</td>
  const tip = [
    `${c.metric}: max |Δ| ${c.max_abs_diff ?? '—'} · tolerance ${c.tolerance ?? '—'}`,
    c.n_mismatch ? `${c.n_mismatch.toLocaleString()} of ${(c.n_compared ?? 0).toLocaleString()} differ` : null,
    c.evidence_id,
  ]
    .filter(Boolean)
    .join('\n')
  return (
    <td className={`pcell ${c.passed ? 'ok' : 'bad'}`} title={tip}>
      <RagIcon rag={c.passed ? 'Green' : 'Red'} />
      {!c.passed && c.n_mismatch ? <span className="pn">{c.n_mismatch.toLocaleString()}</span> : null}
    </td>
  )
}

function Edge({ edge }: { edge: NonNullable<ParityView['edge']> }) {
  const groups = [...new Set(edge.cases.map((c) => c.transformation))]
  return (
    <details className="pedge">
      <summary title={[`Legacy side: ${edge.engine}`, edge.evidence_id].filter(Boolean).join('\n')}>
        Edge cases <span className="mono">{edge.n_match}/{edge.n_cases}</span>
        {!!edge.n_not_verified && <span className="tag">{edge.n_not_verified} not verified against SAS</span>}
      </summary>
      <table>
        <thead>
          <tr>
            <th>Step</th>
            <th>Case</th>
            <th className="num">Legacy</th>
            <th className="num">Port</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {groups.map((g) =>
            edge.cases
              .filter((c) => c.transformation === g)
              .map((c, i) => (
                <tr key={g + c.case} className={i === 0 ? 'first' : undefined}>
                  <td className="mono">{i === 0 ? g : ''}</td>
                  <td>{c.case}</td>
                  <td className="num">{c.legacy ?? 'NA'}</td>
                  <td className="num">{c.port ?? 'NA'}</td>
                  <td title={c.cause ?? undefined}>{c.verified ? <RagIcon rag={c.match ? 'Green' : 'Red'} /> : <RagIcon rag="N/A" />}</td>
                </tr>
              )),
          )}
        </tbody>
      </table>
    </details>
  )
}

/** One rebuild's parity: L0–L4 per port, why the first port failed, the fix, the extra checks and the sign-off. */
export function ParityPanel({ runId, signOff = true }: { runId: string; signOff?: boolean }) {
  const { data } = useLoad(() => api.parity(runId), [runId])
  if (!data) return null
  const d = data.diagnosis
  return (
    <div className="parity">
      <div className="row" style={{ gap: 8 }}>
        <span className="tag teal">{data.label}</span>
        {data.rerun && (
          <span
            className={`tag ${data.rerun.status === 'REPRODUCED' ? 'teal' : 'red'}`}
            title={`Legacy code rerun (${data.rerun.isolation}) against the frozen baseline: max |Δp| ${data.rerun.max_abs_p_diff ?? '—'}\n${data.rerun.evidence_id ?? ''}`}
          >
            Legacy rerun {data.rerun.status === 'REPRODUCED' ? '✓' : '✗'}
          </span>
        )}
      </div>

      <table className="pgrid">
        <thead>
          <tr>
            <th />
            {data.levels.map((l) => (
              <th key={l}>
                {l}
                <span>{LEVEL[l]}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.rows.map((r) => (
            <tr key={r.key}>
              <th>{r.label}</th>
              {data.levels.map((l) => (
                <Cell key={l} c={r.cells[l]} />
              ))}
            </tr>
          ))}
        </tbody>
      </table>

      {d && (
        <div className="pdiag">
          <p>
            <span className="src code" />
            <span>
              <span className="tag teal" title={`Deterministic detector, confidence ${d.confidence}`}>
                {d.gotcha}
              </span>{' '}
              {d.explanation.split(/\*([^*]+)\*/).map((s, i) => (i % 2 ? <em key={i}>{s}</em> : s))}
              {d.reversed ? (
                <b title={d.evidence_id ?? undefined}>
                  {' '}
                  {d.reversed.toLocaleString()} of {(d.compared ?? 0).toLocaleString()} decisions reversed.
                </b>
              ) : null}
            </span>
          </p>
          {d.agent && (
            <p>
              <span className="src agent" />
              <span>{d.agent.replace(/\s*\[\^\d+\]/g, '')}</span>
            </p>
          )}
        </div>
      )}

      {data.diff && (
        <details className="pfix" open>
          <summary>Fix</summary>
          <Diff text={data.diff} />
        </details>
      )}

      {data.edge && <Edge edge={data.edge} />}

      {signOff && data.sign_off && (
        <p className="psign">
          <span className="avatar">{initials(data.sign_off.reviewer)}</span>
          <b>{data.sign_off.reviewer}</b>
          <span className="tag amber">Approved at G3</span>
          {data.sign_off.scripted && <span className="tag">Scripted</span>}
          {data.sign_off.comment && <span className="muted">{data.sign_off.comment}</span>}
        </p>
      )}
    </div>
  )
}

