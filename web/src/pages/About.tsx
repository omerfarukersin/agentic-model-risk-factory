import { api } from '../api'
import { initials, useLoad } from '../ui'

const TEAM = ['Omer Faruk Ersin', 'Jose Eduardo Anaya Anaya', 'Mehmet Gorkem Gezgic', 'Ganavi Karthikeyan']
const REPOS = [
  ['Proofline', 'github.com/omerfarukersin/agentic-model-risk-factory'],
  ['The demo bank\'s models', 'github.com/anayaanj/proofline-demo-bank'],
]

export default function About() {
  const { data: repo } = useLoad(api.repo, [], 'repo')
  return (
    <div className="stack about">
      <h1>About</h1>
      <p>
        Proofline is a model risk factory for a bank's legacy models. It takes an old SAS, R or Python model and builds
        its inventory record, rewrites its documentation from the code, rebuilds it in Python with proof that the
        answers match, validates performance, stability and fairness, and drafts the validation report. After every
        stage it waits for a named person to sign.
      </p>
      <p className="voices-inline">
        <span className="a">Agents draft.</span> <span className="c">Code proves.</span> <span className="p">People sign.</span>
      </p>
      <section className="stack" style={{ gap: 12 }}>
        <h2>Team</h2>
        <ul className="about-team">
          {TEAM.map((name) => (
            <li key={name}>
              <span className="avatar">{initials(name).slice(0, 2)}</span>
              {name}
            </li>
          ))}
        </ul>
        <p className="muted">
          MSc in Business Analytics and AI for Management, Trinity College Dublin. Built for the Trinity Data &amp; AI Hackathon
          2026, where it won second place. We had fun doing it!
        </p>
      </section>
      <section className="stack" style={{ gap: 6 }}>
        <h2>Repositories</h2>
        {REPOS.map(([label, url]) => (
          <p key={url}>
            {label}: <a href={`https://${url}`} target="_blank" rel="noreferrer">{url}</a>
          </p>
        ))}
      </section>
      <section className="stack" style={{ gap: 6 }}>
        <h2>This demo</h2>
        <p className="muted">
          The models are practice models with planted defects, on public or synthetic data.
          {repo?.connected && <> Model repository: {repo.name}.</>}
          {repo && <> AI answers: {repo.llm_mode === 'replay' ? 'replayed from recordings' : repo.llm_mode}.</>}
        </p>
      </section>
    </div>
  )
}
