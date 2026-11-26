import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter, Link, Navigate, NavLink, Outlet, useLocation, useRouteError } from 'react-router'
import { RouterProvider } from 'react-router/dom'
import { api } from './api'
import { Intro } from './demo'
import { Tour } from './tour'
import { initials, setMe, useLoad, useMe } from './ui'
import Models from './pages/Models'
import Overview from './pages/Overview'
import Monitoring from './pages/Monitoring'
import Value from './pages/Value'
import Model from './pages/Model'
import Reviews, { NewReview, ReviewsIndex } from './pages/Reviews'
import Review from './pages/Review'
import Report from './pages/Report'
import Settings from './pages/Settings'
import People from './pages/People'
import About from './pages/About'
import './index.css'

function Me() {
  const me = useMe()
  const { pathname } = useLocation()
  const { data: team } = useLoad(api.team, [pathname], 'team')
  const [editing, setEditing] = useState(false)
  const people = team?.people ?? []
  const first = people[0]?.name
  useEffect(() => {
    if (!me && first) setMe(first) // nobody chosen yet: start as the first person on the team
  }, [me, first])
  if (people.length && (!me || editing))
    return (
      <select
        className="me"
        value={people.some((p) => p.name === me) ? me : ''}
        onChange={(e) => {
          setMe(e.target.value)
          setEditing(false)
        }}
        onBlur={() => setEditing(false)}
        aria-label="You are"
        autoFocus={editing}
      >
        <option value="" disabled>
          Who are you?
        </option>
        {people.map((p) => (
          <option key={p.name}>{p.name}</option>
        ))}
      </select>
    )
  if (!me || editing)
    return (
      <form
        className="me"
        onSubmit={(e) => {
          e.preventDefault()
          const name = new FormData(e.currentTarget).get('name')?.toString().trim()
          if (name) setMe(name)
          setEditing(false)
        }}
      >
        <input name="name" defaultValue={me} placeholder="Your name" aria-label="Your name" autoComplete="name" autoFocus={editing} />
      </form>
    )
  return (
    <button className="me" onClick={() => setEditing(true)} title="Change name">
      <span className="avatar">{initials(me)}</span>
      {me}
    </button>
  )
}

const INTRO = 'proofline.intro'

function Shell() {
  const { pathname } = useLocation()
  const { data: ws, reload } = useLoad(api.workspace, [pathname], 'workspace')
  const [intro, setIntro] = useState(() => sessionStorage.getItem(INTRO) == null)
  const fresh = !!ws?.demo && !ws.ready // the public demo's first visit: no workspace yet
  if (fresh && !intro) setIntro(true)
  return (
    <>
      {ws && !fresh && <Workspace demo={!!ws.demo} />}
      {intro && (
        <Intro
          prepare={fresh ? () => api.newWorkspace().then(reload) : undefined}
          onDone={() => {
            sessionStorage.setItem(INTRO, '1')
            setIntro(false)
          }}
        />
      )}
    </>
  )
}

function Workspace({ demo }: { demo: boolean }) {
  return (
    <div className="shell">
      <aside className="rail">
        <img src="/logo.png" alt="Proofline" />
        <nav aria-label="Main">
          <NavLink to="/" end>Overview</NavLink>
          <NavLink to="/models">Models</NavLink>
          <NavLink to="/reviews">Reviews</NavLink>
          <NavLink to="/monitoring">Monitoring</NavLink>
          <NavLink to="/value">Value</NavLink>
          <NavLink to="/people">People</NavLink>
          <NavLink to="/settings">Settings</NavLink>
        </nav>
        <Tour demo={demo} />
        <div className="voices">
          <div className="a">Agents draft.</div>
          <div className="c">Code proves.</div>
          <div className="p">People sign.</div>
        </div>
        <Me />
        <nav className="rail-foot" aria-label="About">
          <NavLink to="/about">About</NavLink>
        </nav>
      </aside>
      <main className="main">
        <Outlet />
      </main>
    </div>
  )
}

function ErrorPage() {
  const err = useRouteError() as Error | undefined
  return (
    <div className="main stack">
      <h1>This page could not be shown</h1>
      <div className="notice error">{err?.message ?? 'Unknown error'}</div>
      <Link to="/models">Back to models</Link>
    </div>
  )
}

const router = createBrowserRouter([
  {
    path: '/',
    Component: Shell,
    ErrorBoundary: ErrorPage,
    children: [
      { index: true, Component: Overview },
      { path: 'models', Component: Models },
      { path: 'models/:key', Component: Model },
      { path: 'monitoring', Component: Monitoring },
      { path: 'value', Component: Value },
      { path: 'impact', element: <Navigate to="/value" replace /> },
      {
        path: 'reviews',
        Component: Reviews,
        children: [
          { index: true, Component: ReviewsIndex },
          { path: 'new', Component: NewReview },
          { path: ':id', Component: Review },
        ],
      },
      { path: 'reviews/:id/report', Component: Report },
      { path: 'people', Component: People },
      { path: 'settings', Component: Settings },
      { path: 'about', Component: About },
    ],
  },
])

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <RouterProvider router={router} />
  </StrictMode>,
)
