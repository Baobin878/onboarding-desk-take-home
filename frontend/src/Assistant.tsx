import { useState, type FormEvent } from 'react'
import { ArrowUp, ChevronDown, LoaderCircle, Sparkles } from 'lucide-react'
import { api, ApiError, caseLink, useData, type Reply } from './api'
import { CaseShortcut, Loading, Problem } from './common'

type Props = {operator: string; refresh: () => void}

export default function Assistant({ operator, refresh }: Props) {
  const [revision, setRevision] = useState(0)
  const { data, error } = useData<{available: boolean}>('agent/status', operator, revision)
  const [input, setInput] = useState('')
  const [question, setQuestion] = useState('')
  const [reply, setReply] = useState<Reply>()
  const [problem, setProblem] = useState<Error>()
  const [busy, setBusy] = useState(false)
  const [expanded, setExpanded] = useState(false)

  async function send(action: 'message' | 'confirm' | 'cancel') {
    if (busy) return
    const message = input.trim()
    if (action === 'message') {
      if (!message || reply?.proposal) return
      setQuestion(message)
      setInput('')
      setReply(undefined)
    }
    setBusy(true)
    setProblem(undefined)
    try {
      const response = await api<Reply>('agent/' + action, operator,
        action === 'message' ? { message } : { proposalId: reply?.proposal?.id })
      setReply(response)
      if (action === 'confirm') refresh()
    } catch (err) {
      setProblem(err as Error)
      setReply(undefined)
    } finally { setBusy(false) }
  }

  function submit(event: FormEvent) {
    event.preventDefault()
    void send('message')
  }

  const disabled = !data?.available || !operator || busy || Boolean(reply?.proposal)
  return <aside className="panel assistant" aria-label="Desk assistant">
    <div className="assistant-title">
      <span className="spark"><Sparkles size={19}/></span>
      <h2>Desk assistant</h2>
      {data && !data.available && <span className="mobile-assistant-status">Unavailable</span>}
      <button type="button" className="assistant-toggle" aria-label={expanded ? 'Collapse assistant' : 'Expand assistant'}
        aria-expanded={expanded} aria-controls="assistant-body" onClick={() => setExpanded(value => !value)}>
        <ChevronDown size={20} className={expanded ? 'rotate-180' : ''}/>
      </button>
    </div>
    <div id="assistant-body" className={expanded ? 'assistant-body expanded' : 'assistant-body'}>
    {error ? <Problem error={error} retry={() => setRevision(revision + 1)}/> :
      !data ? <Loading label="Checking availability…"/> :
      !data.available ? <div className="assistant-copy">
        <h3>Assistant unavailable</h3>
        <p>You can still browse cases, claim them, and complete tasks manually.</p>
        <details><summary>How to enable <ChevronDown size={14}/></summary>
          <p>Set the API key for the selected provider in the backend environment, then restart it.
            Gemini uses <code>AGENT_PROVIDER=gemini</code> and <code>GEMINI_API_KEY</code>.
            OpenAI uses <code>OPENAI_API_KEY</code> by default.</p>
          <button className="link" onClick={() => setRevision(revision + 1)}>Check again</button>
        </details>
      </div> :
      !question ? <div className="assistant-copy">
        <h3>How can I help?</h3>
        <p>Find a case, check blockers, or request a change. You confirm every update.</p>
        {['Which unclaimed case is the oldest?', 'Claim the oldest unclaimed case.'].map(text =>
          <button className="suggestion" key={text} onClick={() => setInput(text)}>{text}</button>)}
      </div> :
      <div aria-live="polite" className="conversation">
        <div className="bubble">{question}</div>
        {busy && <div className="flex items-center gap-2"><LoaderCircle size={16} className="animate-spin"/>Working…</div>}
        {problem && <Problem error={problem} retry={() => {
          refresh()
          setProblem(undefined)
          setInput(question)
          setQuestion('')
          if (!(problem instanceof ApiError) || problem.code !== 'conflict') {
            setRevision(value => value + 1)
          }
        }}/>}
        {reply && !busy && <>
          <p className="whitespace-pre-line">{reply.answer}</p>
          {reply.proposal && <div className="proposal">
            <strong>{reply.proposal.summary}</strong>
            <div className="flex gap-2 mt-3">
              <button className="btn primary" onClick={() => send('confirm')}>Confirm</button>
              <button className="btn" onClick={() => send('cancel')}>Cancel</button>
            </div>
          </div>}
          {reply.caseId && !reply.proposal && <CaseShortcut href={caseLink(reply.caseId)}/>}
        </>}
      </div>}
    <form onSubmit={submit} className="composer">
      <textarea aria-label="Ask the assistant" disabled={disabled} rows={2} maxLength={1000}
        placeholder="Ask about a case…" value={input} onChange={e => setInput(e.target.value)}
        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) submit(e) }}/>
      <button type="submit" disabled={disabled || !input.trim()} aria-label="Send request"><ArrowUp size={18}/></button>
    </form>
    </div>
  </aside>
}
