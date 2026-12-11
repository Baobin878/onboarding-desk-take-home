import { useEffect, useState } from 'react'
import { ChevronDown, ClipboardList, UserRound } from 'lucide-react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import './styles.css'
import { useData, type User } from './api'
import { Initials, Problem } from './common'
import Queue from './Queue'
import CasePage from './CasePage'

function currentCase(): string | undefined {
  const match = window.location.hash.match(/^#\/cases\/([^/]+)$/)
  if (match) {
    try { return decodeURIComponent(match[1]) }
    catch { return undefined }
  }
}

function App() {
  const [revision, setRevision] = useState(0)
  const [preferred, setPreferred] = useState(() => localStorage.getItem('desk.operator') || '')
  const [selectedCase, setSelectedCase] = useState(currentCase)
  const { data, error } = useData<{users: User[]}>('users', '', revision)
  const selected = data?.users.find(user => user.email === preferred)
  const operator = selected?.email || ''

  useEffect(() => {
    function navigate() {
      setSelectedCase(currentCase())
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', navigate)
    return () => window.removeEventListener('hashchange', navigate)
  }, [])

  function choose(email: string) {
    setPreferred(email)
    localStorage.setItem('desk.operator', email)
  }

  return <>
    <header className="topbar">
      <div className="shell header-inner">
        <a href="#/" className="brand" aria-label="Onboarding Desk home">
          <img src="/mark.svg" width="36" height="36" alt=""/>
          <span>Onboarding Desk</span>
        </a>
        <nav className="main-nav" aria-label="Main navigation">
          <a href="#/" aria-current={selectedCase ? undefined : 'page'}><ClipboardList size={17}/> Cases</a>
        </nav>
        <label className="operator-select">
          {selected ? <Initials name={selected.name}/> : <UserRound size={17}/>}
          <select aria-label="Operator" value={operator} onChange={event => choose(event.target.value)} disabled={!data?.users.length}>
            <option value="">{error ? 'Operators unavailable' : !data ? 'Loading operators…' :
              data.users.length ? 'Select operator' : 'No active operators'}</option>
            {data?.users.map(user => <option key={user.id} value={user.email}>{user.name}</option>)}
          </select>
          <ChevronDown size={14} aria-hidden="true"/>
        </label>
      </div>
    </header>
    <main className="shell page">
      {error && <Problem error={error} retry={() => setRevision(n => n + 1)}/>}
      {selectedCase
        ? <CasePage key={selectedCase + ':' + operator} id={selectedCase} operator={operator}/>
        : <Queue operator={operator}/>}
    </main>
  </>
}

createRoot(document.getElementById('root')!).render(<App/>)
