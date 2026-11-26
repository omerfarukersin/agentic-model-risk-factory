import { useState } from 'react'

/** The opening screen: Start, the Proofline animation, then the app. On the public demo's first visit, Start also
 * creates the visitor's own workspace. */
export function Intro({ prepare, onDone }: { prepare?: () => Promise<unknown>; onDone: () => void }) {
  const [phase, setPhase] = useState<'idle' | 'playing' | 'leaving'>('idle')
  const [msg, setMsg] = useState<string | null>(null)
  async function start() {
    setPhase('playing')
    setMsg(null)
    try {
      await Promise.all([prepare?.(), new Promise((r) => setTimeout(r, 3000))])
      setPhase('leaving')
      setTimeout(onDone, 600)
    } catch (err) {
      setMsg((err as Error).message)
      setPhase('idle')
    }
  }
  return (
    <div className={`intro ${phase}`}>
      {phase === 'idle' ? (
        <div className="stack" style={{ gap: 16, alignItems: 'center' }}>
          {msg && <div className="notice error">{msg}</div>}
          <button className="intro-start" onClick={start} autoFocus>
            Start
          </button>
        </div>
      ) : (
        <div className="intro-play">
          <img src="/logo.png" alt="Proofline" />
          <i aria-hidden />
          <p>
            <span className="a">Agents draft.</span> <span className="c">Code proves.</span> <span className="p">People sign.</span>
          </p>
        </div>
      )}
    </div>
  )
}
