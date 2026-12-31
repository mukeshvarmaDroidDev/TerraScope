import { useEffect, useState } from 'react'
import { createClient } from '@supabase/supabase-js'
import type { User } from '@supabase/supabase-js'
import type { Point, Result } from './api'

// Both values are public. The rules in the database protect the data of every user.
const address = import.meta.env.VITE_SUPABASE_URL
const key = import.meta.env.VITE_SUPABASE_KEY

// Without the two values the website still works, but nobody can sign in.
export const supabase = address && key ? createClient(address, key, { auth: { flowType: 'pkce' } }) : null

export type SavedPlace = {
  id: string
  created_at: string
  name: string
  corners: Point[]
  area_ha: number
  before_start: string
  before_end: string
  after_start: string
  after_end: string
  changed_ha: number
}

function client() {
  if (!supabase) throw new Error('Accounts are not set up on this website.')
  return supabase
}

// Who is signed in, or null for a guest. The page updates when somebody signs in or out.
export function useUser(): User | null {
  const [user, setUser] = useState<User | null>(null)
  useEffect(() => {
    if (!supabase) return
    const { data } = supabase.auth.onAuthStateChange((_event, session) => setUser(session?.user ?? null))
    return () => data.subscription.unsubscribe()
  }, [])
  return user
}

export async function signIn() {
  const { error } = await client().auth.signInWithOAuth({
    provider: 'google',
    options: { redirectTo: window.location.origin },
  })
  if (error) throw new Error('The sign-in did not start. Please try again.')
}

export async function signOut() {
  await client().auth.signOut({ scope: 'local' })
}

export async function listPlaces(): Promise<SavedPlace[]> {
  const { data, error } = await client()
    .from('saved_places')
    .select('id, created_at, name, corners, area_ha, before_start, before_end, after_start, after_end, changed_ha')
    .order('created_at', { ascending: false })
    .limit(100)
  if (error) throw new Error('Your places could not be loaded.')
  return data
}

export async function savePlace(name: string, corners: Point[], areaHa: number, result: Result) {
  const { error } = await client().from('saved_places').insert({
    name,
    corners,
    area_ha: areaHa,
    before_start: result.before.start,
    before_end: result.before.end,
    after_start: result.after.start,
    after_end: result.after.end,
    changed_ha: result.total_ha,
    changes: result.changes,
  })
  if (error) throw new Error('This place could not be saved. Please try again.')
}

export async function deletePlace(id: string) {
  const { error } = await client().from('saved_places').delete().eq('id', id)
  if (error) throw new Error('This place could not be deleted.')
}