/* oxlint-disable react/only-export-components -- this file starts the website, it is not a component file */
import { StrictMode, Suspense, lazy, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import Home from './Home'

// The map is large, so it loads only when somebody opens it.
const App = lazy(() => import('./App'))

// The map is at /#map. /#example opens it with a finished result, and /#map?area=... with a shared area. A visitor who comes back from the Google login belongs there too.
const { search } = window.location
if (/[?&](code|error)=/.test(search)) window.history.replaceState(null, '', `/${search}#map`)
const mapPage = () => (/^#(map|example)\b/.test(window.location.hash) ? window.location.hash : '')

function Website() {
  const [map, setMap] = useState(mapPage)

  useEffect(() => {
    const follow = () => {
      setMap(mapPage())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', follow)
    return () => window.removeEventListener('hashchange', follow)
  }, [])

  if (!map) return <Home onOpen={(page) => (window.location.hash = page)} />
  return (
    <Suspense fallback={<p className="loading">Loading the map...</p>}>
      <App key={map} />
    </Suspense>
  )
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <Website />
  </StrictMode>,
)
