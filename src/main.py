"""Paused by default; durable steps replace Gmail unread status as the queue."""
import time
import schedule
from .email_client import (refresh_gmail, GmailUnavailable, get_unread_emails, get_new_emails, get_messages_by_id,
                           list_recent_inbox_ids,
                           get_gmail_history_id, mark_as_read, FetchBatch)
from .llm_api import classify_email
from .notifier import send_telegram_alert
from .db_utils import (log_email_to_db, get_ingestion_state, save_ingestion_state,
                       ensure_ingestion_state, save_live_ingestion_state)
from .config import Settings
from .setup_db import create_database
from .logging_utils import log_event
from .account_state import AccountManager, WorkCancelled
from .local_llm import DeferredMailMindModel, MailMindModel, predict_with_token_count
from .retrieval_policy import load_policy
from .vector_db import create_vector_collection, create_search_collection, VectorService
from .feedback import CurrentFeedback, reconcile_feedback, current_vector
from .work_queue import (claim_cycle, fence, finish_cycle, ingest_email,
                         newest_due_tasks, excluded_messages,
                         record_ingestion_failure, reconcile_email_analysis,
                         process_due_reminders)
from .pipeline import process_task, cycle_external
from .email_signals import process_signals_backfill
from .email_risk import score_pending
from .ledger_store import cloud_extractor, scan_ledger
from .token_usage import TokenRecorder, usage_request_prefix
from .provider_policy import BoundedCalls
from .database import utc_timestamp

_model = None
_model_paths = None
_collection = None
_collection_path = None
_FEEDBACK_RECONCILIATION_CALLS = BoundedCalls(1)
# Safety-net sweep of recent INBOX mail (see _run_agent), per account.
RECENT_SWEEP_SECONDS = 300
FEEDBACK_RETRY_SECONDS = 300
_LAST_FEEDBACK_RETRY = {}
_LAST_RECENT_SWEEP = {}


def shadow_evaluate_email(sender, subject, body, external_prediction, *,
                          account_id=None, model=None):
    return predict_with_token_count(
        model, subject, body, sender=sender, account_id=account_id
    )


