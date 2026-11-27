import { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowUp, BadgeCheck, CircleAlert, CircleHelp, Clock, FileText, History, Lightbulb, ListChecks, Loader2, Mail, MessageSquareText, ShieldCheck, UserRound } from 'lucide-react';
import { Surface, SectionTitle } from './ui/Surface';
import { SourceEmailDialog } from './SourceEmailDialog';
import { describeStep, numberCitations, questionOutcome } from '../ask';
import { formatCount, formatEmailTime } from '../dashboard';
import { formatDay } from '../money';

const EXAMPLES = [
  ['Replies', 'Which emails still need a reply from me?'],
  ['Spending', 'How much did I spend on Swiggy this month?'],
  ['Renewals', 'When does my next subscription renew?'],
  ['Safety', 'Did anyone send me a suspicious link this week?'],
];
const POLL_MS = 900;
const POLL_LIMIT_MS = 75000;
const MAX_CHARS = 300;

// One word for where a question ended, with a matching colour.
const STATUS = {
  running: ['Working', 'running'],
  answered: ['Answered', 'answered'],
  unanswerable: ['Not in your mail', 'neutral'],
  unverified: ['Not verified', 'warning'],
  failed: ['Failed', 'failed'],
  cancelled: ['Stopped', 'neutral'],
};
const statusOf = value => STATUS[value] || [value, 'neutral'];

function StatusChip({ status }) {
  const [label, tone] = statusOf(status);
  return <span className={'ask-status ' + tone}>{label}</span>;
}

function Sources({ sources, onSource }) {
  if (!sources.length) return null;
  return <section className='ask-sources' aria-label='Sources'>
    <h4><FileText size={13} aria-hidden='true' />Sources from your mail</h4>
    <ol>{sources.map((source, index) => <li key={index}>
      <button type='button' className='ask-source' onClick={() => onSource(source)}>
        <span className='ask-source-number' aria-hidden='true'>{index + 1}</span>
        <span className='ask-source-body'>
          <strong>{source.subject || '(No subject)'}</strong>
          {source.date && <small>{formatDay(source.date)}</small>}
          <q>{source.quote}</q>
        </span>
      </button>
    </li>)}</ol>
  </section>;
}

function Answer({ item, onSource }) {
  const { sentences, sources } = numberCitations(item.answer);
  const outcome = questionOutcome(item);
  return <div className={'ask-answer ' + item.status}>
    {outcome && <p className='ask-outcome'>{item.status === 'failed' ? <CircleAlert size={15} aria-hidden='true' /> : <CircleHelp size={15} aria-hidden='true' />}{outcome}</p>}
    {sentences.length > 0 && <p className='ask-text'>{sentences.map((sentence, index) => <span key={index}>
      {sentence.text}{sentence.refs.map(ref => <button key={ref} type='button' className='citation' aria-label={'Source ' + ref + ': ' + sources[ref - 1].subject} onClick={() => onSource(sources[ref - 1])}>{ref}</button>)}{' '}
    </span>)}</p>}
    <Sources sources={sources} onSource={onSource} />
  </div>;
}

function Trace({ item }) {
  if (!item.trace.length) return null;
  const answer = item.answer;
  return <details className='ask-trace'>
    <summary><Clock size={13} aria-hidden='true' />How this was answered ({item.trace.length} step{item.trace.length === 1 ? '' : 's'})</summary>
    <ol className='ask-steps'>{item.trace.map(step => <li key={step.step}>
      <span>{describeStep(step)}</span>
      {Number.isInteger(step.elapsed_ms) && <small>{(step.elapsed_ms / 1000).toFixed(1)} s</small>}
    </li>)}</ol>
    <p className='ask-trace-totals'>{item.latency_ms != null ? `${(item.latency_ms / 1000).toFixed(1)} s total` : 'Still running'}{item.total_tokens ? ` · ${formatCount(item.total_tokens)} tokens` : ''}
      {answer ? ` · ${answer.citations_verified}/${answer.citations_total} citations verified` : ''}
      {answer?.dropped_sentences ? ` · ${answer.dropped_sentences} unverified sentence${answer.dropped_sentences === 1 ? '' : 's'} removed` : ''}</p>
  </details>;
}

