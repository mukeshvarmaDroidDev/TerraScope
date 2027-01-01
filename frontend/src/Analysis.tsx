import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import { areaLink, downloadReport, short, startAnalysis, suggestedPeriods, waitForJob } from './api'
import type { Dates, History as Months, Periods, Point, Result } from './api'
import History from './History'

export type View = 'before' | 'after' | 'compare' | 'changes'

// oxlint-disable-next-line react/only-export-components -- the number of the crop category in the API
export const CROPS = 3 // crops change every season, so they are shown apart from lasting change

const VIEWS: { id: View; name: string }[] = [
  { id: 'changes', name: 'Changes' },
  { id: 'before', name: 'Before' },
  { id: 'after', name: 'After' },
  { id: 'compare', name: 'Compare' },
]

type Props = {
  corners: Point[]
  dates: Dates | null // the dates of a saved place, or null for the suggested ones
  onResult: (result: Result | null) => void
}

export default function Analysis({ corners, dates, onResult }: Props) {
  const [periods, setPeriods] = useState<Periods | null>(null)
  const [step, setStep] = useState('')
  const [error, setError] = useState('')
  const open = useRef(true) // becomes false when this panel closes, so we stop asking

  useEffect(() => {
    open.current = true
    suggestedPeriods()
      .then((found) => open.current && setPeriods({ ...found, ...dates }))
      .catch(() => open.current && setError('The dates could not be loaded. Please try again.'))
    return () => {
      open.current = false
    }
  }, [dates])

  function changeDay(when: 'before' | 'after', side: 'start' | 'end', day: string) {
    setPeriods((old) => old && { ...old, [when]: { ...old[when], [side]: day } })
  }

  async function run() {
    if (!periods) return
    setError('')
    onResult(null)
    setStep('Starting')
    try {
      const id = await startAnalysis(corners, periods)
      const result = await waitForJob<Result>(id, setStep, () => open.current)
      if (result) onResult(result)
    } catch (problem) {
      if (open.current) setError((problem as Error).message)
    }
    if (open.current) setStep('')
  }

  if (!periods) return error ? <p className="error">{error}</p> : null

  const { before, after } = periods
  const complete = before.start && before.end && after.start && after.end
  const inOrder = before.start <= before.end && before.end < after.start && after.start <= after.end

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
    </div>
  )
}

type ResultsProps = {
  corners: Point[]
  result: Result
  history?: Months
  view: View
  hidden: number[] // the kinds of change that are switched off
  onView: (view: View) => void
  onHidden: (hidden: number[]) => void
  children: ReactNode // the part for saving this place
}

export function Results({ corners, result, history, view, hidden, onView, onHidden, children }: ResultsProps) {
  const [note, setNote] = useState('')
  const lasting = result.changes.filter((change) => change.id !== CROPS)
  const crops = result.changes.find((change) => change.id === CROPS)
  const largest = Math.max(...lasting.map((change) => change.area_ha), 0.01)

  // On a phone this panel is directly below the map, so go back to the top to show it.
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [])

  function toggle(id: number) {
    onHidden(hidden.includes(id) ? hidden.filter((item) => item !== id) : [...hidden, id])
    onView('changes')
  }

  async function download() {
    setNote('Making the report...')
    try {
      await downloadReport(result.id)
      setNote('')
    } catch (problem) {
      setNote((problem as Error).message)
    }
  }

  async function copyLink() {
    const link = result.id === 'example' ? `${window.location.origin}/#example` : areaLink(corners, result)
    try {
      await navigator.clipboard.writeText(link)
      setNote('Link copied. It opens this area and these dates.')
    } catch {
      setNote(`Copy this link: ${link}`)
    }
  }

  return (
    <section className="panel results">
      <h2>What changed</h2>
      <p>
        <strong>{short(result.total_ha)} hectares</strong>
        <br />
        This is an estimate. Its accuracy has not been measured yet.
      </p>
      <div className="tools">
        {VIEWS.map((item) => (
          <button key={item.id} type="button" aria-pressed={view === item.id} onClick={() => onView(item.id)}>
            {item.name}
          </button>
        ))}
      </div>
      <p className="note">
        {view === 'changes'
          ? 'The map below the colours is a sharp photo from another date. It only helps you find your way: the changes are measured on the two Sentinel-2 photos.'
          : 'Sentinel-2 photo. It sees squares of 10 x 10 metres, so it looks soft when you are close.'}
      </p>
      <ul className="changes">
        {lasting.map((change) => (
          <li key={change.id}>
            <label>
              <input type="checkbox" checked={!hidden.includes(change.id)} onChange={() => toggle(change.id)} />
              {change.name}
            </label>
            <span>{short(change.area_ha)} ha</span>
            <i style={{ width: `${(change.area_ha / largest) * 100}%`, background: change.color }} />
          </li>
        ))}
      </ul>
      {crops && crops.area_ha > 0 && (
        <div className="crops">
          <label>
            <input type="checkbox" checked={!hidden.includes(CROPS)} onChange={() => toggle(CROPS)} />
            <i style={{ background: crops.color }} />
            Show farmland
          </label>
          <p className="note">
            {short(crops.area_ha)} ha in or beside farmland is probably crops at a different stage. That is normal
            between seasons, so it is not counted. Look here too if you are checking for cleared land.
          </p>
        </div>
      )}
      <button type="button" onClick={download}>
        Download PDF report
      </button>
      <button className="quiet" type="button" onClick={copyLink}>
        Copy link
      </button>
      {note && <p role="status">{note}</p>}
      {children}
      <details>
        <summary>Images and limits</summary>
        <p>
          Images before: {result.images_used.before.join(', ') || 'not listed'}
          <br />
          Images after: {result.images_used.after.join(', ') || 'not listed'}
        </p>
        <ul>
          {[...result.warnings, ...result.limitations].map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      </details>
      <History corners={corners} ready={history} />
    </section>
  )
}
