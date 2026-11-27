"""Routes for the Money tab."""
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo

from src.intelligence_contract import DEFAULT_TIMEZONE

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from src.ledger import KINDS, MAX_MERCHANT_CHARS, MAX_MINOR
from fastapi.responses import Response

from src.ledger_store import (ENTRY_FILTERS, METHOD_FILTERS, DecisionRejected, EntryConflict, correct_entry, export_csv, investments,
                              ledger_summary, list_entries, list_rules, local_month, plan_ahead, remove_rule,
                              review_queue, set_category, set_decision, subscriptions, teach_answer, teach_queue)
from src.payee_rules import RULE_KINDS
from src.spending_categories import CHOOSABLE, KEYS as CATEGORY_KEYS
from src.money_book import ENTRY_DECISIONS, SUBSCRIPTION_DECISIONS

MONTH = r'^\d{4}-(0[1-9]|1[0-2])$'


class EntryCorrection(BaseModel):
    expected_revision: int = Field(ge=0)
    amount_minor: int | None = Field(default=None, ge=1, le=MAX_MINOR)
    merchant: str | None = Field(default=None, min_length=1, max_length=MAX_MERCHANT_CHARS)
    kind: Literal[KINDS] | None = None

    @model_validator(mode='after')
    def something(self):
        if self.amount_minor is None and self.merchant is None and self.kind is None:
            raise ValueError('Change the amount, merchant or kind')
        if self.merchant is not None:
            self.merchant = ' '.join(self.merchant.split())
            if not self.merchant:
                raise ValueError('Enter a merchant name')
        return self


class Decision(BaseModel):
    """Count or don't count one payment (key: its email ID); or say a
    subscription (key: from the subscriptions list) is active, cancelled or
    not a subscription. decision=null undoes your choice."""
    target: Literal['entry', 'subscription']
    key: str = Field(min_length=1, max_length=200)
    decision: Literal[(*ENTRY_DECISIONS, *SUBSCRIPTION_DECISIONS)] | None

    @model_validator(mode='after')
    def matches(self):
        allowed = ENTRY_DECISIONS if self.target == 'entry' else SUBSCRIPTION_DECISIONS
        if self.decision is not None and self.decision not in allowed:
            raise ValueError(f'For {self.target}, decision must be one of {", ".join(allowed)} or null')
        return self


class TeachAnswer(BaseModel):
    """Teach MailMind about one payee, once: what the money is, the company
    name to show and its category (a rule for every past and future payment
    from it), or skip (remembered: never asked again)."""
    payee_key: str = Field(min_length=1, max_length=120)
    action: Literal['answer', 'skip']
    name: str | None = Field(default=None, min_length=1, max_length=80)
    kind: Literal[RULE_KINDS] | None = None
    category: Literal[CHOOSABLE] | None = None

    @model_validator(mode='after')
    def complete(self):
        if self.action == 'answer' and self.kind is None:
            raise ValueError('Say what kind of money this is')
        if self.name is not None:
            self.name = ' '.join(self.name.split())
            if not self.name:
                raise ValueError('Enter a company name')
        return self


class CategoryChoice(BaseModel):
    """Put every payment from one merchant (its key, from any entry) in a
    category; category=null undoes it."""
    merchant_key: str = Field(min_length=1, max_length=120)
    category: Literal[CHOOSABLE] | None


