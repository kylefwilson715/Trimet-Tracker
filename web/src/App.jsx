import { useEffect, useState } from 'react'
import FindMyStop from './FindMyStop.jsx'
import Overview from './Overview.jsx'

// Two pages, chosen by the address: "#/overview" or anything else for
// Find my stop. Hash links work without server configuration, and each page
// can be bookmarked or shared.
function usePage() {
  const read = () => (window.location.hash === '#/overview' ? 'overview' : 'find')
  const [page, setPage] = useState(read)
  useEffect(() => {
    const onChange = () => setPage(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return page
}

export default function App() {
  const page = usePage()
  const wide = page === 'overview'

  return (
    <>
      <header className="site-header">
        <div className={`inner ${wide ? 'wide' : ''}`}>
          <div className="topline">
            <div className="brand">Transit report card</div>
            <nav>
              <a href="#/" aria-current={page === 'find' ? 'page' : undefined}>
                Find my stop
              </a>
              <a href="#/overview" aria-current={page === 'overview' ? 'page' : undefined}>
                Overview
              </a>
            </nav>
          </div>
          {page === 'find' && <h1>Is my bus on time?</h1>}
        </div>
      </header>
      <main className={`page ${wide ? 'wide' : ''}`}>
        {page === 'overview' ? <Overview /> : <FindMyStop />}
      </main>
    </>
  )
}
