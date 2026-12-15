import { useEffect, useState } from 'react'

export default function App() {
  const [routes, setRoutes] = useState(null)
  const [error, setError] = useState(null)

  useEffect(() => {
    fetch('/api/routes')
      .then((res) => {
        if (!res.ok) throw new Error(`API returned ${res.status}`)
        return res.json()
      })
      .then(setRoutes)
      .catch((err) => setError(err.message))
  }, [])

  if (error) return <p>Couldn't load routes: {error}</p>
  if (!routes) return <p>Loading…</p>

  return (
    <main>
      <h1>Routes</h1>
      <ul>
        {routes.map((r) => (
          <li key={r.route_id}>
            {r.name} {r.name !== r.long_name && `· ${r.long_name}`} ({r.mode})
          </li>
        ))}
      </ul>
    </main>
  )
}
