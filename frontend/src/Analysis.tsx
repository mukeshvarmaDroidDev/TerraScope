import { useEffect, useRef, useState } from 'react'
import { readAnalysis, startAnalysis, suggestedPeriods } from './api'
import type { Periods, Point, Result } from './api'

export type View = 'before' | 'after' | 'changes'

const VIEWS: { id: View; name: string }[] = [
  { id: 'before', name: 'Before' },
  { id: 'after', name: 'After' },
  { id: 'changes', name: 'Changes' },
]

type Props = {
  corners: Point[]
  view: View
  onView: (view: View) => void
  onResult: (result: Result | null) => void
}

const wait = (seconds: number) => new Promise((ready) => setTimeout(ready, seconds * 1000))

export default function Analysis({ corners, view, onView, onResult }: Props) {
  const [periods, setPeriods] = useState<Periods | null>(null)
  const [step, setStep] = useState('')
  const [error, setError] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const open = useRef(true) // becomes false when this panel closes, so we stop asking

  useEffect(() => {
    open.current = true
    suggestedPeriods()
      .then((found) => open.current && setPeriods(found))
      .catch(() => open.current && setError('The dates could not be loaded. Is the API running?'))
    return () => {
      open.current = false
    }
  }, [])

  function changeDay(when: 'before' | 'after', side: 'start' | 'end', day: string) {
    setPeriods((old) => old && { ...old, [when]: { ...old[when], [side]: day } })
  }

  function show(next: Result | null) {
    setResult(next)
    onResult(next)
  }

  async function run() {
    if (!periods) return
    setError('')
    show(null)
    setStep('Starting')
    try {
      const id = await startAnalysis(corners, periods)
      while (open.current) {
        const job = await readAnalysis(id)
        if (!open.current) return
        if (job.status === 'done') {
          show(job.result)
          break
        }
        if (job.status === 'failed') throw new Error(job.error ?? 'The analysis stopped.')
        setStep(job.step)
        await wait(1)
      }
    } catch (problem) {
      if (open.current) setError((problem as Error).message)
    }
    if (open.current) setStep('')
  }

  if (!periods) return error ? <p className="error">{error}</p> : null

  const { before, after } = periods
  const complete = before.start && before.end && after.start && after.end
  const inOrder = before.start <= before.end && before.end < after.start && after.start <= after.end
  const largest = Math.max(...(result?.changes.map((change) => change.area_ha) ?? []), 0.01)

  return (
    <div className="analysis">
      {(['before', 'after'] as const).map((when) => (
        <fieldset key={when} disabled={step !== ''}>
          <legend>{when === 'before' ? 'Before' : 'After'}</legend>
          {(['start', 'end'] as const).map((side) => (
            <input
              key={side}
              type="date"
              aria-label={`${when} ${side}`}
              min={periods.first}
              value={periods[when][side]}
              onChange={(event) => changeDay(when, side, event.target.value)}
            />
          ))}
        </fieldset>
      ))}
      {complete && !inOrder && <p className="error">The Before period must end before the After period starts.</p>}
      {before.start.slice(5, 7) !== after.start.slice(5, 7) && (
        <p>The periods start in different months, so normal crop changes may look like land change.</p>
      )}
      <button type="button" onClick={run} disabled={!complete || !inOrder || step !== ''}>
        {step ? 'Working...' : 'Run analysis'}
      </button>
      {step && <p role="status">{step}. This can take a few minutes.</p>}
      {error && <p className="error">{error}</p>}

      {result && (
        <>
          <div className="tools">
            {VIEWS.map((item) => (
              <button key={item.id} type="button" aria-pressed={view === item.id} onClick={() => onView(item.id)}>
                {item.name}
              </button>
            ))}
          </div>
          <p>
            <strong>{result.total_ha.toFixed(1)} hectares</strong> changed
          </p>
          <ul className="changes">
            {result.changes.map((change) => (
              <li key={change.id}>
                <span>{change.name}</span>
                <span>{change.area_ha.toFixed(1)} ha</span>
                <i style={{ width: `${(change.area_ha / largest) * 100}%`, background: change.color }} />
              </li>
            ))}
          </ul>
          <details>
            <summary>How sure is this?</summary>
            <ul>
              {[...result.warnings, ...result.limitations].map((note) => (
                <li key={note}>{note}</li>
              ))}
            </ul>
            <p>
              Images before: {result.images_used.before.join(', ') || 'not listed'}
              <br />
              Images after: {result.images_used.after.join(', ') || 'not listed'}
            </p>
          </details>
        </>
      )}
    </div>
  )
}