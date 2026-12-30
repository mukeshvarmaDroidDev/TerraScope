import { useCallback, useMemo, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { measureArea, searchPlaces } from './api'
import type { AreaSize, Place, Point, Result } from './api'
import Analysis, { Results } from './Analysis'
import type { View } from './Analysis'
import MapView from './MapView'
import type { Tool } from './MapView'
import './App.css'

const TOOLS: { id: Tool; name: string; help: string }[] = [
  { id: 'rectangle', name: 'Rectangle', help: 'Press on the map, drag across your area and let go.' },
  { id: 'freehand', name: 'Free shape', help: 'Press on the map, draw around your area and let go.' },
]

export default function App() {
  const [place, setPlace] = useState<Place | null>(null)
  const [found, setFound] = useState<Place[]>([])
  const [searchNote, setSearchNote] = useState('')
  const [tool, setTool] = useState<Tool | null>(null)
  const [corners, setCorners] = useState<Point[]>([])
  const [size, setSize] = useState<AreaSize | null>(null)
  const [error, setError] = useState('')
  const [result, setResult] = useState<Result | null>(null)
  const [view, setView] = useState<View>('changes')
  const [hidden, setHidden] = useState<number[]>([])
  const newest = useRef(0) // counts the changes, so a late answer for an old shape is ignored

  const changeArea = useCallback(async (next: Point[]) => {
    const change = ++newest.current
    setTool(null)
    setCorners(next)
    setSize(null)
    setResult(null)
    setView('changes')
    setHidden([])
    setError('')
    if (next.length < 3) return
    try {
      const answer = await measureArea(next)
      if (change === newest.current) setSize(answer)
    } catch {
      if (change === newest.current) setError('The area could not be measured. Is the API running?')
    }
  }, [])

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
      setSearchNote('The search did not work. Is the API running?')
    }
  }

  function goTo(next: Place) {
    setPlace(next)
    setFound([])
  }

  // Choosing a tool starts a new area. Choosing it again while drawing cancels it.
  function chooseTool(next: Tool) {
    changeArea([])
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
  const help = result
    ? 'Choose a tool to analyse another area.'
    : hasArea
    ? 'Drag the area to move it. To draw it again, choose a tool.'
    : (TOOLS.find((item) => item.id === tool)?.help ?? 'Find your place, then choose how to draw.')

  return (
    <main>
      <MapView tool={tool} corners={corners} place={place} pictures={pictures} onArea={changeArea} />
      <section className="panel">
        <h1>TerraScope</h1>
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
        {error && <p className="error">{error}</p>}
        {size && !size.problem && (
          <Analysis key={corners.join()} corners={corners} onResult={setResult} />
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
          view={view}
          hidden={hidden}
          onView={setView}
          onHidden={setHidden}
        />
      )}
    </main>
  )
}
