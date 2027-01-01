import { useEffect, useState } from 'react'
import { wakeServer } from './api'
import './Home.css'

const STEPS = [
  { name: 'Find a place', text: 'Search for a village, a city or coordinates, then draw around the land you care about.' },
  { name: 'Choose two dates', text: 'Pick any two periods since 2017. The clearest satellite images are found for you.' },
  { name: 'See what changed', text: 'Lost plants, new buildings and water appear on the map, each with its size in hectares. Crops are shown apart.' },
]

const FEATURES = [
  { name: 'Before and after', text: 'Drag a line across the map to compare the two images.' },
  { name: 'Month by month', text: 'A chart since 2019 shows when a change happened.' },
  { name: 'PDF report', text: 'Download the map, the numbers and the image dates.' },
  { name: 'Saved places', text: 'Log in to keep your places and check them again later.' },
]

export default function Home({ onOpen }: { onOpen: (page: 'map' | 'example') => void }) {
  const [line, setLine] = useState(50) // the part of the earlier image that is visible, in percent

  useEffect(wakeServer, [])

  return (
    <div className="home">
      <header>
        <div className="intro">
          <p className="name">TerraScope</p>
          <h1>See how any piece of land has changed</h1>
          <p>
            Draw an area on the map. TerraScope compares free satellite images from two dates and shows what changed, where,
            and how much.
          </p>
          <div className="actions">
            <button type="button" onClick={() => onOpen('map')}>
              Open the map
            </button>
            <button className="second" type="button" onClick={() => onOpen('example')}>
              See an example
            </button>
          </div>
          <p className="small">Free to use. No account needed.</p>
        </div>
        <figure>
          <div className="example">
            <img src="/example_after.webp" alt="The coast near Rushikonda in 2026, with a cleared hill and new buildings" />
            <img
              src="/example_before.webp"
              alt="The same coast in 2019, with a green hill"
              style={{ clipPath: `inset(0 ${100 - line}% 0 0)` }}
            />
            <span className="year">2019</span>
            <span className="year later">2026</span>
            <i style={{ left: `${line}%` }} />
            <input
              type="range"
              min={0}
              max={100}
              value={line}
              aria-label="Compare 2019 and 2026"
              onChange={(event) => setLine(Number(event.target.value))}
            />
          </div>
          <figcaption>Rushikonda, Visakhapatnam. Drag the line to compare November and December of both years.</figcaption>
        </figure>
      </header>

      <section>
        <h2>How it works</h2>
        <ol>
          {STEPS.map((step) => (
            <li key={step.name}>
              <h3>{step.name}</h3>
              <p>{step.text}</p>
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h2>What you get</h2>
        <dl>
          {FEATURES.map((feature) => (
            <div key={feature.name}>
              <dt>{feature.name}</dt>
              <dd>{feature.text}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section>
        <h2>What it cannot do</h2>
        <p>
          The satellite sees squares of 10 x 10 metres, so a single house or tree is too small. Clouds can hide a month, and
          crops can look like land change when the two dates are in different seasons. The accuracy has not been measured
          yet, so treat every result as an estimate and check it before a legal or money decision.
        </p>
        <button type="button" onClick={() => onOpen('map')}>
          Open the map
        </button>
      </section>

      <footer>
        <p>
          Contains modified Copernicus Sentinel data (2019, 2026). Built by Mukesh Varma, Vegi Thanush, Kotyada Akhil and
          Konathala Hari Preeth. <a href="https://github.com/mukeshvarmaDroidDev/TerraScope">Code on GitHub</a>
        </p>
      </footer>
    </div>
  )
}