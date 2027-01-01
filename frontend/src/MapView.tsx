import { useEffect, useRef, useState } from 'react'
import { Map, NavigationControl, setWorkerUrl } from 'maplibre-gl'
import type { StyleSpecification } from 'maplibre-gl'
import {
  TerraDraw,
  TerraDrawFreehandMode,
  TerraDrawRectangleMode,
  TerraDrawSelectMode,
} from 'terra-draw'
import { TerraDrawMapLibreGLAdapter } from 'terra-draw-maplibre-gl-adapter'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { Place, Point } from './api'
import Compare from './Compare'

export type Pictures = {
  urls: string[]
  bounds: [Point, Point]
  compare?: string // the earlier photo, when both photos are compared
}

setWorkerUrl(workerUrl) // the map prepares its shapes in a background worker

const YELLOW = '#ffd24a'
const DARK = '#10161c'

const STYLE: StyleSpecification = {
  version: 8,
  sources: {
    satellite: {
      type: 'raster',
      tiles: ['https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}'],
      tileSize: 256,
      maxzoom: 18,
      attribution: 'Esri, Maxar, Earthstar Geographics. Place search © OpenStreetMap contributors',
    },
  },
  layers: [{ id: 'satellite', type: 'raster', source: 'satellite' }],
}

export type Tool = 'rectangle' | 'freehand'

type Props = {
  tool: Tool | null // the drawing tool in use, or null when only moving the map
  corners: Point[] // the finished area, or nothing
  opened: Point[] | null // an area to show that was not drawn here, such as a saved place
  place: Place | null // the map moves here when it changes
  pictures: Pictures | null // satellite photos and changes to lay over the map
  onArea: (corners: Point[]) => void
}

// Where the lines a-b and c-d cross, or null when they do not.
function crossing(a: Point, b: Point, c: Point, d: Point): Point | null {
  const across = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
  if (across === 0) return null
  const first = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / across
  const second = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / across
  if (first <= 0 || first >= 1 || second <= 0 || second >= 1) return null
  const point = [a[0] + first * (b[0] - a[0]), a[1] + first * (b[1] - a[1])]
  return point.map((value) => Number(value.toFixed(7))) as Point // the drawing tools refuse longer numbers
}

function surface(corners: Point[]) {
  const sum = corners.reduce((total, [x, y], i) => {
    const [nextX, nextY] = corners[(i + 1) % corners.length]
    return total + x * nextY - nextX * y
  }, 0)
  return Math.abs(sum) / 2
}

// A hand-drawn line often crosses itself near the end. Keep the big loop and drop the loose end.
function mainLoop(corners: Point[]): Point[] {
  for (let i = 0; i < corners.length; i++) {
    for (let j = i + 2; j < corners.length; j++) {
      const cross = crossing(corners[i], corners[i + 1], corners[j], corners[(j + 1) % corners.length])
      if (!cross) continue
      const inside = [cross, ...corners.slice(i + 1, j + 1)]
      const outside = [...corners.slice(0, i + 1), cross, ...corners.slice(j + 1)]
      return mainLoop(surface(inside) > surface(outside) ? inside : outside)
    }
  }
  return corners
}

// The drawing tools. Only one area can exist.
function createDrawing(map: Map) {
  const shape = { fillColor: YELLOW, fillOpacity: 0.2, outlineColor: YELLOW, outlineWidth: 3 } as const
  return new TerraDraw({
    adapter: new TerraDrawMapLibreGLAdapter({ map }),
    modes: [
      new TerraDrawRectangleMode({ styles: shape, drawInteraction: 'click-move-or-drag' }),
      new TerraDrawFreehandMode({
        styles: { ...shape, closingPointOpacity: 0, closingPointOutlineOpacity: 0 },
        drawInteraction: 'click-drag',
        minDistance: 6,
        preventPointsNearClose: false,
      }),
      new TerraDrawSelectMode({
        allowManualDeselection: false,
        keyEvents: null,
        styles: {
          selectedPolygonColor: YELLOW,
          selectedPolygonFillOpacity: 0.2,
          selectedPolygonOutlineColor: YELLOW,
          selectedPolygonOutlineWidth: 3,
          selectionPointColor: YELLOW,
          selectionPointOutlineColor: DARK,
          selectionPointWidth: 7,
        },
        flags: {
          rectangle: { feature: { draggable: true, coordinates: { resizable: 'opposite' } } },
          freehand: { feature: { draggable: true } },
        },
      }),
    ],
  })
}

