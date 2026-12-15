import { useEffect, useState } from 'react'

// Fetch JSON from our API. Pass null to fetch nothing (e.g. until the user
// has picked enough). Returns { data, error, loading }.
//
// Each result remembers which path it answers. Anything for an older path is
// treated as not there yet, so a slow answer for a previous choice can never
// show up as the answer to the current one.
export function useApi(path) {
  const [result, setResult] = useState({ path: null, data: null, error: null })

  useEffect(() => {
    if (!path) return
    let current = true
    fetch(path)
      .then(async (res) => {
        const body = await res.json().catch(() => null)
        if (!res.ok) throw new Error(body?.error || `API returned ${res.status}`)
        return body
      })
      .then((data) => current && setResult({ path, data, error: null }))
      .catch((err) => current && setResult({ path, data: null, error: err.message }))
    return () => {
      current = false
    }
  }, [path])

  if (!path) return { data: null, error: null, loading: false }
  if (result.path !== path) return { data: null, error: null, loading: true }
  return { data: result.data, error: result.error, loading: false }
}
