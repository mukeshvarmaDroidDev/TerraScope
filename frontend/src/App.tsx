import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { loadExample, measureArea, onWaking, readAreaLink, searchPlaces, short } from './api'
import type { AreaSize, Dates, Example, Place, Point, Result } from './api'
import Analysis, { CROPS, Results } from './Analysis'
import type { View } from './Analysis'
import Account, { SavePlace } from './Account'
import { signIn, useUser } from './database'
import { Bar } from './Home'
import MapView from './MapView'
import type { Tool } from './MapView'
import './App.css'

const TOOLS: { id: Tool; name: string; icon: string; help: string }[] = [
  {
    id: 'freehand',
    name: 'Free shape',
    icon: 'M4 15c0-5 4-9 8-9s8 2 8 6-4 4-7 4-3 4-6 3-3-2-3-4z',
    help: 'Press on the map, draw around your area and let go.',
  },
  { id: 'rectangle', name: 'Rectangle', icon: 'M4 6h16v12H4z', help: 'Press on the map, drag across your area and let go.' },
]
const SEARCH = 'M10.5 4a6.5 6.5 0 1 0 0 13 6.5 6.5 0 0 0 0-13zM15.5 15.5 21 21'
const TAG = 'M4 6V4h16v2M12 4v16M9 20h6'
const BIN = 'M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5'

function Icon({ path }: { path: string }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={path} />
    </svg>
  )
}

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
  const [labels, setLabels] = useState(true)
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
    // The changes lie on the sharp map. A Sentinel-2 photo has 10 m squares and would hide the buildings below it.
    const shown = result.changes.filter((change) => !hidden.includes(change.id))
    const urls =
      view === 'changes'
        ? shown.map((change) => result.fills[change.id])
        : [view === 'before' ? result.photos.before : result.photos.after]
    return {
      bounds: result.bounds,
      urls: urls.filter((url) => url !== undefined),
      opacity: view === 'changes' ? 0.6 : 1,
      compare: view === 'compare' ? result.photos.before : undefined,
    }
  }, [result, view, hidden])

  const hasArea = corners.length > 0
  const tooLarge = size && size.pixel_size_m > 100 ? 'This area is too large for a useful result. Zoom in and draw a smaller one.' : ''
  const problem = size?.problem || tooLarge
  const isExample = result !== null && result === example?.result
  const help = isExample
    ? 'Example: Rushikonda, Visakhapatnam. Choose a tool to analyse your own area.'
    : result
    ? 'Choose a tool to analyse another area.'
    : hasArea
    ? 'Drag the area to move it. To draw it again, choose a tool.'
    : (TOOLS.find((item) => item.id === tool)?.help ?? 'Search for a place, then draw around your area.')

  return (
    <main>
      <Bar page={window.location.hash === '#example' ? 'example' : 'map'}>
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
      </Bar>
      <MapView
        tool={tool}
        corners={corners}
        opened={opened}
        place={place}
        labels={labels}
        pictures={pictures}
        onArea={changeArea}
      />
      <form className="find" onSubmit={search}>
        <input name="place" aria-label="Place" placeholder="Search a place, or 17.70, 83.25" maxLength={100} />
        <button type="submit" aria-label="Search">
          <Icon path={SEARCH} />
        </button>
        {searchNote && <p role="status">{searchNote}</p>}
        {found.length > 0 && (
          <ul>
            {found.map((item, index) => (
              <li key={index}>
                <button type="button" onClick={() => goTo(item)}>
                  {item.name}
                </button>
              </li>
            ))}
          </ul>
        )}
      </form>
      <div className="toolbar">
        {TOOLS.map((item) => (
          <button
            key={item.id}
            type="button"
            title={item.name}
            aria-label={item.name}
            aria-pressed={tool === item.id}
            onClick={() => chooseTool(item.id)}
          >
            <Icon path={item.icon} />
          </button>
        ))}
        <button type="button" title="Place names" aria-label="Place names" aria-pressed={labels} onClick={() => setLabels(!labels)}>
          <Icon path={TAG} />
        </button>
        <button type="button" title="Clear" aria-label="Clear" disabled={!hasArea} onClick={() => changeArea([])}>
          <Icon path={BIN} />
        </button>
      </div>
      <p className="hint">{help}</p>
      <section className="dock" aria-label="Your area">
        <div className="size">
          <strong>{size ? `${short(size.area_ha)} hectares` : hasArea ? 'Measuring...' : 'No area yet'}</strong>
          <span>{size ? `${short(size.width_km)} x ${short(size.height_km)} km` : hasArea ? '' : 'Draw one on the map'}</span>
        </div>
        {!hasArea && (
          <div className="start">
            {TOOLS.map((item) => (
              <button key={item.id} type="button" onClick={() => chooseTool(item.id)}>
                <Icon path={item.icon} />
                Draw a {item.name.toLowerCase()}
              </button>
            ))}
          </div>
        )}
        {size && !problem && <Analysis key={corners.join()} corners={corners} dates={dates} onResult={setResult} />}
        {problem && <p className="error">{problem}</p>}
        {size && !problem && size.pixel_size_m > 30 && (
          <p>Large area: small changes are missed, because each square is {Math.round(size.pixel_size_m)} metres wide.</p>
        )}
        {size && !problem && size.area_ha < 5 && (
          <p>Small area: the satellite sees squares of 10 x 10 metres, so one building is only a few squares.</p>
        )}
        {error && <p className="error">{error}</p>}
        {waking && <p role="status">The free server is waking up. This can take a minute, then it continues by itself.</p>}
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
