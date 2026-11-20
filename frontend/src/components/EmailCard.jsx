import { useEffect, useRef, useState } from 'react';
import { ShieldAlert, Check, ChevronDown, CircleAlert, Clock3, History, Tag, Undo2 } from 'lucide-react';
import { CATEGORIES, categoryName, formatTime, formatEmailTime, senderName } from '../dashboard';
import { ClassificationExplanation } from './ClassificationExplanation';
import { RiskBadge, RiskPanel } from './RiskPanel';
import { countLabel } from '../intelligence';

// `disabled` blocks changes; `readDisabled` only blocks reading (history).
// A real investment confirmation sorted into Spam is easy to lose; a fake one
// claiming to be from a fund house is a classic scam. Say which this is.
function InvestmentNotice({ email }) {
  const notice = email.investment;
  const spam = (email.human_label || email.effective_category) === 'SPAM';
  if (!notice || !spam) return null;
  if (notice.auth_failed) return <p className='investment-notice danger' role='alert'><ShieldAlert size={14} aria-hidden='true' />
    This claims to be {notice.description}, but it failed the sender checks. It may be a scam: do not open its links.</p>;
  return <p className='investment-notice' role='status'><ShieldAlert size={14} aria-hidden='true' />
    {notice.known_sender ? `This looks like a genuine ${notice.description.replace(/^an? /, '')}, from a known sender.` : `This reads like ${notice.description}.`}
    {' '}Check it before treating it as spam. Money counts it either way.</p>;
}