// The facts of one answer, beside it: how it was found and how much of it was proved.
function AnswerDetails({ item }) {
  const { sources } = numberCitations(item.answer);
  const answer = item.answer;
  const rows = [
    ['Status', <StatusChip key='status' status={item.status} />],
    ['Sources', sources.length],
    answer && ['Citations verified', `${answer.citations_verified} of ${answer.citations_total}`],
    answer?.dropped_sentences ? ['Unproved sentences removed', answer.dropped_sentences] : null,
    ['Steps', item.trace.length],
    item.latency_ms != null && ['Time', `${(item.latency_ms / 1000).toFixed(1)} s`],
  ].filter(Boolean);
  return <section className='ask-details' aria-label='About this answer'>
    <h4><ListChecks size={14} aria-hidden='true' />About this answer</h4>
    <dl>{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
  </section>;
}

// One question and its answer, as a short conversation.
function Exchange({ item, onSource }) {
  const running = item.status === 'running';
  const lastStep = item.trace.length ? describeStep(item.trace[item.trace.length - 1]) : 'Searching your saved mail';
  return <section className='ask-exchange' aria-live='polite' aria-busy={running}>
    <div className='ask-bubble question'>
      <span className='ask-avatar you' aria-hidden='true'><UserRound size={14} /></span>
      <h3>{item.question}</h3>
    </div>
    <div className='ask-bubble reply'>
      <span className='ask-avatar mailmind' aria-hidden='true'><Mail size={14} /></span>
      <div className='ask-reply-body'>
        <header className='ask-reply-head'><strong>MailMind</strong><StatusChip status={item.status} />
          {item.created_at && !running && <small>{formatEmailTime(item.created_at)}</small>}</header>
        {running ? <div className='ask-thinking' role='status'>
          <p><Loader2 size={14} className='ask-spin' aria-hidden='true' />{lastStep}...</p>
          <span className='ask-skeleton' aria-hidden='true' /><span className='ask-skeleton short' aria-hidden='true' />
        </div> : <Answer item={item} onSource={onSource} />}
        <Trace item={item} />
      </div>
    </div>
  </section>;
}

export function AskPanel({ snapshot, disabled, api, openSource }) {
  const generation = snapshot.session.generation;
  const [question, setQuestion] = useState('');
  const [current, setCurrent] = useState(null);
  const [history, setHistory] = useState([]);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [source, setSource] = useState(null);
  const poll = useRef(null);
  const live = useRef(true);
  const input = useRef(null);

  const loadHistory = useCallback(async () => {
    try {
      const result = await api.request('/questions?limit=10');
      if (live.current && result.generation === generation) setHistory(result.questions);
    } catch { /* history is optional */ }
  }, [api, generation]);

  useEffect(() => {
    live.current = true;
    loadHistory();
    return () => { live.current = false; window.clearTimeout(poll.current); };
  }, [loadHistory]);

  const follow = (questionId, started) => {
    poll.current = window.setTimeout(async () => {
      try {
        const result = await api.request('/questions/' + questionId);
        if (!live.current || result.generation !== generation) return;
        setCurrent(result);
        if (result.status === 'running' && Date.now() - started < POLL_LIMIT_MS) follow(questionId, started);
        else { setBusy(false); loadHistory(); }
      } catch (failure) {
        if (live.current) { setError(failure.message); setBusy(false); }
      }
    }, POLL_MS);
  };

  const submit = async text => {
    const value = (text ?? question).trim();
    if (value.length < 3 || busy) return;
    setQuestion(value);
    setError('');
    setBusy(true);
    setCurrent({ question: value, status: 'running', trace: [], answer: null });
    try {
      const result = await api.request('/questions', { method: 'POST', body: { question: value } });
      follow(result.question_id, Date.now());
    } catch (failure) {
      setError(failure.message);
      setBusy(false);
      setCurrent(null);
    }
  };

  const ready = !disabled && !busy && question.trim().length >= 3;
  // Ready questions: beside the conversation before the first one, then under
  // the answer, where the space is free.
  const suggestions = (title, className = 'ask-suggestions') => <section className={className}>
    <h4><Lightbulb size={14} aria-hidden='true' />{title}</h4>
    <ul className='ask-examples' aria-label='Example questions'>{EXAMPLES.map(([topic, text]) => <li key={text}>
      <button type='button' className='ask-example' disabled={disabled || busy} onClick={() => submit(text)}>
        <small>{topic}</small><span>{text}</span></button>
    </li>)}</ul>
  </section>;
  return <Surface className='ask-panel'>
    <SectionTitle icon={<MessageSquareText size={18} />} eyebrow='Questions about your saved mail' title='Ask your inbox' aside={<span className='assurance-badge'><BadgeCheck size={12} aria-hidden='true' />Every sentence cites your email</span>} />
    <div className='ask-layout'>
      <div className='ask-main'>
        <form className='ask-composer' onSubmit={event => { event.preventDefault(); submit(); }}>
          <label htmlFor='ask-question' className='visually-hidden'>Your question</label>
          <textarea id='ask-question' ref={input} rows={2} value={question} maxLength={MAX_CHARS} disabled={disabled}
            placeholder='Ask about your email, e.g. "When is my electricity bill due?"'
            onChange={event => setQuestion(event.target.value)}
            onKeyDown={event => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); submit(); } }} />
          <div className='ask-composer-foot'>
            <small>Enter to ask · Shift+Enter for a new line · {question.length}/{MAX_CHARS}</small>
            <button type='submit' className='button primary compact' aria-label='Ask' disabled={!ready}>
              {busy ? <Loader2 size={14} className='ask-spin' aria-hidden='true' /> : <ArrowUp size={14} aria-hidden='true' />}{busy ? 'Thinking...' : 'Ask'}</button>
          </div>
        </form>
        {error && <p className='card-error' role='alert'>{error}</p>}
        {current && <Exchange item={current} onSource={setSource} />}
        {current && current.status !== 'running' && suggestions('Ask something else', 'ask-suggestions inline')}
        {!current && <div className='ask-placeholder'>
          <MessageSquareText size={18} aria-hidden='true' />
          <p><strong>Your answer appears here.</strong> Every sentence links to the email it came from; anything that cannot be quoted is left out.</p>
        </div>}
      </div>
      <aside className='ask-side' aria-label='Suggestions, recent questions and privacy'>
        {current && current.status !== 'running' && <AnswerDetails item={current} />}
        {!current && suggestions('Suggested questions')}
        <section className='ask-history'>
          <h4><History size={14} aria-hidden='true' />Recent questions</h4>
          {history.length ? <ul>{history.map(item => <li key={item.question_id}>
            <button type='button' className={'ask-history-item' + (current?.question_id === item.question_id ? ' active' : '')}
              onClick={() => { setCurrent(item); setQuestion(item.question); }}>
              <span className='ask-history-question'>{item.question}</span>
              <span className='ask-history-meta'><StatusChip status={item.status} /><small>{formatEmailTime(item.created_at)}</small></span>
            </button>
          </li>)}</ul> : <p className='ask-side-empty'>Your questions appear here.</p>}
          {current && <button type='button' className='link-button ask-new' onClick={() => { setCurrent(null); setQuestion(''); input.current?.focus(); }}>New question</button>}
        </section>
        <section className='ask-privacy'>
          <h4><ShieldCheck size={14} aria-hidden='true' />Privacy</h4>
          <p>The AI provider reads only the emails opened for this question, with senders shown as domains and amounts replaced by placeholders. Investment records are never shared.</p>
        </section>
      </aside>
    </div>
    {source && <SourceEmailDialog api={api} emailId={source.email_id} evidence={source.quote} generation={generation}
      onClose={() => setSource(null)} onOpenInInbox={() => { setSource(null); openSource(source.email_id); }} />}
  </Surface>;
}
