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

type Job<T> = { status: 'running' | 'done' | 'failed'; step: string; error: string | null; result: T | null }

async function read<T>(answer: Response): Promise<T> {
    if (answer.ok) return answer.json()
    const body = await answer.json().catch(() => null)
    throw new Error(typeof body?.detail === 'string' ? body.detail : 'The API did not accept this. Is it running?')
}

export async function suggestedPeriods(): Promise<Periods> {
    return read(await fetch('/api/periods'))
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

export async function startHistory(corners: Point[]): Promise<string> {
    const answer = await fetch('/api/histories', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ area: { type: 'Polygon', coordinates: [[...corners, corners[0]]] } }),
    })
    return (await read<{ id: string }>(answer)).id
}

// Ask every second until the work is finished. Returns null when nobody is waiting any more.
export async function waitForJob<T>(id: string, onStep: (step: string) => void, open: () => boolean): Promise<T | null> {
    while (open()) {
        const job = await read<Job<T>>(await fetch(`/api/jobs/${id}`))
        if (!open()) return null
        if (job.status === 'done') return job.result
        if (job.status === 'failed') throw new Error(job.error ?? 'The work stopped.')
        onStep(job.step)
        await new Promise((ready) => setTimeout(ready, 1000))
    }
    return null
}

export async function downloadReport(id: string): Promise<void> {
    const answer = await fetch(`/api/analyses/${id}/report`)
    if (!answer.ok) await read(answer) // explains the problem
    const address = URL.createObjectURL(await answer.blob())
    const link = document.createElement('a')
    link.href = address
    link.download = 'terrascope_report.pdf'
    link.click()
    setTimeout(() => URL.revokeObjectURL(address), 10_000)
}
