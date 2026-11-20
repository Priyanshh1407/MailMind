import { useEffect, useRef, useState } from 'react';
import { m, useReducedMotion } from 'motion/react';
import { createApi } from './api';
import { OLDER_MAIL_BATCH, disconnectReason, shouldLoadOlderMail } from './dashboard';
import { useDashboard } from './hooks/useDashboard';
import { ActionCenter } from './components/ActionCenter';
import { AppFeedback } from './components/AppFeedback';
import { AppFooter } from './components/AppFooter';
import { ConnectivityBanner } from './components/ConnectivityBanner';
import { AppHeader } from './components/AppHeader';
import { DashboardStats } from './components/DashboardStats';
import { EmailBoard } from './components/EmailBoard';
import { InboxIntake } from './components/InboxIntake';
import { InboxProgress } from './components/InboxProgress';
import { IngestionStatus } from './components/IngestionStatus';
import { Pagination } from './components/Pagination';
import { SectionTabs } from './components/SectionTabs';
import { SearchFilters } from './components/SearchFilters';
import { TokenUsagePanel } from './components/TokenUsagePanel';
import { MoneyPanel } from './components/MoneyPanel';
import { PlanReminders } from './components/PlanReminders';
import { AskPanel } from './components/AskPanel';
import { FollowUpsPanel } from './components/FollowUpsPanel';
import { DailyBrief } from './components/DailyBrief';
import { SecurityReport } from './components/SecurityReport';
import { EASE_OUT } from './motion';
import { BootContext, useBootSequence } from './boot';

const api = createApi('http://' + window.location.hostname + ':8000');
const INITIAL_QUERY = {
  offset: 0, search: '', category: '', emailId: '',
  actionOffset: 0, actionStatus: 'open', actionFilter: 'open', actionType: '',
  actionDueFrom: '', actionDueTo: '', tokenWindow: 'day',
  ledgerMonth: '', ledgerOffset: 0, ledgerStatus: 'all', ledgerView: 'overview', ledgerCategory: '', ledgerKind: '', ledgerSearch: '', ledgerAllMonths: false,
};
// Panels stay mounted (hidden) so state survives a tab switch; the content
// fades up each time its panel becomes the visible one.
const PANEL_MOTION = {
  hidden: { opacity: 0, y: 8 },
  shown: { opacity: 1, y: 0, transition: { duration: 0.28, ease: EASE_OUT } },
};

function TabPanel({ id, active, children }) {
  return <m.section id={'panel-' + id} role='tabpanel' aria-labelledby={'tab-' + id} hidden={!active} initial={false} variants={PANEL_MOTION} animate={active ? 'shown' : 'hidden'}>
    {children}
  </m.section>;
}

const TABS = [
  { key: 'inbox', label: 'Inbox' },
  { key: 'money', label: 'Money', when: status => status?.ledger?.enabled },
  { key: 'actions', label: 'Action Center' },
  { key: 'usage', label: 'Usage' },
  { key: 'ask', label: 'Ask', when: status => status?.questions?.enabled },
  { key: 'follow-ups', label: 'Follow-ups', when: status => status?.follow_ups?.enabled },
];