def register(application, session):
    def enabled():
        if not application.state.settings.ledger_enabled:
            raise HTTPException(404, 'The Money tab is switched off (MAILMIND_LEDGER_ENABLED).')

    def identity(context):
        return {'account_id': context.account_id, 'generation': context.generation}

    @application.get('/ledger/summary')
    def summary(month: str | None = Query(None, pattern=MONTH), context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), **ledger_summary(conn, context.account_id, month or local_month())}

    @application.get('/ledger/entries')
    def entries(month: str | None = Query(None, pattern=MONTH), merchant: str | None = Query(None, max_length=80),
                status: Literal[ENTRY_FILTERS] = Query('all'),
                category: Literal[CATEGORY_KEYS] | None = Query(None), kind: Literal[KINDS] | None = Query(None),
                search: str | None = Query(None, max_length=80), method: Literal[METHOD_FILTERS] | None = Query(None),
                limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=100000),
                context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            rows, total = list_entries(conn, context.account_id, month=month, merchant=merchant, status=status,
                                       category=category, kind=kind, search=search, method=method,
                                       limit=limit, offset=offset)
        return {**identity(context), 'entries': rows, 'total': total, 'limit': limit, 'offset': offset,
                'status': status}

    @application.get('/ledger/export.csv')
    def export(month: str | None = Query(None, pattern=MONTH), status: Literal[ENTRY_FILTERS] = Query('all'),
               category: Literal[CATEGORY_KEYS] | None = Query(None), kind: Literal[KINDS] | None = Query(None),
               search: str | None = Query(None, max_length=80), method: Literal[METHOD_FILTERS] | None = Query(None),
               context=Depends(session)):
        # Built on this computer from the same book and filters as the list.
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            text = export_csv(conn, context.account_id, month=month, status=status, category=category, kind=kind,
                              search=search, method=method)
        name = f'mailmind-transactions-{month or "all"}.csv'
        return Response('\ufeff' + text, media_type='text/csv; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{name}"', 'Cache-Control': 'no-store'})

    @application.put('/ledger/categories')
    def choose_category(payload: CategoryChoice, context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context) as conn:
            try:
                found = set_category(conn, context.account_id, payload.merchant_key, payload.category)
            except DecisionRejected as error:
                raise HTTPException(409, str(error)) from None
        if not found:
            raise HTTPException(404, 'No payment from this merchant belongs to the connected account.')
        return {**identity(context), 'merchant_key': payload.merchant_key, 'category': payload.category,
                'message': 'Undone. Every payment from this merchant follows the rules again.' if payload.category is None
                else 'Saved. Every payment from this merchant is in this category now.'}

    @application.get('/ledger/teach')
    def teach(context=Depends(session)):
        # Each payee MailMind could not place, once (never one you answered or skipped).
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), **teach_queue(conn, context.account_id)}

    @application.put('/ledger/teach')
    def teach_payee(payload: TeachAnswer, context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context) as conn:
            try:
                found = teach_answer(conn, context.account_id, payload.payee_key, skip=payload.action == 'skip',
                                     name=payload.name, kind=payload.kind, category=payload.category)
            except (DecisionRejected, ValueError) as error:
                raise HTTPException(409, str(error)) from None
        if not found:
            raise HTTPException(404, 'No payment to this payee belongs to the connected account.')
        return {**identity(context), 'payee_key': payload.payee_key, 'action': payload.action,
                'message': 'Skipped. MailMind will not ask about this payee again.' if payload.action == 'skip'
                else 'Saved. Every past and future payment to this payee follows your answer.'}

    @application.get('/ledger/rules')
    def rules(context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), **list_rules(conn, context.account_id)}

    @application.delete('/ledger/rules/{payee_key}')
    def delete_rule(payee_key: str, context=Depends(session)):
        enabled()
        if not 1 <= len(payee_key) <= 120:
            raise HTTPException(422, 'Unknown payee.')
        with application.state.accounts.guard(context) as conn:
            found = remove_rule(conn, context.account_id, payee_key)
        if not found:
            raise HTTPException(404, 'There is no rule for this payee.')
        return {**identity(context), 'payee_key': payee_key,
                'message': 'Undone. Payments to this payee follow the built-in rules again.'}

    @application.get('/ledger/plan')
    def plan(context=Depends(session)):
        # Festivals, trips and the next 30 days, from this account's history.
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), **plan_ahead(conn, context.account_id)}

    @application.get('/ledger/reminders')
    def reminders(context=Depends(session)):
        from src.plan_reminders import DISCLAIMER, active
        enabled()
        today = datetime.now(ZoneInfo(DEFAULT_TIMEZONE)).date()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), 'reminders': active(conn, context.account_id, today), 'disclaimer': DISCLAIMER}

    @application.post('/ledger/reminders/{key:path}/dismiss')
    def dismiss_reminder(key: str, context=Depends(session)):
        from src.database import utc_timestamp
        enabled()
        if not 1 <= len(key) <= 200:
            raise HTTPException(422, 'Unknown reminder.')
        with application.state.accounts.guard(context) as conn:
            cursor = conn.execute('UPDATE plan_reminders SET dismissed_at=? WHERE account_id=? AND reminder_key=? AND dismissed_at IS NULL',
                                  (utc_timestamp(), context.account_id, key))
        if not cursor.rowcount:
            raise HTTPException(404, 'This reminder does not belong to the connected account, or is already dismissed.')
        return {**identity(context), 'key': key, 'message': 'Reminder dismissed.'}

    @application.get('/ledger/review')
    def review(context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), **review_queue(conn, context.account_id)}

    @application.patch('/ledger/entries/{entry_id}')
    def correct(entry_id: int, payload: EntryCorrection, context=Depends(session)):
        # Your correction wins: later rescans never overwrite this row.
        enabled()
        changes = payload.model_dump(exclude={'expected_revision'}, exclude_none=True)
        with application.state.accounts.guard(context) as conn:
            try:
                entry = correct_entry(conn, context.account_id, entry_id, payload.expected_revision, changes)
            except EntryConflict:
                raise HTTPException(409, 'This entry changed since you opened it. Refresh and try again.') from None
        if entry is None:
            raise HTTPException(404, 'This entry does not belong to the connected account.')
        return {**identity(context), 'entry': entry, 'message': 'Saved. Your correction is kept.'}

    @application.put('/ledger/decisions')
    def decide(payload: Decision, context=Depends(session)):
        # Totals are recalculated from the book on the next read.
        enabled()
        with application.state.accounts.guard(context) as conn:
            try:
                found = set_decision(conn, context.account_id, payload.target, payload.key, payload.decision)
            except DecisionRejected as error:
                raise HTTPException(409, str(error)) from None
        if not found:
            raise HTTPException(404, 'Nothing with this key belongs to the connected account.')
        return {**identity(context), 'target': payload.target, 'key': payload.key, 'decision': payload.decision,
                'message': 'Undone. Totals recalculated.' if payload.decision is None else 'Saved. Totals recalculated.'}

    @application.get('/ledger/investments')
    def invested(month: str | None = Query(None, pattern=MONTH), context=Depends(session)):
        # Parsed from the saved confirmations on every read; nothing is stored.
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), **investments(conn, context.account_id, month or local_month())}

    @application.get('/ledger/subscriptions')
    def recurring(context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            return {**identity(context), **subscriptions(conn, context.account_id)}