def _run_agent(*, settings=None, manager=None, model=None, collection=None, stop_event=None,
               task_limit=None, newest_first=False, search_collection=None):
    config=settings or Settings.from_environment(load_file=True)
    create_database(config.db_path)
    manager=manager or AccountManager(config)
    context=manager.worker_context()
    if context is None:
        return {'status':'paused'}
    ownership=claim_cycle(manager,context)
    if ownership is None:
        return {'status':'busy'}
    token,job_id=ownership
    error_code=None
    global _model,_model_paths,_collection,_collection_path
    try:
        def collection_provider():
            global _collection,_collection_path
            if collection is not None:
                return collection
            if _collection is None or _collection_path != (config.data_dir,config.local_only,config.asset_manifest_path):
                _collection=create_vector_collection(config.data_dir/'chroma_db',settings=config)
                _collection_path=(config.data_dir,config.local_only,config.asset_manifest_path)
            return _collection
        # Classification remains authoritative when its optional analysis write
        # is interrupted. Retry only the bounded derived row under this lease.
        try:
            reconcile_email_analysis(
                manager,context,token,limit=min(config.batch_size,20))
        except WorkCancelled:
            raise
        except Exception as error:
            log_event('analysis_reconciliation_deferred',error=error)
        # SQLite is authoritative for feedback. Keep the retryable derived vector
        # index on its own bounded worker so a stuck Chroma write cannot stop
        # Gmail ingestion or durable task processing.
        try:
            # A few quick tries, then the stragglers again every 5 minutes.
            slow_retry=time.monotonic()-_LAST_FEEDBACK_RETRY.get(context.account_id,-1e9)>=FEEDBACK_RETRY_SECONDS
            if slow_retry:
                _LAST_FEEDBACK_RETRY[context.account_id]=time.monotonic()
            _FEEDBACK_RECONCILIATION_CALLS.run(
                lambda:reconcile_feedback(manager,context,collection_provider,
                    max_attempts=None if slow_retry else config.max_processing_attempts),
                min(config.provider_timeout_seconds,2),
            )
        except WorkCancelled:
            raise
        except Exception as error:
            log_event('feedback_reconciliation_deferred',error=error)
        # Semantic indexing runs in its own owned process. Native embedding or
        # Chroma startup can never delay Gmail sync or task processing here.
        service=None
        if not config.local_only:
            try:
                with cycle_external(manager,context,token):
                    service=refresh_gmail(manager,context)
            except WorkCancelled:
                raise
            except (GmailUnavailable,TimeoutError) as unavailable:
                # No internet or Gmail is down: stay connected, skip this cycle so
                # emails don't spend their retries offline, and try again shortly.
                error_code=getattr(unavailable,'code','network_unavailable')
                log_event('gmail_unreachable')
                return {'status':'offline','reason':error_code,'job_id':job_id}
            if service is None:
                error_code='gmail_unavailable'
                with manager.guard(context) as conn:
                    conn.execute('UPDATE worker_health SET last_error_at=?,last_error_code=? WHERE account_id=?',(utc_timestamp(),error_code,context.account_id))
                manager.pause(context)
                return {'status':'paused','job_id':job_id}
            guard=lambda:cycle_external(manager,context,token)
            with manager.guard(context) as conn:
                fence(manager,context,token,conn)
                state=ensure_ingestion_state(context.account_id,conn,batch_limit=config.max_pending_tasks)
                excluded=excluded_messages(conn,context.account_id)
                pending_count=conn.execute(
                    "SELECT COUNT(*) FROM processing_tasks WHERE account_id=? AND status IN ('queued','retry','running')",
                    (context.account_id,)).fetchone()[0]
            capacity=max(0,config.max_pending_tasks-pending_count)
            history_id=state['history_id']
            history_bootstrap=not bool(state['history_bootstrap_complete'])
            if history_id is None:
                history_id=get_gmail_history_id(service,before_request=guard,
                    budget_seconds=config.provider_timeout_seconds*2)
                if history_id is not None:
                    with manager.guard(context) as conn:
                        fence(manager,context,token,conn)
                        conn.execute('UPDATE ingestion_state SET history_id=?,last_live_sync_at=? WHERE account_id=?',
                            (history_id,utc_timestamp(),context.account_id))
            live=FetchBatch(history_id=history_id)
            if capacity and history_id is not None:
                if history_bootstrap:
                    # The cursor is a boundary for future events. First catch up
                    # the newest unread page so messages that arrived before the
                    # cursor was initialized are not stranded behind a paused
                    # historical backlog. The next history sync safely dedupes
                    # anything that arrived during this bootstrap window.
                    live=get_unread_emails(service,max_results=min(config.batch_size,capacity),
                        page_size=min(config.gmail_page_size,capacity),
                        max_pages=config.gmail_max_pages,page_token=None,
                        before_request=guard,exclude_ids=excluded,
                        budget_seconds=config.provider_timeout_seconds*2)
                    live.history_id=history_id
                else:
                    live=get_new_emails(service,history_id,max_results=min(config.batch_size,capacity),
                        max_pages=config.gmail_max_pages,before_request=guard,exclude_ids=excluded,
                        budget_seconds=config.provider_timeout_seconds*2)
                    if live.history_expired:
                        replacement=get_gmail_history_id(service,before_request=guard,
                            budget_seconds=config.provider_timeout_seconds*2)
                        live=get_unread_emails(service,max_results=min(config.batch_size,capacity),
                            page_size=min(config.gmail_page_size,capacity),max_pages=1,page_token=None,
                            before_request=guard,exclude_ids=excluded,
                            budget_seconds=config.provider_timeout_seconds*2)
                        live.history_id=replacement
                for email in live.emails:
                    ingest_email(email,manager,context,token,source='live')
                for failure in live.failures:
                    record_ingestion_failure(failure,manager,context,token)
                excluded.update(email['id'] for email in live.emails)
                pending_count+=len(live.emails)
                capacity=max(0,config.max_pending_tasks-pending_count)
                with manager.guard(context) as conn:
                    fence(manager,context,token,conn)
                    save_live_ingestion_state(context.account_id,live,conn,
                        history_id=live.history_id,error_code='history_cursor_expired' if live.history_expired else None)
                    if history_bootstrap and not live.listing_error:
                        conn.execute('UPDATE ingestion_state SET history_bootstrap_complete=1 WHERE account_id=?',
                                     (context.account_id,))
                    if live.emails:
                        # New arrivals change Gmail page offsets. Restart backlog
                        # scanning; durable message IDs prevent duplicate work.
                        conn.execute('UPDATE ingestion_state SET page_token=NULL WHERE account_id=?',(context.account_id,))
            elif history_id is not None and not capacity:
                live=FetchBatch(deferred=True,history_id=history_id)
                with manager.guard(context) as conn:
                    fence(manager,context,token,conn)
                    save_live_ingestion_state(context.account_id,live,conn,history_id=history_id)
            elif capacity and state['initial_batch_complete']:
                # Compatibility fallback for test adapters or Gmail accounts
                # where a history cursor could not be established.
                live=get_unread_emails(service,max_results=min(config.gmail_page_size,capacity),
                    page_size=min(config.gmail_page_size,capacity),max_pages=1,page_token=None,
                    before_request=guard,exclude_ids=excluded,
                    budget_seconds=config.provider_timeout_seconds*2)
                for email in live.emails:
                    ingest_email(email,manager,context,token,source='live')
                for failure in live.failures:
                    record_ingestion_failure(failure,manager,context,token)
                excluded.update(email['id'] for email in live.emails)
                pending_count+=len(live.emails)
                capacity=max(0,config.max_pending_tasks-pending_count)
                with manager.guard(context) as conn:
                    fence(manager,context,token,conn)
                    save_live_ingestion_state(context.account_id,live,conn)
            # Messages whose download or parse failed are not reached again by
            # the history cursor, which has moved on. Fetch the due ones by ID;
            # temporary failures keep retrying, permanent ones are quarantined.
            if capacity:
                with manager.guard(context) as conn:
                    fence(manager,context,token,conn)
                    retry_ids=[row[0] for row in conn.execute(
                        """SELECT email_id FROM ingestion_failures
                           WHERE account_id=? AND status='retry' AND next_retry_at<=?
                           ORDER BY next_retry_at,email_id LIMIT ?""",
                        (context.account_id,time.time(),min(config.batch_size,capacity)))]
                if retry_ids:
                    retried=get_messages_by_id(service,retry_ids,before_request=guard,
                        budget_seconds=config.provider_timeout_seconds*2)
                    for email in retried.emails:
                        ingest_email(email,manager,context,token,source='live')
                    for failure in retried.failures:
                        record_ingestion_failure(failure,manager,context,token)
                    excluded.update(email['id'] for email in retried.emails)
                    pending_count+=len(retried.emails)
                    capacity=max(0,config.max_pending_tasks-pending_count)
            # Safety net: history sync is the fast path, but a cursor bug or a
            # Gmail quirk must never lose mail silently. Every few minutes,
            # compare recent INBOX IDs with saved mail and fetch what's missing.
            now=time.monotonic()
            if (capacity and not live.has_more and
                    now-_LAST_RECENT_SWEEP.get(context.account_id,float('-inf'))>=RECENT_SWEEP_SECONDS):
                _LAST_RECENT_SWEEP[context.account_id]=now
                with cycle_external(manager,context,token):
                    recent_ids=list_recent_inbox_ids(service,before_request=guard,
                        budget_seconds=config.provider_timeout_seconds*2)
                if recent_ids:
                    with manager.guard(context) as conn:
                        fence(manager,context,token,conn)
                        candidates=[key for key in recent_ids if key not in excluded]
                        saved={row[0] for row in conn.execute(
                            'SELECT email_id FROM email_logs WHERE account_id=? AND email_id IN (%s)'
                            % ','.join('?'*len(candidates)),(context.account_id,*candidates))} if candidates else set()
                    missing=[key for key in candidates if key not in saved][:min(config.batch_size,capacity)]
                    if missing:
                        log_event('gmail_recent_sweep_recovered')
                        recovered=get_messages_by_id(service,missing,before_request=guard,
                            budget_seconds=config.provider_timeout_seconds*2)
                        for email in recovered.emails:
                            ingest_email(email,manager,context,token,source='live')
                        for failure in recovered.failures:
                            record_ingestion_failure(failure,manager,context,token)
                        excluded.update(email['id'] for email in recovered.emails)
                        pending_count+=len(recovered.emails)
                        capacity=max(0,config.max_pending_tasks-pending_count)
            # Security signals for mail saved before they were recorded: re-read
            # a few due messages and save only their signals (no new tasks).
            try:
                process_signals_backfill(manager,context,token,service,get_messages_by_id,
                    fence=fence,guard=guard,budget_seconds=config.provider_timeout_seconds*2)
            except WorkCancelled:
                raise
            except Exception as error:
                log_event('signals_backfill_deferred',error=error)
            with manager.guard(context) as conn:
                fence(manager,context,token,conn)
                state=get_ingestion_state(context.account_id,conn)
            batch=FetchBatch(has_more=bool(state['has_more']),next_page_token=state['page_token'],
                             deferred=not bool(state['backlog_authorized']))
            if state['backlog_authorized'] and state['backlog_remaining'] and capacity:
                fetch_limit=min(config.batch_size,state['backlog_remaining'],capacity)
                batch=get_unread_emails(service,max_results=fetch_limit,
                    page_size=min(config.gmail_page_size,fetch_limit),max_pages=config.gmail_max_pages,
                    page_token=state['page_token'],before_request=guard,exclude_ids=excluded,
                    budget_seconds=config.provider_timeout_seconds*2)
                for email in batch.emails:
                    ingest_email(email,manager,context,token,source='backlog')
                for failure in batch.failures:
                    record_ingestion_failure(failure,manager,context,token)
                remaining=max(0,state['backlog_remaining']-len(batch.emails))
                authorized=bool(remaining and batch.has_more)
                with manager.guard(context) as conn:
                    fence(manager,context,token,conn)
                    save_ingestion_state(context.account_id,batch,conn)
                    conn.execute("""UPDATE ingestion_state SET backlog_remaining=?,
                        backlog_authorized=?,initial_batch_complete=CASE WHEN ? THEN initial_batch_complete ELSE 1 END,
                        status=CASE WHEN ? AND has_more THEN 'deferred' ELSE status END
                        WHERE account_id=?""",
                        (remaining,int(authorized),int(authorized),int(not authorized),context.account_id))
            elif state['backlog_authorized'] and not capacity:
                with manager.guard(context) as conn:
                    fence(manager,context,token,conn)
                    conn.execute("UPDATE ingestion_state SET status='deferred' WHERE account_id=?",(context.account_id,))
            cycle_batch=FetchBatch(
                emails=live.emails+batch.emails,
                failures=live.failures+batch.failures,
                listing_error=live.listing_error or batch.listing_error,
                pages=live.pages+batch.pages,scanned=live.scanned+batch.scanned,
                has_more=live.has_more or batch.has_more,
                deferred=live.deferred or batch.deferred,
            )
        if task_limit is not None and (type(task_limit) is not int or not 1 <= task_limit <= config.batch_size):
            raise ValueError('Invalid task limit')
        tasks=newest_due_tasks(manager,context,token,task_limit or config.batch_size)
        # Normal mode with the shadow off needs no local model at all.
        if tasks and model is None and (config.local_only or config.shadow_active):
            shadow_path = config.model_path if config.local_only else config.shadow_model_path
            paths=(shadow_path,config.data_dir,config.retrieval_policy_path,config.local_only,config.asset_manifest_path)
            with cycle_external(manager,context,token):
                if _model is None or _model_paths != paths:
                    if config.local_only:
                        _model=MailMindModel(config.model_path,settings=config,vector_service=VectorService(collection_provider,lambda metadata:current_vector(metadata,config.db_path),policy=load_policy(config.retrieval_policy_path)))
                    else:
                        _model=DeferredMailMindModel(shadow_path,settings=config)
                    _model_paths=paths
                model=_model
        completed=0
        index_key=(config.data_dir,config.local_only,config.asset_manifest_path)
        # Classification looks up your corrections in the feedback index. Open it
        # before the first email, not only when a new correction needs saving:
        # otherwise, after every restart, lookups failed and corrections were
        # silently ignored (FB-02). Bounded, so a slow Chroma start can't stall
        # this cycle; the lookup then waits for the next one.
        if tasks and collection is None and (_collection is None or _collection_path != index_key):
            try:
                _FEEDBACK_RECONCILIATION_CALLS.run(collection_provider,min(config.provider_timeout_seconds,2))
            except WorkCancelled:
                raise
            except Exception as error:
                log_event('feedback_index_unavailable',error=error)
        def cloud_collection_provider():
            # Never opens Chroma inside an email's time budget (see above).
            if collection is not None:
                return collection
            if _collection is None or _collection_path != index_key:
                raise RuntimeError('retrieval_not_initialized')
            return _collection
        for task in tasks:
            if stop_event is not None and stop_event.is_set():break
            completed+=bool(process_task(task,manager,context,token,service,model,cloud_collection_provider,
                classifier=classify_email,shadow=shadow_evaluate_email,notifier=send_telegram_alert,
                marker=mark_as_read,logger=log_email_to_db,
                # Validates retrieved corrections and finds their senders (your corrections win).
                validator=CurrentFeedback(config.db_path,context.account_id),
                job_id=job_id))
        if config.risk_analysis_enabled:
            # Catch up on scam checks: unscored mail, older rules, new signals.
            try:
                with manager.guard(context) as conn:
                    fence(manager,context,token,conn)
                    score_pending(conn,context.account_id)
            except WorkCancelled:
                raise
            except Exception as error:
                log_event('risk_sweep_deferred',error=error)
        if config.ledger_enabled:
            # Money tab: a bounded scan step, one cloud extraction at most.
            try:
                scan_ledger(manager,context,token,fence=fence,
                    guard=lambda:cycle_external(manager,context,token),
                    extract=None if config.local_only else cloud_extractor(config),
                    recorder_factory=lambda email_id,attempts:TokenRecorder(
                        context.account_id,usage_request_prefix('ledger',context.account_id,email_id,attempts),
                        email_id=email_id,job_id=job_id,db_path=config.db_path,
                        enabled=config.token_collection_enabled))
            except WorkCancelled:
                raise
            except Exception as error:
                log_event('ledger_scan_deferred',error=error)
            # Plan-ahead reminders: at most hourly; each event reminded once.
            try:
                from .ledger_store import plan_ahead
                from .plan_reminders import run as run_plan_reminders
                run_plan_reminders(manager,context,token,fence=fence,plan_for=plan_ahead,
                    send=lambda sender,subject,summary:send_telegram_alert(sender,subject,summary,settings=config),
                    telegram=config.plan_reminders_telegram_enabled and not config.local_only)
            except WorkCancelled:
                raise
            except Exception as error:
                log_event('plan_reminders_deferred',error=error)
        reminder_result=None
        if config.action_reminders_enabled:
            try:
                reminder_result=process_due_reminders(
                    manager,context,token,send_telegram_alert,
                    limit=min(config.batch_size,20),
                )
            except WorkCancelled:
                raise
            except Exception as error:
                log_event('reminder_processing_deferred',error=error)
                reminder_result={
                    'processed':0,'delivered':0,'retry':0,'dead':0,
                    'snoozes_expired':0,
                }
        if completed < len(tasks):
            error_code='processing_incomplete'
            with manager.guard(context) as conn:
                fence(manager,context,token,conn)
                conn.execute('UPDATE ingestion_state SET page_token=NULL WHERE account_id=?',(context.account_id,))
        if not config.local_only and cycle_batch.listing_error:
            error_code='gmail_listing_failed'
        return {**({'status':'local_only','network':'disabled'} if config.local_only else cycle_batch.summary()),'processed_count':completed,'attempted_count':len(tasks),'job_id':job_id,
                'processing_status':'partial' if error_code else 'complete',
                **({'reminders':reminder_result} if reminder_result is not None else {})}
    except WorkCancelled:
        log_event('agent_cycle_cancelled')
        return {'status':'cancelled','job_id':job_id}
    except Exception:
        error_code='cycle_failed'
        raise
    finally:
        try:
            finish_cycle(manager,context,token,job_id,error_code)
        except WorkCancelled:
            pass


def run_agent():
    try:
        return _run_agent()
    except Exception as error:
        log_event('agent_cycle_failed',error=error)
        raise RuntimeError('Email processing failed') from None


def scheduled_cycle():
    try:
        run_agent()
    except RuntimeError:
        pass


if __name__ == '__main__':
    print('MailMind worker: paused until Google is connected in the dashboard.')
    scheduled_cycle()
    config=Settings.from_environment(load_file=True)
    schedule.every(config.poll_interval_seconds).seconds.do(scheduled_cycle)
    while True:
        schedule.run_pending()
        time.sleep(1)
