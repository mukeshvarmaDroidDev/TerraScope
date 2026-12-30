export type Point = [number, number]

export type AreaSize = {
    area_ha: number
    width_km: number
    height_km: number
    pixel_size_m: number
    problem: string | null
}

export async function measureArea(corners: Point[]): Promise<AreaSize> {
    const ring = [...corners, corners[0]]
    const answer = await fetch('/api/areas/measure', {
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

export async function searchPlaces(text: string): Promise<Place[]> {
    const answer = await fetch(`/api/places?q=${encodeURIComponent(text)}`)
    if (!answer.ok) throw new Error(`The API answered ${answer.status}`)
    return answer.json()
}

export type Period = { start: string; end: string }
export type Periods = { before: Period; after: Period; first: string } // first: the oldest day with images

export type Result = {
    changes: { id: number; name: string; color: string; area_ha: number; percent: number }[]
    total_ha: number
    bounds: [Point, Point] // south-west and north-east, latitude first
    photos: { before?: string; after?: string }
    fills: Record<string, string>
    images_used: { before: string[]; after: string[] }
    warnings: string[]
    limitations: string[]
}

export type Job = { status: 'running' | 'done' | 'failed'; step: string; error: string | null; result: Result | null }

async function read<T>(answer: Response): Promise<T> {
    if (answer.ok) return answer.json()
    const body = await answer.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'The API did not accept this. Is it running?')
}

export async function suggestedPeriods(): Promise<Periods> {
    return read(await fetch('/api/analyses/periods'))
}

export async function startAnalysis(corners: Point[], periods: Periods): Promise<string> {
    const answer = await fetch('/api/analyses', {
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

export async function readAnalysis(id: string): Promise<Job> {
    return read(await fetch(`/api/analyses/${id}`))
}
