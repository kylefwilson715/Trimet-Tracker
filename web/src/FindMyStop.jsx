import { useState } from 'react'
import { useApi } from './useApi.js'

const WINDOWS = [
  { id: 'am', label: '6–10 am' },
  { id: 'midday', label: '10 am–3 pm' },
  { id: 'pm', label: '3–7 pm' },
  { id: 'evening', label: '7 pm–late' },
]
const DAYS = [
  { id: 'weekday', label: 'Weekdays' },
  { id: 'weekend', label: 'Weekends' },
]
const MODE_GROUPS = [
  { mode: 'max', label: 'MAX' },
  { mode: 'bus', label: 'Bus' },
  { mode: 'streetcar', label: 'Portland Streetcar' },
  { mode: 'rail', label: 'WES' },
  { mode: 'tram', label: 'Aerial Tram' },
]
const SHOW_EARLY_AT = 5 // show the "leaves early" note at 5% or more

// Start on the window the rider is probably in right now.
function windowForNow() {
  const h = new Date().getHours()
  if (h >= 6 && h < 10) return 'am'
  if (h >= 10 && h < 15) return 'midday'
  if (h >= 15 && h < 19) return 'pm'
  return 'evening'
}

function lineLabel(route) {
  return route.mode === 'bus' ? `Line ${route.name}` : route.name
}

export default function FindMyStop() {
  const [routeId, setRouteId] = useState('')
  const [directionId, setDirectionId] = useState(null)
  const [stopId, setStopId] = useState('')
  const [days, setDays] = useState(() => {
    const d = new Date().getDay()
    return d === 0 || d === 6 ? 'weekend' : 'weekday'
  })
  const [window_, setWindow] = useState(windowForNow)

  const routes = useApi('/api/routes')
  const directions = useApi(routeId ? `/api/routes/${encodeURIComponent(routeId)}/directions` : null)

  const route = routes.data?.find((r) => r.route_id === routeId)
  const direction =
    directions.data?.find((d) => d.direction_id === directionId) ?? directions.data?.[0]
  const stop = direction?.stops.find((s) => s.stop_id === stopId)

  const ready = route && direction && stop
  const statsPath = ready
    ? '/api/stop-stats?' +
      new URLSearchParams({
        route: routeId,
        direction: direction.direction_id,
        stop: stopId,
        days,
        window: window_,
      })
    : null
  const stats = useApi(statsPath)

  function pickRoute(id) {
    setRouteId(id)
    setDirectionId(null)
    setStopId('')
  }

  function pickDirection(id) {
    setDirectionId(id)
    setStopId('')
  }

  if (routes.error) return <p className="message">Couldn't load routes: {routes.error}</p>

  const when = `${DAYS.find((d) => d.id === days).label.toLowerCase()}, ${
    WINDOWS.find((w) => w.id === window_).label
  }`

  return (
    <div className="find">
      <div className="field">
        <label htmlFor="route">Line</label>
        <select id="route" value={routeId} onChange={(e) => pickRoute(e.target.value)}>
          <option value="">{routes.loading ? 'Loading…' : 'Choose a line'}</option>
          {MODE_GROUPS.map(({ mode, label }) => (
            <optgroup key={mode} label={label}>
              {(routes.data ?? [])
                .filter((r) => r.mode === mode)
                .map((r) => (
                  <option key={r.route_id} value={r.route_id}>
                    {r.name === r.long_name ? r.name : `${r.name} · ${r.long_name}`}
                  </option>
                ))}
            </optgroup>
          ))}
        </select>
      </div>

      {directions.error && <p className="message">Couldn't load this line: {directions.error}</p>}

      {directions.data && (
        <>
          <fieldset className="field">
            <legend>Direction</legend>
            <div className="segmented stacked">
              {directions.data.map((d) => (
                <button
                  key={d.direction_id}
                  type="button"
                  aria-pressed={d.direction_id === direction?.direction_id}
                  onClick={() => pickDirection(d.direction_id)}
                >
                  {d.headsign}
                </button>
              ))}
            </div>
          </fieldset>

          <div className="field">
            <label htmlFor="stop">Your stop</label>
            <select id="stop" value={stopId} onChange={(e) => setStopId(e.target.value)}>
              <option value="">Choose a stop</option>
              {direction?.stops.map((s, i) => (
                // A loop route can list the same stop twice; the index keeps keys unique.
                <option key={`${s.stop_id}-${i}`} value={s.stop_id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="row">
            <div className="field">
              <label htmlFor="days">Days</label>
              <select id="days" value={days} onChange={(e) => setDays(e.target.value)}>
                {DAYS.map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.label}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label htmlFor="window">Time</label>
              <select id="window" value={window_} onChange={(e) => setWindow(e.target.value)}>
                {WINDOWS.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.label}
                  </option>
                ))}
              </select>
            </div>
          </div>
        </>
      )}

      {ready && (
        <Answer stats={stats} stop={stop} route={route} direction={direction} when={when} />
      )}
    </div>
  )
}

function Answer({ stats, stop, route, direction, when }) {
  if (stats.loading) return <section className="card muted">Checking…</section>
  if (stats.error) return <section className="card muted">Couldn't load this: {stats.error}</section>
  const s = stats.data
  if (!s) return null

  const late = Math.round(s.late_pct ?? 0)
  const early = Math.round(s.early_pct ?? 0)

  return (
    <section className="card" aria-live="polite">
      <div className="where">
        At {stop.name} · {when}
      </div>

      {s.scope === 'stop' && (
        <>
          <p className="headline">
            This bus is late <span className="late">{late}%</span> of the time.
          </p>
          {late > 0 && s.typical_late_min != null && (
            <p className="body">
              When it's late, it's usually about{' '}
              <strong className="late">{s.typical_late_min} minutes</strong> late.
            </p>
          )}
          {early >= SHOW_EARLY_AT && (
            <p className="note">Leaves early {early}% of the time. Arrive a minute ahead.</p>
          )}
        </>
      )}

      {s.scope === 'line' && (
        <>
          <p className="headline small">Not enough data for this stop yet.</p>
          <div className="fallback">
            <div className="label">For now, the whole line</div>
            <p className="body">
              {lineLabel(route)} {direction.headsign.replace(/^To /, 'to ')}, {when}, is late{' '}
              <strong className="late">{late}%</strong> of the time
              {late > 0 && s.typical_late_min != null && (
                <>
                  , usually by about <strong className="late">{s.typical_late_min} minutes</strong>
                </>
              )}
              .
            </p>
          </div>
        </>
      )}

      {s.scope === 'none' && <p className="headline small">Not enough data for this time yet.</p>}

      <div className="footnote">
        Late means more than 5 minutes behind schedule, TriMet's own standard.
      </div>
    </section>
  )
}
