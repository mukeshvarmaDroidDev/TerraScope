import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, PointerEvent } from 'react'
import { Map } from 'maplibre-gl'
import type { Point } from './api'

type Props = {
  main: Map // the map below, which shows the later photo
  photo: string // the earlier photo
  bounds: [Point, Point]
  corners: Point[]
}

// A second map with the earlier photo lies on top. Only the part left of the line is visible.
export default function Compare({ main, photo, bounds, corners }: Props) {
  const frame = useRef<HTMLDivElement>(null)
  const box = useRef<HTMLDivElement>(null)
  const [line, setLine] = useState(() => {
    const [[south, west], [north, east]] = bounds
    const middle = main.project([(west + east) / 2, (south + north) / 2]).x
    return (middle / main.getContainer().clientWidth) * 100 // position in percent
  })

  useEffect(() => {
    const [[south, west], [north, east]] = bounds
    const position = () => ({ center: main.getCenter(), zoom: main.getZoom(), bearing: main.getBearing(), pitch: main.getPitch() })
    const below = ['satellite', 'roads', 'places'].filter((name) => main.getLayoutProperty(name, 'visibility') !== 'none')
    const top = new Map({
      container: box.current!,
      interactive: false,
      attributionControl: false,
      ...position(),
      style: {
        version: 8,
        projection: { type: 'globe' },
        sources: {
          ...Object.fromEntries(below.map((name) => [name, main.getStyle().sources[name]])),
          photo: { type: 'image', url: photo, coordinates: [[west, north], [east, north], [east, south], [west, south]] },
          area: { type: 'geojson', data: { type: 'LineString', coordinates: [...corners, corners[0]] } },
        },
        layers: [
          ...below.map((name) => ({ id: name, type: 'raster' as const, source: name })),
          { id: 'photo', type: 'raster', source: 'photo', paint: { 'raster-fade-duration': 0 } },
          { id: 'area', type: 'line', source: 'area', paint: { 'line-color': '#ffd24a', 'line-width': 3 } },
        ],
      },
    })
    const follow = () => top.jumpTo(position())
    main.on('move', follow)
    return () => {
      main.off('move', follow)
      top.remove()
    }
  }, [main, photo, bounds, corners])

  function move(percent: number) {
    setLine(Math.min(98, Math.max(2, percent)))
  }

  function drag(event: PointerEvent<HTMLDivElement>) {
    if (!event.currentTarget.hasPointerCapture(event.pointerId)) return
    const { left, width } = frame.current!.getBoundingClientRect()
    move(((event.clientX - left) / width) * 100)
  }

  function press(event: KeyboardEvent) {
    if (event.key === 'ArrowLeft') move(line - 2)
    if (event.key === 'ArrowRight') move(line + 2)
  }

  return (
    <div ref={frame} className="compare">
      <div className="compare-photo" style={{ clipPath: `inset(0 ${100 - line}% 0 0)` }}>
        <div ref={box} className="map" />
      </div>
      <div
        className="compare-line"
        style={{ left: `${line}%` }}
        role="slider"
        tabIndex={0}
        aria-label="Compare before and after"
        aria-valuemin={2}
        aria-valuemax={98}
        aria-valuenow={Math.round(line)}
        onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
        onPointerMove={drag}
        onKeyDown={press}
      >
        <span>Before</span>
        <span>After</span>
      </div>
    </div>
  )
}