export function EmailCard({ email, style, pending, disabled, readDisabled = disabled, mutate, api, generation }) {
  const [editing, setEditing] = useState(false);
  const [label, setLabel] = useState(email.human_label || email.effective_category || 'IMPORTANT');
  const [history, setHistory] = useState(null);
  const [historyError, setHistoryError] = useState('');
  const [historyBusy, setHistoryBusy] = useState(false);
  const editor = useRef(null);
  const editButton = useRef(null);
  const historyRequest = useRef(null);

  useEffect(() => {
    if (editing) editor.current?.querySelector('select')?.focus();
  }, [editing]);
  useEffect(() => () => historyRequest.current?.abort(), []);

  function closeEditor() {
    setEditing(false);
    editButton.current?.focus();
  }

  async function feedback(value) {
    const saved = await mutate(email.id, '/feedback', { body: { email_id: email.id, label: value, expected_revision_id: email.feedback?.revision_id || 0 } });
    if (saved) {
      setHistory(null);
      closeEditor();
    }
  }

  async function recover(action) {
    if (action === 'retry' && email.notification?.status === 'unknown' && !window.confirm('This alert may already have arrived. Retrying could send a duplicate. Continue?')) return;
    if (action === 'confirmed_sent' && !window.confirm('Have you checked Telegram and confirmed this alert arrived?')) return;
    const id = encodeURIComponent(email.id);
    await mutate(email.id, action === 'task' ? '/tasks/' + id + '/retry' : '/notifications/' + id + '/resolve', action === 'task' ? {} : { body: { action } });
  }

  async function showHistory() {
    if (history) {
      setHistory(null);
      return;
    }
    if (historyBusy) return;
    const controller = new AbortController();
    historyRequest.current = controller;
    setHistoryBusy(true);
    setHistoryError('');
    try {
      const result = await api.request('/emails/' + encodeURIComponent(email.id) + '/history', { signal: controller.signal });
      if (!controller.signal.aborted && result.generation === generation && result.account_id === email.account_id) setHistory(result);
    } catch (failure) {
      if (!controller.signal.aborted) setHistoryError(failure.message);
    } finally {
      if (!controller.signal.aborted) setHistoryBusy(false);
    }
  }

  const blocked = pending || disabled;
  const original = email.prediction || 'No category';
  const latest = email.latest_prediction;
  const effective = email.effective_category || (email.processing_state === 'pending' ? 'Processing' : 'Needs Review');

  return <article className="email-card" aria-label={email.subject || 'Untitled email'} aria-busy={pending}>
    <header className="email-card-header">
      <div className="email-card-meta">
        <p className="sender" title={email.sender}>{senderName(email.sender)}</p>
        <time dateTime={email.created_at}>{formatEmailTime(email.created_at)}</time>
      </div>
      <span className="email-card-badges"><RiskBadge risk={email.risk} /><span className={'category-badge ' + style.badge}><span className={'badge-dot ' + style.dot} />{effective}</span></span>
    </header>

    <h3>{email.subject || '(No subject)'}</h3>
    <p className="snippet">{email.body_snippet}</p>
    {!email.effective_category && email.review_reason && <div className="review-reason"><CircleAlert size={13} /><p><b>Needs review:</b> {email.review_reason.message}</p></div>}
    {email.processing && email.processing.status !== 'complete' && <p className="processing-line"><Clock3 size={12} />{email.processing.status === 'running' ? 'Classifying now' : email.processing.status === 'queued' ? 'Waiting to process' : email.processing.status + ' - ' + email.processing.stage}{email.processing.error_code ? ' - ' + email.processing.error_code : ''}</p>}
    {email.notification && ['unknown', 'blocked', 'dead', 'retry'].includes(email.notification.status) && <div className="actions recovery-actions">
      <button className="button secondary compact" disabled={blocked} onClick={() => recover('retry')}>Retry alert</button>
      {email.notification.status === 'unknown' && <button className="button secondary compact" disabled={blocked} onClick={() => recover('confirmed_sent')}>Confirm alert arrived</button>}
    </div>}
    {['retry', 'dead'].includes(email.processing?.status) && email.processing.stage !== 'notify' && <div className="recovery-actions"><button className="button secondary compact" disabled={blocked} onClick={() => recover('task')}>Retry unfinished step</button></div>}
    {/* The model's reason for the category, kept apart from the correction controls. */}
    <ClassificationExplanation analysis={email.analysis} decision={email.decision} />
    <InvestmentNotice email={email} />
    <RiskPanel risk={email.risk} emailId={email.id} disabled={disabled} pending={pending} mutate={mutate} />
    <details className="technical-details">
      <summary>Classification details <ChevronDown size={13} /></summary>
      <div className="technical-content">
        <p>Primary: {latest?.category || latest?.outcome || original}{latest?.source ? ' (' + latest.source + ')' : ''} · Local: {latest?.local?.category || latest?.local?.outcome || email.local_prediction || 'No category'}</p>
        <p>Original primary: {original} · Original local: {email.local_prediction || 'No category'}</p>
        {Boolean(email.body_truncated) && <p>The saved body was shortened to its text limit.</p>}
        {email.parse_warnings?.length > 0 && <p>Some message parts required fallback decoding.</p>}
        {email.processing && <p>Workflow: {email.processing.status} · {email.processing.stage} · {countLabel(email.processing.attempt_count, 'attempt')}</p>}
        {email.notification && <p>Alert: {email.notification.status}</p>}
        {email.human_label && <p>Your feedback: {email.human_label} · {email.feedback?.indexing_state === 'indexed' ? 'indexed' : 'index update pending'}</p>}
        {email.feedback?.label === null && email.feedback.indexing_state !== 'indexed' && <p>Feedback withdrawn; index cleanup is pending.</p>}
      </div>
    </details>
    {editing && <form ref={editor} className="feedback-editor" onSubmit={event => {
      event.preventDefault();
      feedback(label);
    }} onKeyDown={event => {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeEditor();
      }
    }}>
      <label>Correct category
        <select value={label} onChange={event => setLabel(event.target.value)} disabled={blocked}>
          {CATEGORIES.filter(item => item !== 'NEEDS_REVIEW').map(item => <option key={item} value={item}>{categoryName(item)}</option>)}
        </select>
      </label>
      <div className="actions"><button type="submit" className="button primary compact" disabled={blocked}><Check size={13} />{pending ? 'Saving...' : 'Save category'}</button><button type="button" className="button ghost compact" onClick={closeEditor}>Cancel</button></div>
    </form>}
    {history && <div className="history">
      <h4>Recent history</h4>
      <h5>Feedback</h5>
      {history.feedback.length ? <ol>{history.feedback.map(row => <li key={row.revision_id}>{formatTime(row.created_at)}: {row.label || 'Feedback withdrawn'} · {row.indexing_state}</li>)}</ol> : <p>No feedback yet.</p>}
      <h5>Processing</h5>
      {history.processing.length ? <ol>{history.processing.map((row, index) => <li key={index}>{formatTime(row.created_at)}: {row.stage} · {row.outcome}{row.error_code ? ' · ' + row.error_code : ''}</li>)}</ol> : <p>No saved processing steps.</p>}
    </div>}
    <div className="actions email-actions">
      {!email.human_label && email.effective_category && <button className="button secondary compact" disabled={blocked} onClick={() => feedback(email.effective_category)}><Check size={13} />Confirm</button>}
      <button ref={editButton} className="button ghost compact" disabled={blocked} aria-expanded={editing} onClick={() => {
        setLabel(email.human_label || email.effective_category || 'IMPORTANT');
        setEditing(value => !value);
      }}><Tag size={13} />{email.human_label ? 'Edit label' : 'Set label'}</button>
      {email.human_label && <button className="button ghost compact" disabled={blocked} onClick={async () => {
        if (await mutate(email.id, '/feedback/' + encodeURIComponent(email.id) + '?expected_revision_id=' + email.feedback.revision_id, { method: 'DELETE' })) setHistory(null);
      }}><Undo2 size={13} />Undo</button>}
      <button className="button ghost compact" disabled={historyBusy || readDisabled} aria-expanded={Boolean(history)} onClick={showHistory}><History size={13} />{historyBusy ? 'Loading...' : history ? 'Hide history' : 'History'}</button>
    </div>
    {pending && <p className="pending-line" role="status">Saving this action...</p>}
    {historyError && <p className="card-error" role="alert">{historyError}</p>}
  </article>;
}
