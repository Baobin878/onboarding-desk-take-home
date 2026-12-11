import { useState } from 'react'
import { AlertTriangle, Check, Circle, CircleHelp, CircleMinus, LoaderCircle, UserPlus, X } from 'lucide-react'
import { api, ApiError, plural, stepNames, useData, type Detail, type Step } from './api'
import { Loading, Problem, RestaurantIcon } from './common'

const indicators = {
  OK: { label: 'Done', icon: Check },
  TODO: { label: 'To do', icon: Circle },
  WARN: { label: 'Needs attention', icon: AlertTriangle },
  FAIL: { label: 'Blocked', icon: X },
  UNKNOWN: { label: 'Unavailable', icon: CircleHelp },
  'N/A': { label: 'Not applicable', icon: CircleMinus },
}
const sourceLabels: Record<string, string> = {account: 'Account', deal: 'Deal', tasks: 'Tasks'}

export default function CasePage({ id, operator }: {id: string; operator: string}) {
  const [revision, setRevision] = useState(0)
  const path = 'cases/' + encodeURIComponent(id)
  const { data, error } = useData<Detail>(path, operator, revision)
  const [busy, setBusy] = useState('')
  const [failure, setFailure] = useState<Error>()
  const [success, setSuccess] = useState('')
  const [confirm, setConfirm] = useState<Step>()
  const reload = () => {
    setRevision(value => value + 1)
    setFailure(undefined)
    setConfirm(undefined)
  }

  async function write(step?: Step) {
    if (!data || !operator || busy || (step && !step.task)) return
    setBusy(step?.key || 'claim')
    setFailure(undefined)
    setSuccess('')
    try {
      await api(path + (step ? `/steps/${step.key}/complete` : '/claim'), operator, step?.task
        ? {version: step.task.version, taskId: step.task.id} : {version: data.version})
      reload()
      setSuccess(step ? stepNames[step.key] + ' marked complete.' : 'Case claimed.')
    } catch (error) {
      setFailure(error as Error)
      setConfirm(undefined)
    } finally {
      setBusy('')
    }
  }

  const locked = failure instanceof ApiError && ['conflict', 'write_unconfirmed', 'already_claimed'].includes(failure.code)
  return <div>
    <a className="back link" href="#/">All cases</a>
    {error ? <Problem error={error} retry={reload}/> : !data ? <Loading label="Loading case…"/> : <>
      <div className="detail-header">
        <RestaurantIcon name={data.restaurantName}/>
        <div>
          <p className="case-number">Case #{data.number}</p>
          <h1>{data.restaurantName}</h1>
          <p>{data.owner.isQueue ? 'Unclaimed' : data.owner.name}<span className="dot">·</span>
            {plural(data.ageDays, 'day')} old<span className="dot">·</span>{data.status}</p>
        </div>
        {data.owner.isQueue && <button className="btn primary" onClick={() => write()}
          disabled={!operator || Boolean(busy) || locked}>
          {busy === 'claim' ? <LoaderCircle size={17} className="animate-spin"/> : <UserPlus size={17}/>} Claim case
        </button>}
      </div>
      {!operator && <div className="info">Select an operator above to claim a case or complete a task.</div>}
      {data.unavailable.length > 0 && <div className="notice" role="alert">
        <AlertTriangle size={19}/>
        <div className="flex-1">Couldn’t load {data.unavailable.map(source => sourceLabels[source]).join(', ')}.
          The checklist shows which steps are affected.</div>
        <button className="link" disabled={Boolean(busy)} onClick={reload}>Retry</button>
      </div>}
      {failure && <Problem error={failure} retry={reload}/>}
      {success && <p className="success" role="status"><Check size={17}/>{success}</p>}
      <div className="panel checklist">
        <div className="checklist-heading">
          <h2>Onboarding checklist</h2>
          <span>{data.checklist.slice(0, 7).filter(item => item.status === 'OK').length} of {data.checklist.slice(0, 7)
            .filter(item => item.status !== 'N/A').length} complete</span>
        </div>
        <ul>
          {data.checklist.map(step => {
            const state = indicators[step.status]
            const StatusIcon = state.icon
            return <li key={step.key} className={'step ' + (step.key === 'ready' ? 'ready' : '')}>
              <span className={'state-icon ' + (step.status === 'N/A' ? 'NA' : step.status)}><StatusIcon size={19}/></span>
              <div className="step-text">
                <h3>{stepNames[step.key]}</h3>
                <p>{step.message}</p>
              </div>
              <span className={'state-tag ' + (step.status === 'N/A' ? 'NA' : step.status)}>{state.label}</span>
              {step.completable && <button className="btn" onClick={() => setConfirm(step)} aria-label={'Complete ' + stepNames[step.key]}
                disabled={!operator || Boolean(busy) || locked}>Complete</button>}
              {confirm?.key === step.key && <div className="step-confirm">
                <p>Mark this task complete?</p>
                <button className="btn primary" disabled={Boolean(busy)} onClick={() => write(step)}>
                  {busy === step.key ? 'Saving…' : 'Confirm'}</button>
                <button className="btn" disabled={Boolean(busy)} onClick={() => setConfirm(undefined)}>Cancel</button>
              </div>}
            </li>
          })}
        </ul>
      </div>
    </>}
  </div>
}
