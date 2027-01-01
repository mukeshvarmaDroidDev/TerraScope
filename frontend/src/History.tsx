import { useEffect, useRef, useState } from 'react'
import type { PointerEvent } from 'react'
import { startHistory, waitForJob } from './api'
import type { History as Data, Kind, Point } from './api'

const KINDS: { id: Kind; name: string; color: string; help: string }[] = [
  { id: 'vegetation_ha', name: 'Plants', color: '#5fae4a', help: 'Trees, bushes, grass and growing crops.' },
  { id: 'water_ha', name: 'Water', color: '#4fa3d9', help: 'Sea, rivers, lakes and tanks.' },
  { id: 'built_bare_ha', name: 'Other land', color: '#ef8a47', help: 'Buildings, roads, rock and bare soil together.' },
]
const WIDTH = 320
const HEIGHT = 130
const NAMES = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

const monthName = (month: string) => `${NAMES[Number(month.slice(5, 7)) - 1]} ${month.slice(0, 4)}`

// The January and February average of the first and the last year, so seasons do not disturb the comparison.
function sameSeason(data: Data, kind: Kind) {
  const years: Record<string, number[]> = {}
  for (const row of data.months) {
    const value = row[kind]
    if (value !== null && ['01', '02'].includes(row.month.slice(5, 7))) (years[row.month.slice(0, 4)] ??= []).push(value)
  }
  const found = Object.keys(years).sort()
  if (found.length < 2) return null
  const average = (year: string) => years[year].reduce((sum, value) => sum + value, 0) / years[year].length
  const [first, last] = [found[0], found[found.length - 1]]
  return { first, last, before: average(first), after: average(last) }
}

type Props = {
  corners: Point[]
  ready?: Data // the months of the example, which are already measured
}

export default function History({ corners, ready }: Props) {
  const [data, setData] = useState<Data | null>(ready ?? null)
  const [kind, setKind] = useState<Kind>('vegetation_ha')
  const [step, setStep] = useState('')
  const [error, setError] = useState('')
  const [chosen, setChosen] = useState<number | null>(null)
  const open = useRef(true)

  useEffect(() => {
    open.current = true
    return () => {
      open.current = false
    }
  }, [])

  async function run() {
    setError('')
    setStep('Starting')
    try {
      const id = await startHistory(corners)
      const found = await waitForJob<Data>(id, setStep, () => open.current)
      if (found) setData(found)
    } catch (problem) {
      if (open.current) setError((problem as Error).message)
    }
    if (open.current) setStep('')
  }

  if (!data) {
    return (
      <section className="history">
        <h2>Month by month</h2>
        <p>See when the land changed. This measures every month since 2019 and can take several minutes.</p>
        <button type="button" onClick={run} disabled={step !== ''}>
          {step ? 'Working...' : 'Show every month'}
        </button>
        {step && <p role="status">{step}</p>}
        {error && <p className="error">{error}</p>}
      </section>
    )
  }

  const { months } = data
  const { color, name, help } = KINDS.find((item) => item.id === kind)!
  const highest = Math.max(...months.map((row) => row[kind] ?? 0), 0.1)
  const x = (index: number) => (index / Math.max(months.length - 1, 1)) * WIDTH
  const y = (value: number) => HEIGHT - (value / highest) * (HEIGHT - 8)
  const years = months.flatMap((row, index) => (row.month.endsWith('-01') ? [{ year: row.month.slice(0, 4), index }] : []))
  const season = sameSeason(data, kind)

  // A month without a clear image is a gap, so the line starts again after it.
  const path = months
    .map((row, index) => {
      const value = row[kind]
      if (value === null) return ''
      const starts = index === 0 || months[index - 1][kind] === null
      return `${starts ? 'M' : 'L'}${x(index)} ${y(value)}`
    })
    .join('')

  function choose(event: PointerEvent<SVGSVGElement>) {
    const { left, width } = event.currentTarget.getBoundingClientRect()
    const index = Math.round(((event.clientX - left) / width) * (months.length - 1))
    setChosen(Math.min(months.length - 1, Math.max(0, index)))
  }

  const row = chosen === null ? null : months[chosen]
  const value = row?.[kind] ?? null

  return (
    <section className="history">
      <h2>Month by month</h2>
      <div className="tools">
        {KINDS.map((item) => (
          <button key={item.id} type="button" aria-pressed={kind === item.id} onClick={() => setKind(item.id)}>
            {item.name}
          </button>
        ))}
      </div>
      <p className="note">
        {row ? `${monthName(row.month)}: ${value === null ? 'no usable image' : `${value.toFixed(1)} ha`}` : help}
      </p>
      <svg
        viewBox={`-4 0 ${WIDTH + 8} ${HEIGHT + 20}`}
        role="img"
        aria-label={`${name} in hectares for every month since 2019`}
        onPointerMove={choose}
        onPointerLeave={() => setChosen(null)}
      >
        <line x1={0} x2={WIDTH} y1={HEIGHT} y2={HEIGHT} stroke="#3a4650" />
        {years.map((item) => (
          <text key={item.year} x={x(item.index)} y={HEIGHT + 15}>
            {item.year}
          </text>
        ))}
        <path d={path} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
        {chosen !== null && <line x1={x(chosen)} x2={x(chosen)} y1={0} y2={HEIGHT} stroke="#8b99a5" />}
        {chosen !== null && value !== null && <circle cx={x(chosen)} cy={y(value)} r={4} fill={color} />}
      </svg>
      {season && (
        <p>
          In January and February, {name.toLowerCase()} covered {season.before.toFixed(1)} ha in {season.first} and{' '}
          {season.after.toFixed(1)} ha in {season.last}.
        </p>
      )}
      <p className="note">Highest value: {highest.toFixed(1)} ha. Gaps are months without a usable image.</p>
    </section>
  )
}