function App() {
  const [query, setQuery] = useState(INITIAL_QUERY);
  const [search, setSearch] = useState('');
  const [activeTab, setActiveTab] = useState('inbox');
  // Mount the Usage panel on first visit so its chart bundle loads on demand.
  const [usageOpened, setUsageOpened] = useState(false);
  const [moneyOpened, setMoneyOpened] = useState(false);
  const [askOpened, setAskOpened] = useState(false);
  const [followOpened, setFollowOpened] = useState(false);
  const [followTarget, setFollowTarget] = useState(null);
  useEffect(() => {
    if (activeTab === 'usage') setUsageOpened(true);
    if (activeTab === 'money') setMoneyOpened(true);
    if (activeTab === 'ask') setAskOpened(true);
    if (activeTab === 'follow-ups') setFollowOpened(true);
  }, [activeTab]);
  const tabRefs = useRef([]);
  const {
    snapshot, loading, error, actionError, notice, pending, refresh, mutate,
    dismissNotice, dismissActionError,
  } = useDashboard(api, query);

  useEffect(() => {
    const normalized = search.trim();
    if (normalized === query.search) return undefined;
    const timer = window.setTimeout(() => setQuery(previous => ({
      ...previous, offset: 0, search: normalized, emailId: '',
    })), 300);
    return () => window.clearTimeout(timer);
  }, [search, query.search]);

  const accountMutate = async (...args) => {
    const result = await mutate(...args);
    if (result && args[3]) {
      setQuery(INITIAL_QUERY);
      setSearch('');
      setActiveTab('inbox');
    }
    return result;
  };
  const reduceMotion = useReducedMotion();
  // Switching sections: Action Center and Usage scroll to where they start
  // (just below the navbar); Inbox returns to the top, where the overview is.
  // "/" jumps to the search box of the section on screen (not while typing).
  useEffect(() => {
    const onKey = event => {
      if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey) return;
      if (event.target.closest('input, select, textarea, [contenteditable="true"]')) return;
      const field = document.querySelector('#panel-' + activeTab + ' input[type="search"], #panel-' + activeTab + ' input[type="text"]:not([readonly])');
      if (field) { event.preventDefault(); field.focus(); field.select?.(); }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [activeTab]);
  const showSection = key => {
    setActiveTab(key);
    window.requestAnimationFrame(() => {
      const behavior = reduceMotion ? 'auto' : 'smooth';
      if (key === 'inbox') window.scrollTo({ top: 0, behavior });
      else document.getElementById('panel-' + key)?.scrollIntoView({ block: 'start', behavior });
    });
  };
  const selectTab = key => showSection(key);
  const tabs = TABS.filter(tab => !tab.when || tab.when(snapshot?.status));
  const tabKeys = event => {
    const index = tabs.findIndex(tab => tab.key === activeTab);
    let next = index;
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length;
    else if (event.key === 'ArrowLeft') next = (index - 1 + tabs.length) % tabs.length;
    else if (event.key === 'Home') next = 0;
    else if (event.key === 'End') next = tabs.length - 1;
    else return;
    event.preventDefault();
    showSection(tabs[next].key);
    tabRefs.current[next]?.focus();
  };
  const openSource = emailId => {
    setSearch('');
    setQuery(previous => ({
      ...previous, offset: 0, search: '', category: '', emailId,
    }));
    setActiveTab('inbox');
    window.requestAnimationFrame(() => document.getElementById('emails')?.scrollIntoView({ block: 'start' }));
  };

  const page = snapshot?.page;
  // Open in Inbox: until the requested email is the one shown, say it is being
  // found instead of showing the previous, unrelated list.
  const lookingUp = Boolean(query.emailId) && loading && !(page?.emails.length === 1 && page.emails[0].id === query.emailId);
  const connected = Boolean(snapshot?.session.connected);
  // Google sign-in needs renewing: saved mail stays visible, but nothing can change.
  const readOnly = !connected && snapshot?.session.read_only === true;
  const showData = connected || readOnly;
  const disabled = Boolean(pending.account) || Boolean(error);
  // Power-on sequence each time a connected account's dashboard comes up.
  const booting = useBootSequence(connected ? snapshot.session.generation : null, !reduceMotion);
  // Load older mail in the background as the user pages towards the end.
  // It re-arms each time the previous small batch has been processed.
  const loadOlder = connected && !disabled && shouldLoadOlderMail(page, query, snapshot.status);
  useEffect(() => {
    if (loadOlder) mutate('extract', '/ingestion/fetch-next', { body: { limit: OLDER_MAIL_BATCH }, silent: true });
  }, [loadOlder, mutate]);

  return <BootContext.Provider value={booting}><div className={booting ? 'dashboard booting' : 'dashboard'}>
    <AppHeader snapshot={snapshot} pending={pending} mutate={accountMutate} loading={loading} error={error}
      nav={showData ? <SectionTabs tabs={tabs} activeTab={activeTab} onSelect={selectTab} onKeyDown={tabKeys} tabRefs={tabRefs} /> : null} />
    <ConnectivityBanner snapshot={snapshot} refresh={refresh} api={api} readOnly={readOnly} />
    <AppFeedback error={error} actionError={actionError} notice={notice} snapshot={snapshot} pending={pending} refresh={refresh} dismissActionError={dismissActionError} dismissNotice={dismissNotice} />
    <main className='dashboard-main'>
      {snapshot && !connected && !snapshot.status.auth_in_progress && (disconnectReason(snapshot) === 'login_rejected'
        ? <div className='disconnected-callout' role='alert'><strong>Google sign-in needs renewing</strong><p>Google stopped accepting MailMind&apos;s saved sign-in (it may have expired or been revoked in your Google account). Click Connect Google to sign in again; your saved mail and settings are kept. Until then you can still browse your saved mail and actions (read-only).</p></div>
        : <div className='disconnected-callout'><strong>Google is disconnected</strong><p>Connect Google to view this account&apos;s saved emails and resume processing. MailMind will not access or process mail before you connect.</p></div>)}
      {snapshot?.status.auth_in_progress && <div className='disconnected-callout'><strong>Finish Google sign-in</strong><p>Complete OAuth in the opened tab. This dashboard will update automatically after the connection succeeds.</p></div>}
      {showData && <>
        <DashboardStats key={activeTab === 'inbox' ? 'full' : 'compact'} snapshot={snapshot} compact={activeTab !== 'inbox'} />
        <PlanReminders data={snapshot.ledger?.reminders} disabled={disabled || readOnly} mutate={mutate}
          onOpen={() => { setQuery(previous => ({ ...previous, ledgerView: 'plan', ledgerOffset: 0 })); showSection('money'); }} />
        <TabPanel id='inbox' active={activeTab === 'inbox'}>
          {snapshot.status.brief?.enabled && <DailyBrief snapshot={snapshot} disabled={disabled || readOnly} api={api} onOpenFollowUp={messageId => { setFollowTarget(messageId); showSection('follow-ups'); }} />}
          <div className='work-grid'><InboxProgress snapshot={snapshot} /><InboxIntake snapshot={snapshot} loading={loading} disabled={disabled || readOnly} pending={pending} mutate={mutate} /></div>
          <IngestionStatus snapshot={snapshot} disabled={disabled || readOnly} pending={pending} mutate={mutate} />
          <SearchFilters search={search} setSearch={setSearch} query={query} setQuery={setQuery} loading={loading} page={page} />
          {page && <div className={'email-results' + (loading ? ' refreshing' : '')} aria-busy={loading}>
            {/* Inside the results, so it is seen where Open in Inbox scrolls to. */}
            {loading && !lookingUp && <p className='refresh-status' role='status'><span className='money-spinner' aria-hidden='true' />{query.search ? 'Searching saved emails...' : 'Refreshing saved emails...'}</p>}
            {lookingUp ? <div className='source-lookup' role='status'><span className='money-spinner large' aria-hidden='true' /><strong>Finding the source email...</strong><small>Opening it in your inbox.</small></div> : <>
            <Pagination page={page} query={query} setQuery={setQuery} loading={loading} status={snapshot.status} />
            {!page.emails.length && <p className='empty-state'>{page.total === 0 ? query.emailId ? 'The source email is not available for this connected account.' : query.search || query.category ? 'No emails match these filters. Clear them or try a different search.' : 'No saved emails yet. Sync new messages or wait for live monitoring.' : 'This page is now empty. Go to the previous page.'}</p>}
            <EmailBoard page={page} pending={pending} disabled={disabled || readOnly} readDisabled={disabled} mutate={mutate} api={api} generation={snapshot.session.generation} />
            {page.emails.length > 8 && <div className='pagination-bottom'><Pagination page={page} query={query} setQuery={setQuery} loading={loading} status={snapshot.status} /></div>}
            </>}
          </div>}
        </TabPanel>
        <TabPanel id='actions' active={activeTab === 'actions'}>
          <ActionCenter snapshot={snapshot} query={query} setQuery={setQuery} loading={loading} disabled={disabled || readOnly} readDisabled={disabled} pending={pending} mutate={mutate} openSource={openSource} api={api} />
        </TabPanel>
        <TabPanel id='usage' active={activeTab === 'usage'}>
          {usageOpened && <TokenUsagePanel snapshot={snapshot} setQuery={setQuery} />}
          {usageOpened && <SecurityReport />}
        </TabPanel>
        {tabs.some(tab => tab.key === 'money') && <TabPanel id='money' active={activeTab === 'money'}>
          {moneyOpened && <MoneyPanel snapshot={snapshot} loading={loading} query={query} setQuery={setQuery} disabled={disabled || readOnly} mutate={mutate} api={api} openSource={openSource} />}
        </TabPanel>}
        {tabs.some(tab => tab.key === 'ask') && <TabPanel id='ask' active={activeTab === 'ask'}>
          {askOpened && <AskPanel snapshot={snapshot} disabled={disabled} api={api} openSource={openSource} />}
        </TabPanel>}
        {tabs.some(tab => tab.key === 'follow-ups') && <TabPanel id='follow-ups' active={activeTab === 'follow-ups'}>
          {followOpened && <FollowUpsPanel snapshot={snapshot} disabled={disabled || readOnly} api={api} pickId={followTarget} onPicked={() => setFollowTarget(null)} />}
        </TabPanel>}
      </>}
      <AppFooter autoMarkRead={snapshot?.status.auto_mark_read} />
    </main>
  </div></BootContext.Provider>;
}

export default App;
