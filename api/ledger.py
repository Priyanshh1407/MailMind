"""Routes for the Money tab."""
from typing import Literal

from fastapi import Depends, HTTPException, Query
from pydantic import BaseModel, Field, model_validator

from src.ledger import KINDS, MAX_MERCHANT_CHARS, MAX_MINOR
from src.ledger_store import (ENTRY_FILTERS, DecisionRejected, EntryConflict, correct_entry, investments,
                              ledger_summary, list_entries, local_month, set_decision, subscriptions)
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
                limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0, le=100000),
                context=Depends(session)):
        enabled()
        with application.state.accounts.guard(context, connected='read', readonly=True) as conn:
            rows, total = list_entries(conn, context.account_id, month=month, merchant=merchant, status=status,
                                       limit=limit, offset=offset)
        return {**identity(context), 'entries': rows, 'total': total, 'limit': limit, 'offset': offset,
                'status': status}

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
