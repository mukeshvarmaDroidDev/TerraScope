export type Point = [number, number]

// The free server sleeps when nobody visits. Until it is awake, its address answers 502, 503 or with a web page.
const PATIENCE = 120_000 // milliseconds
let tellWaking = (_waking: boolean) => {}

export function onWaking(listener: (waking: boolean) => void): void {
    tellWaking = listener
}

async function ask(address: string, options?: RequestInit): Promise<Response> {
    const started = Date.now()
    let lost = 0
    for (;;) {
        let answer: Response
        try {
            answer = await fetch(address, options)
        } catch {
            // A short break in the connection must not stop a long analysis. Only questions are repeated, not orders.
            if (options || ++lost > 5) throw new Error('There is no connection. Check your internet and try again.')
            await new Promise((ready) => setTimeout(ready, 3000))
            continue
        }
        // Our own API always answers with JSON, also when it reports a problem.
        const type = answer.headers.get('content-type') ?? ''
        const asleep = type.startsWith('text/html') || ([502, 503].includes(answer.status) && !type.includes('json'))
        const late = Date.now() - started > PATIENCE
        tellWaking(asleep && !late)
        if (!asleep) return answer
        if (late) throw new Error('The server did not wake up. Please try again in a few minutes.')
        await new Promise((ready) => setTimeout(ready, 3000))
    }
}

// Called on the home page, so the server is often awake before the visitor opens the map.
export function wakeServer(): void {
    fetch('/api/health').catch(() => undefined)
}

export type AreaSize = {
    area_ha: number
    width_km: number
    height_km: number
    pixel_size_m: number
    problem: string | null
}

// Two decimals for small numbers, so a small area does not show 0.0.
export function short(value: number): string {
  return value.toFixed(value > 0 && value < 1 ? 2 : 1)
}

export async function measureArea(corners: Point[]): Promise<AreaSize> {
    const ring = [...corners, corners[0]]
    const answer = await ask('/api/areas/measure', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ type: 'Polygon', coordinates: [ring] }),
    })
    if (!answer.ok) throw new Error(`The API answered ${answer.status}`)
    return answer.json()
}

export type Place = {
    name: string
    bounds: [Point, Point] // south-west and north-east, latitude first
}

// The free OpenStreetMap search. Its rules: only when somebody presses Search, never while typing, and keep the answers.
const SEARCH = 'https://nominatim.openstreetmap.org/search?format=jsonv2&limit=5&q='
const searched = new Map<string, Place[]>()

// Finds places by name, or reads coordinates such as 17.70, 83.25.
export async function searchPlaces(text: string): Promise<Place[]> {
    const numbers = text.match(/^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$/)
    if (numbers) {
        const [lat, lon] = [Number(numbers[1]), Number(numbers[2])]
        if (Math.abs(lat) > 85 || Math.abs(lon) > 180) return []
        return [{ name: text, bounds: [[lat - 0.05, lon - 0.05], [lat + 0.05, lon + 0.05]] }]
    }
    const known = searched.get(text.toLowerCase())
    if (known) return known
    const answer = await fetch(SEARCH + encodeURIComponent(text))
    if (!answer.ok) throw new Error(`The search answered ${answer.status}`)
    const found: { display_name: string; boundingbox: string[] }[] = await answer.json()
    const places = found.map((item): Place => {
        const [south, north, west, east] = item.boundingbox.map(Number)
        return { name: item.display_name, bounds: [[south, west], [north, east]] }
    })
    searched.set(text.toLowerCase(), places)
    return places
}

export type Period = { start: string; end: string }
export type Dates = { before: Period; after: Period }
export type Periods = { before: Period; after: Period; first: string } // first: the oldest day with images

export type Result = {
    id: string
    before: Period
    after: Period
    changes: { id: number; name: string; color: string; area_ha: number; percent: number }[]
    total_ha: number
    bounds: [Point, Point] // south-west and north-east, latitude first
    photos: { before?: string; after?: string }
    fills: Record<string, string>
    images_used: { before: string[]; after: string[] }
    warnings: string[]
    limitations: string[]
}

