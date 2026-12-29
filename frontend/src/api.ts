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
