import { useEffect } from 'react'
import { Link } from 'react-router'
import { api } from '../api'
import { Empty, TaskList, useActions } from '../board'
import { tasksFor } from '../stage'
import { Loading, useLoad, useMe } from '../ui'

export default function Overview() {
  const me = useMe()
  const { data, error, reload } = useLoad(api.portfolio, [], 'portfolio')
  const { onStart, onIssues } = useActions()
  useEffect(() => {
    api.syncRemediation().then((r) => r.changed && reload(), () => {})
  }, [reload])
  if (!data) return <Loading error={error} />
  const tasks = me ? tasksFor(data, me) : []

  return (
    <div className="stack" style={{ gap: 24 }}>
      <h1>{me ? `Hello, ${me.split(' ')[0]}` : 'Hello'}</h1>
      <section className="ov-card" aria-labelledby="ov-tasks">
        <div className="ov-head">
          <h2 id="ov-tasks" className="ov-label">
            Waiting on you {tasks.length > 0 && <span className="ov-count">{tasks.length}</span>}
          </h2>
          {tasks.length > 5 && <Link to="/reviews" className="small">All</Link>}
        </div>
        {tasks.length ? <TaskList tasks={tasks} limit={5} onStart={onStart} onIssues={onIssues} /> : <Empty me={me} />}
      </section>
    </div>
  )
}