export type Kind = 'vegetation_ha' | 'water_ha' | 'built_bare_ha'
export type History = { source: string; months: ({ month: string } & Record<Kind, number | null>)[] }

export type Example = { corners: Point[]; result: Result; history: History }

type Job<T> = { status: 'running' | 'done' | 'failed'; step: string; error: string | null; result: T | null }

async function read<T>(answer: Response): Promise<T> {
    if (answer.ok) return answer.json()
    const body = await answer.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'The server did not accept this. Please try again.')
}

export async function suggestedPeriods(): Promise<Periods> {
    return read(await ask('/api/periods'))
}

// A finished analysis of Rushikonda that is part of the website, so visitors do not have to wait.
export async function loadExample(): Promise<Example> {
    return read(await fetch('/example/result.json'))
}

// A link that opens the same area and dates on another computer. Five decimals are about one metre.
export function areaLink(corners: Point[], { before, after }: Dates): string {
    const area = corners.map((corner) => corner.map((value) => Number(value.toFixed(5))).join(',')).join(';')
    const dates = `&before=${before.start},${before.end}&after=${after.start},${after.end}`
    return `${window.location.origin}/#map?area=${area}${dates}`
}

// Reads such a link. Returns null when a part is missing or wrong.
export function readAreaLink(hash: string): { corners: Point[]; dates: Dates } | null {
    const parts = new URLSearchParams(hash.slice(hash.indexOf('?') + 1))
    const corners = (parts.get('area') ?? '').split(';').map((corner) => corner.split(',').map(Number) as Point)
    const good = ([lon, lat]: Point) => Math.abs(lon) <= 180 && Math.abs(lat) <= 85
    const [before, after] = ['before', 'after'].map((when) => (parts.get(when) ?? '').split(','))
    const days = [...before, ...after]
    if (corners.length < 3 || !corners.every((corner) => corner.length === 2 && good(corner))) return null
    if (days.length !== 4 || !days.every((day) => /^\d{4}-\d\d-\d\d$/.test(day))) return null
    return { corners, dates: { before: { start: days[0], end: days[1] }, after: { start: days[2], end: days[3] } } }
}

export async function startAnalysis(corners: Point[], periods: Periods): Promise<string> {
    const answer = await ask('/api/analyses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
            area: { type: 'Polygon', coordinates: [[...corners, corners[0]]] },
            before: periods.before,
            after: periods.after,
        }),
    })
    return (await read<{ id: string }>(answer)).id
}

export async function startHistory(corners: Point[]): Promise<string> {
    const answer = await ask('/api/histories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ area: { type: 'Polygon', coordinates: [[...corners, corners[0]]] } }),
    })
    return (await read<{ id: string }>(answer)).id
}

// Ask every second until the work is finished. Returns null when nobody is waiting any more.
export async function waitForJob<T>(id: string, onStep: (step: string) => void, open: () => boolean): Promise<T | null> {
    while (open()) {
        const job = await read<Job<T>>(await ask(`/api/jobs/${id}`))
        if (!open()) return null
        if (job.status === 'done') return job.result
        if (job.status === 'failed') throw new Error(job.error ?? 'The work stopped.')
        onStep(job.step)
        await new Promise((ready) => setTimeout(ready, 1000))
    }
    return null
}

export async function downloadReport(id: string): Promise<void> {
    const answer = await ask(id === 'example' ? '/example/terrascope_report.pdf' : `/api/analyses/${id}/report`)
    if (!answer.ok) await read(answer) // explains the problem
    const address = URL.createObjectURL(await answer.blob())
    const link = document.createElement('a')
    link.href = address
    link.download = 'terrascope_report.pdf'
    link.click()
    setTimeout(() => URL.revokeObjectURL(address), 10_000)
}