export default function MapView({ tool, corners, opened, place, pictures, onArea }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const view = useRef<Map | null>(null)
  const [drawing, setDrawing] = useState<TerraDraw | null>(null)
  const [ready, setReady] = useState<Map | null>(null)
  const hasArea = corners.length > 0
  const bounds = pictures?.bounds

  // Create the map once, and remove it when the page closes.
  useEffect(() => {
    const map = new Map({ container: box.current!, style: STYLE, center: [83.37, 17.79], zoom: 12 })
    view.current = map
    map.addControl(new NavigationControl(), 'bottom-right')
    let created: TerraDraw | null = null
    map.once('style.load', () => {
      created = createDrawing(map)
      created.start()
      setDrawing(created)
      setReady(map)
    })
    return () => {
      created?.stop()
      view.current = null
      map.remove()
    }
  }, [])

  // Move to the place that was searched for.
  useEffect(() => {
    if (!place) return
    const [[south, west], [north, east]] = place.bounds
    view.current?.fitBounds([west, south, east, north], { padding: 40, maxZoom: 15 })
  }, [place])

  // Start the chosen tool on an empty map, or go back to moving the map.
  useEffect(() => {
    if (!drawing || (!tool && hasArea)) return
    drawing.setMode(tool ?? 'static')
    drawing.clear()
  }, [drawing, tool, hasArea])

  // Put a saved area on the map and move there.
  useEffect(() => {
    if (!drawing || !opened) return
    drawing.clear()
    const [added] = drawing.addFeatures([
      {
        type: 'Feature',
        geometry: { type: 'Polygon', coordinates: [[...opened, opened[0]]] },
        properties: { mode: 'freehand' },
      },
    ])
    if (added.id === undefined || !added.valid) return
    drawing.setMode('select')
    drawing.selectFeature(added.id)
    const lons = opened.map(([lon]) => lon)
    const lats = opened.map(([, lat]) => lat)
    view.current?.fitBounds([Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)], { padding: 60 })
  }, [drawing, opened])

  // A result belongs to this exact area, so lock the area and bring it into view between the panels.
  useEffect(() => {
    if (!drawing || !bounds) return
    const [[south, west], [north, east]] = bounds
    drawing.setMode('static')
    const side = window.innerWidth > 1000 ? 400 : 20
    view.current?.fitBounds([west, south, east, north], { padding: { top: 40, bottom: 40, left: side, right: side } })
    return () => {
      const shape = drawing.enabled ? drawing.getSnapshot()[0] : undefined
      if (!shape?.id) return
      drawing.setMode('select')
      drawing.selectFeature(shape.id)
    }
  }, [drawing, bounds])

  // Lay the pictures over the map, below the yellow line. The first one is at the bottom.
  useEffect(() => {
    const map = view.current
    if (!drawing || !map || !pictures) return
    const [[south, west], [north, east]] = pictures.bounds
    const line = map.getStyle().layers.find((layer) => layer.id.endsWith('polygon-outline'))?.id
    const names = pictures.urls.map((url, index) => {
      const name = `picture-${index}`
      map.addSource(name, {
        type: 'image',
        url,
        coordinates: [[west, north], [east, north], [east, south], [west, south]],
      })
      map.addLayer({ id: name, type: 'raster', source: name, paint: { 'raster-fade-duration': 0 } }, line)
      return name
    })
    return () => {
      if (view.current !== map) return // the whole map is already gone
      for (const name of names) {
        map.removeLayer(name)
        map.removeSource(name)
      }
    }
  }, [drawing, pictures])

  // When a shape is finished or adjusted, send its corners to the page.
  useEffect(() => {
    if (!drawing) return
    const finished = (id: string | number, { action }: { action: string }) => {
      const shape = drawing.getSnapshotFeature(id)
      if (shape?.geometry.type !== 'Polygon') return
      let corners = shape.geometry.coordinates[0].slice(0, -1) as Point[]
      if (action === 'draw') {
        corners = mainLoop(corners)
        drawing.setMode('select')
        drawing.updateFeatureGeometry(id, { type: 'Polygon', coordinates: [[...corners, corners[0]]] })
        drawing.selectFeature(id)
      }
      onArea(corners)
    }
    drawing.on('finish', finished)
    return () => drawing.off('finish', finished)
  }, [drawing, onArea])

  return (
    <div className="stage">
      <div ref={box} className="map" />
      {ready && pictures?.compare && (
        <Compare main={ready} photo={pictures.compare} bounds={pictures.bounds} corners={corners} />
      )}
    </div>
  )
}
