import { api } from './api'
import type { Snippet } from './api'
import { Results } from './results'
import { useLoad } from './ui'

const range = ([a, b]: [number, number]) => (b > a ? `${a}–${b}` : `${a}`)

function Source({ s, commit }: { s: Snippet; commit: string | null }) {
  const hit = (n: number) => s.hits.some(([a, b]) => n >= a && n <= b)
  const many = s.hits.length > 1 || s.hits[0][1] > s.hits[0][0]
  return (
    <figure className={`srcview ${s.side}`} title={s.labels.join('\n')}>
      <figcaption>
        <span className="mono">{s.path}</span>
        <span className="lines">
          {many ? 'Lines' : 'Line'} {s.hits.map(range).join(', ')}
          {commit && ` · ${commit.slice(0, 7)}`}
        </span>
      </figcaption>
      <pre>
        {s.lines.map((text, i) => {
          const n = s.first + i
          return (
            <span key={n} className={hit(n) ? 'hit' : undefined}>
              <i>{n}</i>
              {text || ' '}
            </span>
          )
        })}
      </pre>
    </figure>
  )
}

function Side({ title, cls, snippets, commit }: { title: string; cls: string; snippets: Snippet[]; commit: string | null }) {
  return (
    <div className={cls}>
      <h4>{title}</h4>
      {snippets.map((s) => (
        <Source key={`${s.path}${s.first}`} s={s} commit={commit} />
      ))}
    </div>
  )
}

/** What a finding rests on: its test results in plain words, and the document and code lines side by side, found by code. */
export function ProofView({ runId, findingId }: { runId: string; findingId: string }) {
  const { data, error } = useLoad(() => api.proof(runId, findingId), [runId, findingId])
  if (error) return <div className="notice error">{error}</div>
  if (!data) return <p className="spinner">Loading…</p>
  const doc = data.snippets.filter((s) => s.side === 'doc')
  const code = data.snippets.filter((s) => s.side === 'code')
  if (!data.tests.length && !data.values.length && !data.snippets.length) return null
  return (
    <div className="proof">
      {data.tests.map((t) => (
        <div key={t.id}>
          {data.tests.length > 1 && <h4>{t.title}</h4>}
          <Results id={t.id} about={t.about} why={t.why} rows={t.rows} />
        </div>
      ))}
      {data.values.length > 0 && (
        <ul className="proof-values">
          {data.values.map((v) => (
            <li key={v.ref}>
              <span className="k">{v.title}</span>
              <span className="v">{String(v.display ?? '—')}</span>
            </li>
          ))}
        </ul>
      )}
      {(doc.length > 0 || code.length > 0) && (
        <div className={`proof-sides${doc.length && code.length ? ' two' : ''}`}>
          {doc.length > 0 && <Side title="Document says" cls="doc-side" snippets={doc} commit={data.commit} />}
          {code.length > 0 && <Side title="Code does" cls="code-side" snippets={code} commit={data.commit} />}
        </div>
      )}
    </div>
  )
}
