import { useEffect, useState } from 'react'
import type { FormEvent, MouseEvent } from 'react'
import type { User } from '@supabase/supabase-js'
import { deletePlace, listPlaces, savePlace, signIn, signOut, supabase } from './database'
import type { SavedPlace } from './database'
import { short } from './api'
import type { Point, Result } from './api'

type Props = {
  user: User | null
  saved: number // goes up after a place was saved, so the list loads again
  onOpen: (place: SavedPlace) => void
}

// The sign-in button for guests, and the list of saved places for users.
export default function Account({ user, saved, onOpen }: Props) {
  const [places, setPlaces] = useState<SavedPlace[]>([])
  const [error, setError] = useState('')
  const userId = user?.id

  useEffect(() => {
    if (!userId) return
    let open = true
    listPlaces()
      .then((found) => open && setPlaces(found))
      .catch((problem: Error) => open && setError(problem.message))
    return () => {
      open = false
      setPlaces([])
      setError('')
    }
  }, [userId, saved])

  function open(event: MouseEvent<HTMLButtonElement>, place: SavedPlace) {
    event.currentTarget.closest('details')!.open = false
    onOpen(place)
  }

  async function remove(place: SavedPlace) {
    if (!window.confirm(`Delete "${place.name}"?`)) return
    try {
      await deletePlace(place.id)
      setPlaces((old) => old.filter((item) => item.id !== place.id))
    } catch (problem) {
      setError((problem as Error).message)
    }
  }

  if (!supabase) return null
  if (!user) {
    return (
      <div className="account">
        <button type="button" title="Log in with Google" onClick={() => signIn().catch((problem: Error) => setError(problem.message))}>
          Log in
        </button>
        {error && <p className="error">{error}</p>}
      </div>
    )
  }

  return (
    <details className="account">
      <summary>{user.user_metadata.full_name ?? user.email}</summary>
      <div>
        <h2>My places ({places.length})</h2>
        {error && <p className="error">{error}</p>}
        {places.length === 0 && <p className="note">Run an analysis, then save the place to see it here.</p>}
        <ul>
          {places.map((place) => (
            <li key={place.id}>
              <button className="link" type="button" onClick={(event) => open(event, place)}>
                {place.name}
              </button>
              <button className="link" type="button" aria-label={`Delete ${place.name}`} onClick={() => remove(place)}>
                Delete
              </button>
              <span className="note">
                {short(place.changed_ha)} of {short(place.area_ha)} ha changed, {place.before_start.slice(0, 4)} to{' '}
                {place.after_start.slice(0, 4)}
              </span>
            </li>
          ))}
        </ul>
        <button className="quiet" type="button" onClick={signOut}>
          Log out
        </button>
      </div>
    </details>
  )
}

type SaveProps = {
  user: User | null
  corners: Point[]
  areaHa: number
  result: Result
  onSaved: () => void
  onSignIn: () => void
}

export function SavePlace({ user, corners, areaHa, result, onSaved, onSignIn }: SaveProps) {
  const [note, setNote] = useState('')
  const [state, setState] = useState<'open' | 'saving' | 'saved'>('open')

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const name = String(new FormData(event.currentTarget).get('name')).trim()
    if (!name) return
    setState('saving')
    setNote('')
    try {
      await savePlace(name, corners, areaHa, result)
      setState('saved')
      onSaved()
    } catch (problem) {
      setState('open')
      setNote((problem as Error).message)
    }
  }

  if (!supabase) return null
  if (!user) {
    return (
      <button className="quiet" type="button" onClick={onSignIn}>
        Log in to save this place
      </button>
    )
  }
  if (state === 'saved') return <p role="status">Saved in My places.</p>
  return (
    <form className="search" onSubmit={save}>
      <input name="name" aria-label="Name of this place" placeholder="Name, for example My farm" maxLength={80} required />
      <button type="submit" disabled={state === 'saving'}>
        Save
      </button>
      {note && <p className="error">{note}</p>}
    </form>
  )
}
