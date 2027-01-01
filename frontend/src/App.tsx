import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { loadExample, measureArea, onWaking, readAreaLink, searchPlaces } from './api'
import type { AreaSize, Dates, Example, Place, Point, Result } from './api'
import Analysis, { CROPS, Results } from './Analysis'
import type { View } from './Analysis'
import Account, { SavePlace } from './Account'
import { signIn, useUser } from './database'
import MapView from './MapView'
import type { Tool } from './MapView'
import './App.css'

const TOOLS: { id: Tool; name: string; help: string }[] = [
  { id: 'rectangle', name: 'Rectangle', help: 'Press on the map, drag across your area and let go.' },
  { id: 'freehand', name: 'Free shape', help: 'Press on the map, draw around your area and let go.' },
]

const WAITING = 'terrascope-area' // keeps the area in this tab while the user signs in

export default function App() {
  const user = useUser()
  const [saved, setSaved] = useState(0)
  const [opened, setOpened] = useState<Point[] | null>(null)
  const [dates, setDates] = useState<Dates | null>(null)
  const [place, setPlace] = useState<Place | null>(null)
  const [found, setFound] = useState<Place[]>([])
  const [searchNote, setSearchNote] = useState('')
  const [tool, setTool] = useState<Tool | null>(null)
  const [corners, setCorners] = useState<Point[]>([])
  const [size, setSize] = useState<AreaSize | null>(null)
  const [error, setError] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const [view, setView] = useState<View>('changes')
  const [hidden, setHidden] = useState<number[]>([CROPS])
  const [example, setExample] = useState<Example | null>(null)
  const [waking, setWaking] = useState(false)
  const newest = useRef(0) // counts the changes, so a late answer for an old shape is ignored

  useEffect(() => {
    onWaking(setWaking)
    return () => onWaking(() => {})
  }, [])

  const changeArea = useCallback(async (next: Point[]) => {
    const change = ++newest.current
    setTool(null)
    setCorners(next)
    setSize(null)
    setResult(null)
    setView('changes')
    setHidden([CROPS])
    setError('')
    if (next.length < 3) return
    try {
      const answer = await measureArea(next)
      if (change === newest.current) setSize(answer)
    } catch {
      if (change === newest.current) setError('The area could not be measured. Please try again.')
    }
  }, [])

  // Show an area that was not drawn just now: a saved place, or the area from before the sign-in.
  const openArea = useCallback(
    (next: Point[], nextDates: Dates) => {
      changeArea(next)
      setDates(nextDates)
      setOpened([...next])
    },
    [changeArea],
  )

  useEffect(() => {
    const waiting = sessionStorage.getItem(WAITING)
    sessionStorage.removeItem(WAITING)
    if (!waiting) return
    const { corners: next, before, after } = JSON.parse(waiting)
    // oxlint-disable-next-line react/set-state-in-effect -- runs once, after coming back from the sign-in page
    openArea(next, { before, after })
  }, [openArea])

  useEffect(() => {
    const { hash } = window.location
    if (!hash.startsWith('#map?')) return
    const shared = readAreaLink(hash)
    // oxlint-disable-next-line react/set-state-in-effect -- runs once, when a shared link opens the map
    if (shared) openArea(shared.corners, shared.dates)
    else setError('This link is not complete. Ask for it again, or draw the area yourself.')
  }, [openArea])

  useEffect(() => {
    if (window.location.hash !== '#example') return
    let open = true
    loadExample()
      .then((found) => {
        if (!open) return
        openArea(found.corners, found.result)
        setExample(found)
        setResult(found.result)
      })
      .catch(() => open && setError('The example could not be loaded. Please try again.'))
    return () => {
      open = false
    }
  }, [openArea])

  function signInAndReturn() {
    if (result) sessionStorage.setItem(WAITING, JSON.stringify({ corners, before: result.before, after: result.after }))
    signIn().catch((problem: Error) => setError(problem.message))
  }

  async function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const text = String(new FormData(event.currentTarget).get('place')).trim()
    if (text.length < 2) return
    setFound([])
    setSearchNote('Searching...')
    try {
      const places = await searchPlaces(text)
      setSearchNote(places.length ? '' : 'No place found. Try another spelling.')
      if (places.length === 1) setPlace(places[0])
      else setFound(places)
    } catch {
      setSearchNote('The search did not work. Please try again in a minute.')
    }
  }

  function goTo(next: Place) {
    setPlace(next)
    setFound([])
  }

  // Choosing a tool starts a new area. Choosing it again while drawing cancels it.
  function chooseTool(next: Tool) {
    changeArea([])
    setDates(null)
    setTool(next === tool ? null : next)
  }

  const pictures = useMemo(() => {
    if (!result) return null
    const photo = view === 'before' ? result.photos.before : result.photos.after
    const shown = result.changes.filter((change) => view === 'changes' && !hidden.includes(change.id))
    const urls = [photo, ...shown.map((change) => result.fills[change.id])]
    return {
      bounds: result.bounds,
      urls: urls.filter((url) => url !== undefined),
      compare: view === 'compare' ? result.photos.before : undefined,
    }
  }, [result, view, hidden])

  const hasArea = corners.length > 0
  const isExample = result !== null && result === example?.result
  const help = isExample
    ? 'Example: Rushikonda, Visakhapatnam. Choose a tool to analyse your own area.'
    : result
    ? 'Choose a tool to analyse another area.'
    : hasArea
    ? 'Drag the area to move it. To draw it again, choose a tool.'
    : (TOOLS.find((item) => item.id === tool)?.help ?? 'Find your place, then choose how to draw.')

  return (
    <main>
      <MapView tool={tool} corners={corners} opened={opened} place={place} pictures={pictures} onArea={changeArea} />
      <section className="panel">
        <h1>
          <a href="#">TerraScope</a>
        </h1>
        <Account
          user={user}
          saved={saved}
          onOpen={(item) =>
            openArea(item.corners, {
              before: { start: item.before_start, end: item.before_end },
              after: { start: item.after_start, end: item.after_end },
            })
          }
        />
        <form className="search" onSubmit={search}>
          <input name="place" aria-label="Place" placeholder="Village, city or 17.70, 83.25" maxLength={100} />
          <button type="submit">Search</button>
        </form>
        {searchNote && <p role="status">{searchNote}</p>}
        {found.length > 0 && (
          <ul className="places">
            {found.map((item, index) => (
              <li key={index}>
                <button type="button" onClick={() => goTo(item)}>
                  {item.name}
                </button>
              </li>
            ))}
          </ul>
        )}
        <div className="tools">
          {TOOLS.map((item) => (
            <button key={item.id} type="button" aria-pressed={tool === item.id} onClick={() => chooseTool(item.id)}>
              {item.name}
            </button>
          ))}
        </div>
        <p>{help}</p>
        {size && (
          <p>
            <strong>{size.area_ha.toFixed(1)} hectares</strong>
            <br />
            {size.width_km.toFixed(1)} x {size.height_km.toFixed(1)} km
          </p>
        )}
        {size?.problem && <p className="error">{size.problem}</p>}
        {waking && <p role="status">The free server is waking up. This can take a minute, then it continues by itself.</p>}
        {error && <p className="error">{error}</p>}
        {size && !size.problem && (
          <Analysis key={corners.join()} corners={corners} dates={dates} onResult={setResult} />
        )}
        {hasArea && (
          <button className="quiet" type="button" onClick={() => changeArea([])}>
            Clear
          </button>
        )}
      </section>
      {result && (
        <Results
          key={result.id}
          corners={corners}
          result={result}
          history={isExample ? example.history : undefined}
          view={view}
          hidden={hidden}
          onView={setView}
          onHidden={setHidden}
        >
          <SavePlace
            user={user}
            corners={corners}
            areaHa={size?.area_ha ?? 0}
            result={result}
            onSaved={() => setSaved((count) => count + 1)}
            onSignIn={signInAndReturn}
          />
        </Results>
      )}
    </main>
  )
}
