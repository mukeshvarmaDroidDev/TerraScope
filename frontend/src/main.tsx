/* oxlint-disable react/only-export-components -- this file starts the website, it is not a component file */
import { StrictMode, Suspense, lazy, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import Home from './Home'

// The map is large, so it loads only when somebody opens it.
const App = lazy(() => import('./App'))

// The map is at /#map. A visitor who comes back from the Google login belongs there too.
const { search } = window.location
if (/[?&](code|error)=/.test(search)) window.history.replaceState(null, '', `/${search}#map`)
const isMap = () => window.location.hash === '#map'

function Website() {
  const [map, setMap] = useState(isMap)

  useEffect(() => {
    const follow = () => {
      setMap(isMap())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])

  if (!map) return <Home onOpen={() => (window.location.hash = 'map')} />
  return (
    <Suspense fallback={<p className="loading">Loading the map...</p>}>
      <App />
    </Suspense>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Website />
  </StrictMode>,
)
