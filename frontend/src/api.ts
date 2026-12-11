import { useEffect, useState } from 'react'

export type User = { id: string; name: string; email: string }
export type CaseBase = {
  id: string; number: string; restaurantName: string; status: string
  owner: { id: string; name: string; isQueue: boolean }; ageDays: number; version: number
}
export type CaseRow = CaseBase & { openTaskCount: number }
export type Step = {
  key: string; status: 'OK' | 'TODO' | 'WARN' | 'FAIL' | 'UNKNOWN' | 'N/A'
  message: string; completable: boolean; overdueDays?: number; task?: { id: string; version: number; status: string }
}
export type Detail = CaseBase & { unavailable: string[]; checklist: Step[] }
export type Reply = { answer: string; caseId?: string; proposal?: { id: string; summary: string } }
export class ApiError extends Error {
  constructor(message: string, public code: string, public changedBy?: string, public changedAt?: string) {
    super(message)
  }
}

export async function api<T>(path: string, operator = '', body?: object, signal?: AbortSignal): Promise<T> {
  const headers = new Headers()
  if (operator) headers.set('X-Operator-Email', operator)
  if (body) headers.set('Content-Type', 'application/json')
  let response: Response
  try {
    response = await fetch('/api/' + path, {
      method: body ? 'POST' : 'GET', body: JSON.stringify(body), headers, signal,
    })
  } catch {
    throw new ApiError('Could not reach Onboarding Desk.', 'network_error')
  }
  const data = await response.json().catch(() => null)
  if (!response.ok || !data) {
    throw new ApiError(data?.message || 'Could not reach Onboarding Desk.', data?.error,
      data?.changedBy, data?.changedAt)
  }
  return data
}

// Drop stale responses when the user switches operators or navigates away.
export function useData<T>(
  path: string, operator: string, revision = 0,
): { data?: T; error?: Error } {
  const key = JSON.stringify([path, operator, revision])
  const [state, setState] = useState<{key: string; data?: T; error?: Error}>()
  useEffect(() => {
    const request = new AbortController()
    api<T>(path, operator, undefined, request.signal)
      .then(data => setState({key, data}))
      .catch(error => { if (!request.signal.aborted) setState({key, error}) })
    return () => request.abort()
  }, [path, operator, key])
  return state?.key === key ? state : {}
}

export const dateTime = (value: string) => new Date(value).toLocaleString('en-US', {
  timeZone: 'America/Chicago', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit',
  timeZoneName: 'short',
})
export const caseLink = (id: string) => '#/cases/' + encodeURIComponent(id)
export const plural = (n: number, word: string) => n + ' ' + word + (n === 1 ? '' : 's')
export const stepNames: Record<string, string> = {
  claimed: 'Case claimed', restaurant_linked: 'Restaurant linked', owner_contact: 'Owner contact',
  tax_rate: 'Tax rate', equipment_ordered: 'Equipment ordered', kickoff_held: 'Kickoff meeting held',
  online_ordering: 'Online ordering', ready: 'Ready to go live',
}
