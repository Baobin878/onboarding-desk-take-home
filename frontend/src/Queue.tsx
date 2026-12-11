import { useState, type ReactNode } from 'react'
import { CircleDot, ClipboardList, Inbox, ListTodo, Search, UsersRound } from 'lucide-react'
import Assistant from './Assistant'
import { caseLink, plural, useData, type CaseRow } from './api'
import { Initials, Loading, Problem, RestaurantIcon } from './common'

export default function Queue({ operator }: {operator: string}) {
  const [scope, setScope] = useState<'all' | 'mine'>('all')
  const [search, setSearch] = useState('')
  const [revision, setRevision] = useState(0)
  const effectiveScope = operator ? scope : 'all'
  const { data, error } = useData<{cases: CaseRow[]}>('cases?scope=' + effectiveScope, operator, revision)
  const rows = data?.cases ?? []
  const query = search.trim().toLowerCase()
  // The API sorts by creation time. A stable grouping keeps that order within each group.
  const matches = rows
    .filter(row => row.restaurantName.toLowerCase().includes(query) || row.number.includes(query))
    .sort((a, b) => Number(b.owner.isQueue) - Number(a.owner.isQueue))
  const refresh = () => setRevision(value => value + 1)

  return <>
    <div className="page-heading">
      <h1>Onboarding queue</h1>
      <p>Claim cases and track what each restaurant needs to go live.</p>
    </div>

    {data && <div className="stats" aria-label="Queue summary">
      <Metric icon={<ClipboardList size={18}/>} label={effectiveScope === 'mine' ? 'My open cases' : 'Open cases'}
        value={rows.length} color="peach"/>
      <Metric icon={<UsersRound size={18}/>} label="Unclaimed" value={rows.filter(row => row.owner.isQueue).length} color="sand"/>
      <Metric icon={<ListTodo size={18}/>} label="Open tasks" value={rows.reduce((sum, row) => sum + row.openTaskCount, 0)} color="lilac"/>
    </div>}

    <div className="queue-layout">
      <section className="panel case-list" aria-labelledby="list-heading">
        <div className="list-heading">
          <div className="list-title">
            <h2 id="list-heading">Cases</h2>
            {data && <span className="count">{matches.length}</span>}
          </div>
          <div className="list-tools">
            <label className="search">
              <Search size={17}/>
              <input type="search" aria-label="Search by restaurant or case number" placeholder="Restaurant or case #" value={search}
                onChange={event => setSearch(event.target.value)}/>
            </label>
            <div className="segment" role="group" aria-label="Case scope">
              <button aria-pressed={effectiveScope === 'all'} onClick={() => setScope('all')}>All</button>
              <button aria-pressed={effectiveScope === 'mine'} onClick={() => setScope('mine')} disabled={!operator}
                title={operator ? undefined : 'Select an operator to see their cases'}>Mine</button>
            </div>
          </div>
        </div>
        {error ? <div className="panel-inset"><Problem error={error} retry={refresh}/></div> :
          !data ? <Loading/> :
          matches.length ? <table className="cases">
            <thead>
              <tr><th scope="col">Restaurant</th><th scope="col">Owner</th>
                <th scope="col">Age</th><th scope="col">Open tasks</th></tr>
            </thead>
            <tbody>{matches.map(row => <tr key={row.id}>
              <td><a className="case-name" href={caseLink(row.id)}>
                <RestaurantIcon name={row.restaurantName}/>
                <span><strong>{row.restaurantName}</strong><small>#{row.number}</small></span>
              </a></td>
              <td>{row.owner.isQueue ? <span className="unclaimed"><CircleDot size={12}/>Unclaimed</span> :
                <span className="case-owner"><Initials name={row.owner.name}/>{row.owner.name}</span>}</td>
              <td><span className="cell-label">Age</span>{plural(row.ageDays, 'day')}</td>
              <td><span className="cell-label">Open tasks</span><span className="task-count">{row.openTaskCount}</span></td>
            </tr>)}</tbody>
          </table> : <div className="empty">
            <Inbox size={24}/><strong>{query ? 'No matching cases' : 'No open cases'}</strong>
            {query && <button className="link" onClick={() => setSearch('')}>Clear search</button>}
            {!query && effectiveScope === 'mine' && <button className="link" onClick={() => setScope('all')}>View all cases</button>}
          </div>}
      </section>
      <Assistant key={operator} operator={operator} refresh={refresh}/>
    </div>
  </>
}

function Metric({icon, label, value, color}: {icon: ReactNode; label: string; value: number; color: string}) {
  return <div className="panel metric">
    <span className={'restaurant-icon ' + color}>{icon}</span>
    <div><div className="metric-value">{value}</div><div className="metric-label">{label}</div></div>
  </div>
}
