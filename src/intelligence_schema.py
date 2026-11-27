"""SQLite migrations for the integrated intelligence features.

This module has no provider, model, vector, or network dependencies so database
initialization remains safe and deterministic.
"""


def migration_11(conn):
    conn.execute("""CREATE TABLE email_analysis (
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        analysis_version TEXT NOT NULL CHECK(length(analysis_version) BETWEEN 1 AND 80),
        predicted_category TEXT CHECK(predicted_category IS NULL OR predicted_category IN ('IMPORTANT','UPDATES','SPAM')),
        explanation_summary TEXT NOT NULL CHECK(length(explanation_summary) BETWEEN 1 AND 240),
        signals_json TEXT NOT NULL DEFAULT '[]' CHECK(length(signals_json)<=4096 AND json_valid(signals_json) AND json_type(signals_json)='array'),
        source TEXT NOT NULL CHECK(source IN ('gemini','groq','local_heuristic','system')),
        model_version TEXT CHECK(model_version IS NULL OR length(model_version) BETWEEN 1 AND 160),
        retrieval_used INTEGER NOT NULL DEFAULT 0 CHECK(retrieval_used IN (0,1)),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        CHECK(predicted_category IS NOT NULL OR source='system'),
        PRIMARY KEY(account_id,email_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute("""CREATE TABLE token_usage_events (
        usage_id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        email_id TEXT,
        job_id INTEGER REFERENCES worker_jobs(job_id) ON DELETE SET NULL,
        request_id TEXT NOT NULL UNIQUE CHECK(length(request_id) BETWEEN 1 AND 160),
        provider TEXT NOT NULL CHECK(provider IN ('gemini','groq','local','embedding')),
        model_version TEXT NOT NULL CHECK(length(model_version) BETWEEN 1 AND 160),
        operation TEXT NOT NULL CHECK(operation IN ('classification_analysis','local_shadow','document_embedding','query_embedding','manual_prediction','action_reanalysis')),
        input_tokens INTEGER CHECK(input_tokens IS NULL OR (typeof(input_tokens)='integer' AND input_tokens>=0)),
        output_tokens INTEGER CHECK(output_tokens IS NULL OR (typeof(output_tokens)='integer' AND output_tokens>=0)),
        total_tokens INTEGER CHECK(total_tokens IS NULL OR (typeof(total_tokens)='integer' AND total_tokens>=0)),
        count_method TEXT NOT NULL CHECK(count_method IN ('provider_reported','tokenizer_counted','estimated','unavailable')),
        outcome TEXT NOT NULL CHECK(outcome IN ('success','failed','timeout','cancelled')),
        metadata_json TEXT NOT NULL DEFAULT '{}' CHECK(length(metadata_json)<=2048 AND json_valid(metadata_json) AND json_type(metadata_json)='object'),
        created_at TEXT NOT NULL,
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute('CREATE INDEX token_usage_account_time ON token_usage_events(account_id,created_at,usage_id)')
    conn.execute('CREATE INDEX token_usage_provider_time ON token_usage_events(account_id,provider,created_at)')
    conn.execute('CREATE INDEX token_usage_operation_time ON token_usage_events(account_id,operation,created_at)')
    conn.execute('CREATE INDEX token_usage_email ON token_usage_events(account_id,email_id,created_at)')


def migration_12(conn):
    conn.execute("""CREATE TABLE email_actions (
        action_id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        fingerprint TEXT NOT NULL CHECK(length(fingerprint)=64 AND fingerprint NOT GLOB '*[^0-9a-f]*'),
        action_type TEXT NOT NULL CHECK(action_type IN ('reply_required','approval_required','payment_required','document_required','meeting','review_required','follow_up_required','general_task')),
        title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 160),
        description TEXT NOT NULL CHECK(length(description)<=500),
        evidence TEXT NOT NULL CHECK(length(evidence) BETWEEN 1 AND 320),
        due_at TEXT,
        due_precision TEXT NOT NULL CHECK(due_precision IN ('exact_time','date_only','relative','unknown')),
        confidence TEXT NOT NULL CHECK(confidence IN ('low','medium','high')),
        extraction_source TEXT NOT NULL CHECK(extraction_source IN ('gemini','groq','local_heuristic','system')),
        status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','completed','dismissed','snoozed')),
        snoozed_until TEXT,
        revision INTEGER NOT NULL DEFAULT 0 CHECK(typeof(revision)='integer' AND revision>=0),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        completed_at TEXT,
        CHECK((due_precision='unknown' AND due_at IS NULL) OR (due_precision!='unknown' AND due_at IS NOT NULL)),
        CHECK((status='snoozed' AND snoozed_until IS NOT NULL) OR (status!='snoozed' AND snoozed_until IS NULL)),
        CHECK((status='completed' AND completed_at IS NOT NULL) OR (status!='completed' AND completed_at IS NULL)),
        UNIQUE(account_id,email_id,fingerprint),
        UNIQUE(account_id,action_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute("""CREATE TABLE action_reminders (
        reminder_id INTEGER PRIMARY KEY,
        action_id INTEGER NOT NULL,
        account_id TEXT NOT NULL,
        remind_at TEXT NOT NULL,
        channel TEXT NOT NULL DEFAULT 'dashboard' CHECK(channel IN ('dashboard','telegram')),
        status TEXT NOT NULL DEFAULT 'scheduled' CHECK(status IN ('scheduled','claimed','delivered','dismissed','retry','dead')),
        attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(typeof(attempt_count)='integer' AND attempt_count>=0),
        owner_token TEXT,
        next_retry_at REAL NOT NULL DEFAULT 0 CHECK(next_retry_at>=0),
        error_code TEXT CHECK(error_code IS NULL OR length(error_code) BETWEEN 1 AND 80),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(account_id,action_id,channel,remind_at),
        FOREIGN KEY(account_id,action_id) REFERENCES email_actions(account_id,action_id) ON DELETE CASCADE
    )""")
    conn.execute('CREATE INDEX email_actions_status_due ON email_actions(account_id,status,due_at,action_id)')
    conn.execute('CREATE INDEX email_actions_email ON email_actions(account_id,email_id,action_id)')
    conn.execute('CREATE INDEX action_reminders_due ON action_reminders(account_id,status,next_retry_at,remind_at,reminder_id)')
    conn.execute('CREATE INDEX action_reminders_action ON action_reminders(account_id,action_id,status)')


def migration_13(conn):
    conn.execute('''CREATE TABLE intelligence_mutation_limits (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        scope TEXT NOT NULL CHECK(scope IN ('reminder','reanalysis')),
        resource_hash TEXT NOT NULL CHECK(
            length(resource_hash)=64
            AND resource_hash NOT GLOB '*[^0-9a-f]*'),
        last_at REAL NOT NULL CHECK(last_at>=0),
        PRIMARY KEY(account_id,scope,resource_hash)
    )''')


def migration_14(conn):
    conn.execute('''CREATE TABLE intelligence_backfill_items (
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued'
            CHECK(status IN ('queued','running','retry','complete','dead')),
        error_code TEXT CHECK(
            error_code IS NULL OR length(error_code) BETWEEN 1 AND 80),
        requested_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY(account_id,email_id),
        FOREIGN KEY(account_id,email_id)
            REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )''')
    conn.execute('''CREATE INDEX intelligence_backfill_status
        ON intelligence_backfill_items(account_id,status,updated_at,email_id)''')


def migration_15(conn):
    # Security evidence per email (scam forensics, red-team). Derived from the
    # Gmail message and recaptured on demand, so it cascades with the email.
    conn.execute("""CREATE TABLE email_signals (
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        signals_version INTEGER NOT NULL CHECK(typeof(signals_version)='integer' AND signals_version>=1),
        thread_id TEXT CHECK(thread_id IS NULL OR length(thread_id) BETWEEN 1 AND 64),
        from_address TEXT NOT NULL DEFAULT '' CHECK(length(from_address)<=320),
        from_domain TEXT NOT NULL DEFAULT '' CHECK(length(from_domain)<=255),
        reply_to_domain TEXT NOT NULL DEFAULT '' CHECK(length(reply_to_domain)<=255),
        return_path_domain TEXT NOT NULL DEFAULT '' CHECK(length(return_path_domain)<=255),
        auth_spf TEXT NOT NULL CHECK(auth_spf IN ('pass','fail','softfail','neutral','none','temperror','permerror','policy','unknown')),
        auth_dkim TEXT NOT NULL CHECK(auth_dkim IN ('pass','fail','softfail','neutral','none','temperror','permerror','policy','unknown')),
        auth_dmarc TEXT NOT NULL CHECK(auth_dmarc IN ('pass','fail','softfail','neutral','none','temperror','permerror','policy','unknown')),
        list_unsubscribe TEXT NOT NULL DEFAULT '' CHECK(length(list_unsubscribe)<=2048),
        list_unsubscribe_post INTEGER NOT NULL DEFAULT 0 CHECK(list_unsubscribe_post IN (0,1)),
        links_json TEXT NOT NULL DEFAULT '[]' CHECK(length(links_json)<=131072 AND json_valid(links_json) AND json_type(links_json)='array'),
        hidden_text TEXT NOT NULL DEFAULT '' CHECK(length(hidden_text)<=1000),
        captured_at TEXT NOT NULL,
        PRIMARY KEY(account_id,email_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute('CREATE INDEX email_signals_thread ON email_signals(account_id,thread_id)')
    conn.execute('CREATE INDEX email_signals_from_domain ON email_signals(account_id,from_domain)')
    conn.execute("""CREATE TABLE signals_backfill_items (
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','running','retry','complete','dead')),
        attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(typeof(attempt_count)='integer' AND attempt_count>=0),
        next_retry_at REAL NOT NULL DEFAULT 0 CHECK(next_retry_at>=0),
        error_code TEXT CHECK(error_code IS NULL OR length(error_code) BETWEEN 1 AND 80),
        requested_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY(account_id,email_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute('CREATE INDEX signals_backfill_due ON signals_backfill_items(account_id,status,next_retry_at,requested_at)')


def migration_16(conn):
    # Scam/phishing report per email. Deterministic and recomputable: a new
    # risk version or newly captured signals simply replace the row.
    conn.execute("""CREATE TABLE email_risk (
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        risk_version TEXT NOT NULL CHECK(length(risk_version) BETWEEN 1 AND 40),
        score INTEGER NOT NULL CHECK(typeof(score)='integer' AND score BETWEEN 0 AND 100),
        band TEXT NOT NULL CHECK(band IN ('low','medium','high')),
        evidence_level TEXT NOT NULL CHECK(evidence_level IN ('full','content_only')),
        findings_json TEXT NOT NULL DEFAULT '[]' CHECK(length(findings_json)<=16384 AND json_valid(findings_json) AND json_type(findings_json)='array'),
        reviewed_at TEXT,
        computed_at TEXT NOT NULL,
        PRIMARY KEY(account_id,email_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute('CREATE INDEX email_risk_band ON email_risk(account_id,band,reviewed_at)')


def rebuild_check(conn, table, old, new):
    """Change one CHECK clause of a table, keeping its rows and indexes.

    SQLite cannot alter a constraint, so the table is recreated from its own
    stored definition with `old` replaced by `new`, filled, and swapped in.
    """
    import re
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()[0]
    if new in sql or (new.endswith(')') and new[:-1] in sql):
        return  # already rebuilt, or widened further by a later migration (a rewound test database)
    if sql.count(old) != 1:
        raise ValueError(f'Unexpected {table} definition')
    indexes = [row[0] for row in conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='index' AND tbl_name=? AND sql IS NOT NULL", (table,))]
    created = re.sub(rf'^CREATE TABLE\s+"?{table}"?', f'CREATE TABLE {table}_rebuild', sql, count=1)
    conn.execute(created.replace(old, new))
    conn.execute(f'INSERT INTO {table}_rebuild SELECT * FROM {table}')
    conn.execute(f'DROP TABLE {table}')
    conn.execute(f'ALTER TABLE {table}_rebuild RENAME TO {table}')
    for index in indexes:
        conn.execute(index)


def migration_17(conn):
    # The assistant features (ledger, Ask, follow-ups, daily brief) meter their
    # provider calls and rate-limit their user actions like earlier features.
    rebuild_check(
        conn, 'token_usage_events',
        "operation IN ('classification_analysis','local_shadow','document_embedding','query_embedding','manual_prediction','action_reanalysis')",
        "operation IN ('classification_analysis','local_shadow','document_embedding','query_embedding','manual_prediction','action_reanalysis','ledger_extraction','inbox_question','follow_up_draft','daily_brief')")
    rebuild_check(
        conn, 'intelligence_mutation_limits',
        "scope IN ('reminder','reanalysis')",
        "scope IN ('reminder','reanalysis','ledger_correction','question','follow_up','brief')")
    conn.execute("""CREATE TABLE ledger_entries (
        entry_id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('purchase','subscription','refund','bill','debit')),
        amount_minor INTEGER NOT NULL CHECK(typeof(amount_minor)='integer' AND amount_minor BETWEEN 1 AND 10000000000),
        currency TEXT NOT NULL CHECK(currency IN ('INR','USD','EUR','GBP')),
        merchant TEXT NOT NULL CHECK(length(merchant) BETWEEN 1 AND 80),
        occurred_at TEXT NOT NULL,
        renews_on TEXT CHECK(renews_on IS NULL OR (length(renews_on)=10 AND date(renews_on) IS NOT NULL)),
        period TEXT CHECK(period IS NULL OR period IN ('weekly','monthly','quarterly','yearly')),
        evidence TEXT NOT NULL DEFAULT '' CHECK(length(evidence)<=200),
        source TEXT NOT NULL CHECK(source IN ('local','gemini','groq')),
        extraction_version TEXT NOT NULL CHECK(length(extraction_version) BETWEEN 1 AND 40),
        user_corrected INTEGER NOT NULL DEFAULT 0 CHECK(user_corrected IN (0,1)),
        revision INTEGER NOT NULL DEFAULT 0 CHECK(typeof(revision)='integer' AND revision>=0),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE(account_id,email_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute('CREATE INDEX ledger_entries_time ON ledger_entries(account_id,occurred_at,entry_id)')
    conn.execute('CREATE INDEX ledger_entries_merchant ON ledger_entries(account_id,merchant)')
    conn.execute("""CREATE TABLE ledger_scans (
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        status TEXT NOT NULL CHECK(status IN ('done','not_transaction','retry','failed')),
        extraction_version TEXT NOT NULL CHECK(length(extraction_version) BETWEEN 1 AND 40),
        attempt_count INTEGER NOT NULL DEFAULT 0 CHECK(typeof(attempt_count)='integer' AND attempt_count>=0),
        next_retry_at REAL NOT NULL DEFAULT 0 CHECK(next_retry_at>=0),
        error_code TEXT CHECK(error_code IS NULL OR length(error_code) BETWEEN 1 AND 80),
        updated_at TEXT NOT NULL,
        PRIMARY KEY(account_id,email_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")
    conn.execute('CREATE INDEX ledger_scans_due ON ledger_scans(account_id,status,next_retry_at)')

def migration_18(conn):
    # "Ask your inbox": each question, its verified answer and a content-free
    # trace of the agent's steps (tool names and counts, never email text).
    conn.execute("""CREATE TABLE inbox_questions (
        question_id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        generation INTEGER NOT NULL CHECK(typeof(generation)='integer' AND generation>=0),
        question TEXT NOT NULL CHECK(length(question) BETWEEN 1 AND 300),
        status TEXT NOT NULL CHECK(status IN ('running','answered','unanswerable','unverified','failed','cancelled')),
        answer_json TEXT CHECK(answer_json IS NULL OR (length(answer_json)<=32768 AND json_valid(answer_json))),
        trace_json TEXT NOT NULL DEFAULT '[]' CHECK(length(trace_json)<=16384 AND json_valid(trace_json) AND json_type(trace_json)='array'),
        total_tokens INTEGER CHECK(total_tokens IS NULL OR (typeof(total_tokens)='integer' AND total_tokens>=0)),
        latency_ms INTEGER CHECK(latency_ms IS NULL OR (typeof(latency_ms)='integer' AND latency_ms>=0)),
        error_code TEXT CHECK(error_code IS NULL OR length(error_code) BETWEEN 1 AND 80),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    conn.execute('CREATE INDEX inbox_questions_recent ON inbox_questions(account_id,question_id DESC)')


def migration_19(conn):
    # Follow-ups: a cache of sent-mail headers, the user's learned style, and
    # each draft. MailMind never sends mail; drafts are copied by the user.
    conn.execute("""CREATE TABLE sent_messages (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        message_id TEXT NOT NULL CHECK(length(message_id) BETWEEN 1 AND 256),
        thread_id TEXT NOT NULL CHECK(length(thread_id) BETWEEN 1 AND 256),
        to_header TEXT NOT NULL DEFAULT '' CHECK(length(to_header)<=1000),
        subject TEXT NOT NULL DEFAULT '' CHECK(length(subject)<=300),
        snippet TEXT NOT NULL DEFAULT '' CHECK(length(snippet)<=300),
        sent_at INTEGER NOT NULL CHECK(typeof(sent_at)='integer' AND sent_at>=0),
        reply_state TEXT CHECK(reply_state IS NULL OR reply_state IN ('waiting','replied')),
        last_activity_at INTEGER CHECK(last_activity_at IS NULL OR last_activity_at>=0),
        fetched_at TEXT NOT NULL,
        PRIMARY KEY(account_id,message_id)
    )""")
    conn.execute('CREATE INDEX sent_messages_recent ON sent_messages(account_id,sent_at DESC)')
    conn.execute("""CREATE TABLE follow_up_style (
        account_id TEXT PRIMARY KEY REFERENCES accounts(account_id) ON DELETE CASCADE,
        profile_json TEXT NOT NULL CHECK(length(profile_json)<=4096 AND json_valid(profile_json)),
        computed_at TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE follow_ups (
        follow_up_id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        message_id TEXT NOT NULL CHECK(length(message_id) BETWEEN 1 AND 256),
        thread_id TEXT NOT NULL CHECK(length(thread_id) BETWEEN 1 AND 256),
        length TEXT NOT NULL CHECK(length IN ('short','standard')),
        status TEXT NOT NULL CHECK(status IN ('running','drafted','copied','dismissed','failed')),
        draft_text TEXT CHECK(draft_text IS NULL OR length(draft_text)<=6000),
        issues_json TEXT NOT NULL DEFAULT '[]' CHECK(length(issues_json)<=8192 AND json_valid(issues_json)),
        revised INTEGER NOT NULL DEFAULT 0 CHECK(revised IN (0,1)),
        summary_json TEXT NOT NULL DEFAULT '[]' CHECK(length(summary_json)<=8192 AND json_valid(summary_json)),
        references_json TEXT NOT NULL DEFAULT '[]' CHECK(length(references_json)<=4096 AND json_valid(references_json)),
        recipient TEXT NOT NULL DEFAULT '' CHECK(length(recipient)<=200),
        total_tokens INTEGER CHECK(total_tokens IS NULL OR total_tokens>=0),
        latency_ms INTEGER CHECK(latency_ms IS NULL OR latency_ms>=0),
        error_code TEXT CHECK(error_code IS NULL OR length(error_code) BETWEEN 1 AND 80),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    conn.execute('CREATE INDEX follow_ups_recent ON follow_ups(account_id,follow_up_id DESC)')


def migration_20(conn):
    # The daily brief: one row per generated brief, with its sections,
    # proposals (and the user's decisions) and a content-free agent trace.
    conn.execute("""CREATE TABLE daily_briefs (
        brief_id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        brief_date TEXT NOT NULL CHECK(length(brief_date)=10 AND date(brief_date) IS NOT NULL),
        status TEXT NOT NULL CHECK(status IN ('running','ready','partial','fallback','failed')),
        brief_json TEXT CHECK(brief_json IS NULL OR (length(brief_json)<=65536 AND json_valid(brief_json))),
        trace_json TEXT NOT NULL DEFAULT '[]' CHECK(length(trace_json)<=16384 AND json_valid(trace_json)),
        total_tokens INTEGER CHECK(total_tokens IS NULL OR total_tokens>=0),
        latency_ms INTEGER CHECK(latency_ms IS NULL OR latency_ms>=0),
        error_code TEXT CHECK(error_code IS NULL OR length(error_code) BETWEEN 1 AND 80),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )""")
    conn.execute('CREATE INDEX daily_briefs_recent ON daily_briefs(account_id,brief_id DESC)')


def migration_21(conn):
    # Money phase 1: two more kinds (investment, transfer), your decisions
    # (count / don't count a payment; a subscription is active, cancelled or
    # not a subscription), and cancellation notices found in your mail.
    rebuild_check(
        conn, 'ledger_entries',
        "kind IN ('purchase','subscription','refund','bill','debit')",
        "kind IN ('purchase','subscription','refund','bill','debit','investment','transfer')")
    conn.execute("""CREATE TABLE ledger_decisions (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        target TEXT NOT NULL CHECK(target IN ('entry','subscription')),
        target_key TEXT NOT NULL CHECK(length(target_key) BETWEEN 1 AND 200),
        decision TEXT NOT NULL CHECK(
            (target='entry' AND decision IN ('count','exclude')) OR
            (target='subscription' AND decision IN ('active','cancelled','not_subscription'))),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY(account_id,target,target_key)
    )""")
    conn.execute("""CREATE TABLE ledger_events (
        account_id TEXT NOT NULL,
        email_id TEXT NOT NULL,
        event TEXT NOT NULL CHECK(event IN ('cancelled')),
        merchant TEXT NOT NULL CHECK(length(merchant) BETWEEN 1 AND 80),
        sender_domain TEXT CHECK(sender_domain IS NULL OR length(sender_domain)<=253),
        occurred_at TEXT NOT NULL,
        evidence TEXT NOT NULL DEFAULT '' CHECK(length(evidence)<=200),
        PRIMARY KEY(account_id,email_id),
        FOREIGN KEY(account_id,email_id) REFERENCES email_logs(account_id,email_id) ON DELETE CASCADE
    )""")


def migration_22(conn):
    # Money phase 2: the category you chose for a merchant (applies to every
    # past and future payment from it; deleting the row undoes it).
    from .spending_categories import CHOOSABLE
    allowed = ','.join(f"'{key}'" for key in CHOOSABLE)
    conn.execute(f"""CREATE TABLE ledger_merchant_categories (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        merchant_key TEXT NOT NULL CHECK(length(merchant_key) BETWEEN 1 AND 120),
        category TEXT NOT NULL CHECK(category IN ({allowed})),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY(account_id,merchant_key)
    )""")


def migration_23(conn):
    # Plan-ahead reminders: one row per event and step, so none repeats; the
    # app shows them until dismissed; Telegram delivery state alongside.
    conn.execute("""CREATE TABLE plan_reminders (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        reminder_key TEXT NOT NULL CHECK(length(reminder_key) BETWEEN 1 AND 200),
        kind TEXT NOT NULL CHECK(kind IN ('festival','renewal','sip','trip')),
        title TEXT NOT NULL CHECK(length(title) BETWEEN 1 AND 120),
        body TEXT NOT NULL CHECK(length(body) BETWEEN 1 AND 400),
        event_day TEXT NOT NULL CHECK(length(event_day)=10 AND date(event_day) IS NOT NULL),
        created_at TEXT NOT NULL,
        dismissed_at TEXT,
        telegram_state TEXT NOT NULL DEFAULT 'pending' CHECK(telegram_state IN ('pending','sent','blocked')),
        telegram_attempts INTEGER NOT NULL DEFAULT 0 CHECK(typeof(telegram_attempts)='integer' AND telegram_attempts>=0),
        PRIMARY KEY(account_id,reminder_key)
    )""")
    conn.execute('CREATE INDEX plan_reminders_active ON plan_reminders(account_id,dismissed_at,event_day)')


def migration_24(conn):
    # Money phase 4: bank alerts from any bank, rules you teach once, and
    # values learned for masking.
    # - ledger_entries: a 'credit' kind (money received, never spending) and
    #   the facts a bank alert proves (bank, method, account ending, reference,
    #   payment address, whether the sender passed its checks, whether the
    #   date came from the email or from its arrival).
    rebuild_check(
        conn, 'ledger_entries',
        "kind IN ('purchase','subscription','refund','bill','debit','investment','transfer')",
        "kind IN ('purchase','subscription','refund','bill','debit','investment','transfer','credit')")
    present = {row[1] for row in conn.execute('PRAGMA table_info(ledger_entries)')}
    for column, rule in (
            ('bank', 'length(bank) BETWEEN 1 AND 60'),
            ('method', "method IN ('atm','upi','card','nach','neft','imps','rtgs','cheque','netbanking')"),
            ('account_hint', 'length(account_hint) BETWEEN 1 AND 8'),
            ('reference', 'length(reference) BETWEEN 1 AND 40'),
            ('payee_address', 'length(payee_address) BETWEEN 1 AND 120'),
            ('sender_verified', 'sender_verified IN (0,1)'),
            ('day_from_email', 'day_from_email IN (0,1)')):
        if column in present:
            continue  # a rewound test database keeps its columns
        conn.execute(f'ALTER TABLE ledger_entries ADD COLUMN {column} {"INTEGER" if column in ("sender_verified", "day_from_email") else "TEXT"} '
                     f'CHECK({column} IS NULL OR ({rule}))')
    # Two new categories: Wallet top-ups and Paid to people.
    from .spending_categories import CHOOSABLE
    old = ','.join(f"'{key}'" for key in CHOOSABLE if key not in ('wallet_topups', 'paid_to_person'))
    new = ','.join(f"'{key}'" for key in CHOOSABLE)
    rebuild_check(conn, 'ledger_merchant_categories', f'category IN ({old})', f'category IN ({new})')
    # Your rule for a payee: its company name, what kind of money it is, and
    # the other spellings and payment addresses that mean the same payee.
    conn.execute("""CREATE TABLE ledger_payee_rules (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        payee_key TEXT NOT NULL CHECK(length(payee_key) BETWEEN 1 AND 120),
        name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 80),
        kind TEXT NOT NULL CHECK(kind IN ('spending','investment','transfer','money_in')),
        aliases TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(aliases) AND length(aliases)<=4000),
        addresses TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(addresses) AND length(addresses)<=4000),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY(account_id,payee_key)
    )""")
    # A payee asked about once in Teach MailMind: answered or skipped, never asked again.
    conn.execute("""CREATE TABLE ledger_teach_state (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        payee_key TEXT NOT NULL CHECK(length(payee_key) BETWEEN 1 AND 120),
        state TEXT NOT NULL CHECK(state IN ('answered','skipped')),
        updated_at TEXT NOT NULL,
        PRIMARY KEY(account_id,payee_key)
    )""")
    # Values found in your mail that must never reach an AI provider.
    conn.execute("""CREATE TABLE ledger_learned_masks (
        account_id TEXT NOT NULL REFERENCES accounts(account_id) ON DELETE CASCADE,
        value TEXT NOT NULL CHECK(length(value) BETWEEN 3 AND 120),
        kind TEXT NOT NULL CHECK(kind IN ('reference','person','investment_payee','address')),
        created_at TEXT NOT NULL,
        PRIMARY KEY(account_id,value)
    )""")
    # Bank emails are read again by the bank-alert reader.
    from .bank_alerts import bank_of
    stale = [(row[0], row[1]) for row in conn.execute(
        'SELECT s.account_id,s.email_id,e.sender FROM ledger_scans s JOIN email_logs e '
        'ON e.account_id=s.account_id AND e.email_id=s.email_id') if bank_of(row[2])]
    conn.executemany('DELETE FROM ledger_scans WHERE account_id=? AND email_id=?', stale)


def migration_25(conn):
    # Tickets and bookings ("Total Fare", "booking is successful") are money
    # records too. Emails turned away before the receipt reader knew those
    # words are read again; nothing else is.
    from .ledger import BOOKING, is_transaction
    stale = [(row[0], row[1]) for row in conn.execute(
        "SELECT s.account_id,s.email_id,e.subject,e.body FROM ledger_scans s JOIN email_logs e "
        "ON e.account_id=s.account_id AND e.email_id=s.email_id WHERE s.status='not_transaction'")
        if BOOKING.search(f'{row[2]}\n{row[3]}') and is_transaction(row[2], row[3])]
    conn.executemany('DELETE FROM ledger_scans WHERE account_id=? AND email_id=?', stale)


def migration_26(conn):
    # Credit-card statements are read on this computer and always listed (as
    # not added). Statements an AI turned away before are read again.
    from .money_book import is_card_statement
    stale = [(row[0], row[1]) for row in conn.execute(
        "SELECT s.account_id,s.email_id,e.subject,e.body FROM ledger_scans s JOIN email_logs e "
        "ON e.account_id=s.account_id AND e.email_id=s.email_id WHERE s.status='not_transaction'")
        if is_card_statement(row[2], row[3])]
    conn.executemany('DELETE FROM ledger_scans WHERE account_id=? AND email_id=?', stale)


def migration_27(conn):
    # Credit-card bill reminders: a new kind of plan reminder.
    rebuild_check(conn, 'plan_reminders', "kind IN ('festival','renewal','sip','trip')",
                  "kind IN ('festival','renewal','sip','trip','card_bill')")
