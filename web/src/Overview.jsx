import { useState } from 'react'
import { useApi } from './useApi.js'

const WINDOWS = [
  { id: 'am', label: 'Morning rush', hours: '6–10 am' },
  { id: 'midday', label: 'Midday', hours: '10 am–3 pm' },
  { id: 'pm', label: 'Afternoon rush', hours: '3–7 pm' },
  { id: 'evening', label: 'Evening', hours: '7 pm–late' },
]
const FIRST_MONTH = '2026-12' // when collection started

// Every month from FIRST_MONTH to now, newest first, as "YYYY-MM".
function monthsSoFar() {
  const out = []
  const now = new Date()
  let y = now.getFullYear()
  let m = now.getMonth() + 1
  for (;;) {
    const id = `${y}-${String(m).padStart(2, '0')}`
    out.push(id)
    if (id <= FIRST_MONTH) break
    m -= 1
    if (m === 0) {
      m = 12
      y -= 1
    }
  }
  return out
}

function monthLabel(id) {
  const [y, m] = id.split('-').map(Number)
  return new Date(y, m - 1, 1).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
}

const pct = (x) => (x == null ? '–' : `${Math.round(x)}%`)

export default function Overview() {
  const months = monthsSoFar()
  const [month, setMonth] = useState(months[0])
  const [window_, setWindow] = useState('pm')

  const overview = useApi(`/api/overview?${new URLSearchParams({ month, window: window_ })}`)
  const win = WINDOWS.find((w) => w.id === window_)
  const data = overview.data

  return (
    <div className="overview">
      <div className="ov-top">
        <h2 className="ov-title">Monthly overview</h2>
        <div className="field">
          <label htmlFor="month">Month</label>
          <select id="month" value={month} onChange={(e) => setMonth(e.target.value)}>
            {months.map((m) => (
              <option key={m} value={m}>
                {monthLabel(m)}
              </option>
            ))}
          </select>
        </div>
      </div>

      <fieldset className="field">
        <legend>Time of day (weekdays)</legend>
        <div className="segmented wrap">
          {WINDOWS.map((w) => (
            <button
              key={w.id}
              type="button"
              aria-pressed={w.id === window_}
              onClick={() => setWindow(w.id)}
            >
              {w.label} · {w.hours}
            </button>
          ))}
        </div>
      </fieldset>

      {overview.error && <p className="message">Couldn't load the overview: {overview.error}</p>}
      {overview.loading && <p className="muted-text">Loading…</p>}

      {data && (
        <>
          <div className="tile">
            <div className="tile-label">On time, all routes</div>
            <div className="tile-value">{pct(data.on_time_pct)}</div>
            <div className="tile-sub">
              {monthLabel(month)}, weekdays, {win.hours}
            </div>
          </div>

          <section className="ranking">
            <h3>Routes ranked, worst first</h3>
            {data.routes.length === 0 ? (
              <p className="muted-text">Not enough data for this month and time of day yet.</p>
            ) : (
              <div className="table-scroll">
                <table className="t">
                  <thead>
                    <tr>
                      <th scope="col" style={{ width: '8%' }}>Rank</th>
                      <th scope="col" style={{ width: '47%' }}>Route</th>
                      <th scope="col" className="num" style={{ width: '15%' }}>On time</th>
                      <th scope="col" className="num" style={{ width: '15%' }}>Late</th>
                      <th scope="col" className="num" style={{ width: '15%' }}>Early</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.routes.map((r, i) => (
                      <tr key={r.route_id}>
                        <td className="rank">{i + 1}</td>
                        <th scope="row">
                          <span className="route">
                            <span className={`badge ${r.mode}`}>{r.name}</span>
                            {r.name !== r.long_name && <span>{r.long_name}</span>}
                          </span>
                        </th>
                        <td className="num strong">{pct(r.on_time_pct)}</td>
                        <td className="num late">{pct(r.late_pct)}</td>
                        <td className="num early">{pct(r.early_pct)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}

      <p className="footnote">
        On time means no more than 1 minute early and no more than 5 minutes late at a timepoint,
        TriMet's own standard.
      </p>
    </div>
  )
}
