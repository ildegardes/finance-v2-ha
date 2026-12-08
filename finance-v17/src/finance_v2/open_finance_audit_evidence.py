"""Occurrence and brokerage evidence read independently of ledger allocations."""
from collections import defaultdict
from decimal import Decimal

from .open_finance_adjusted_sources import Source, _bounded, currency_code, decimal_text
from .open_finance_classification import money


def recurring(db, scope, today):
    sql = """WITH occurrences AS (
        SELECT 'outgoing' AS direction, e.id, e.recurring_series_id AS series, e.description,
               e.expense_date AS competence, e.due_date AS due, e.amount_cents AS planned,
               e.account_id, e.card_id, e.category_id, c.name AS category
        FROM expenses e JOIN categories c ON c.id=e.category_id
        WHERE e.recurring_series_id IS NOT NULL AND e.lifecycle_state='ACTIVE'
        UNION ALL
        SELECT 'incoming', e.id, o.series_id, e.description, e.competence_date, e.expected_on,
               e.amount_cents, e.account_id, NULL, e.category_id, c.name
        FROM revenue_recurring_occurrences o JOIN revenues e ON e.id=o.revenue_id
        JOIN categories c ON c.id=e.category_id WHERE e.lifecycle_state='ACTIVE'
    )
    SELECT o.*, p.id AS payment_id, p.amount_cents AS paid, p.account_id AS paid_account, p.paid_on AS paid_date
    FROM occurrences o LEFT JOIN expense_payments p
      ON o.direction='outgoing' AND p.expense_id=o.id AND p.paid_on<=?
      AND (p.reversed_on IS NULL OR p.reversed_on>?)
    WHERE o.direction='outgoing' AND (o.competence BETWEEN ? AND ? OR o.due BETWEEN ? AND ?
          OR p.paid_on BETWEEN ? AND ?)
    UNION ALL
    SELECT o.*, p.id, p.amount_cents, p.account_id, p.received_on
    FROM occurrences o LEFT JOIN revenue_receipts p
      ON o.direction='incoming' AND p.revenue_id=o.id AND p.received_on<=?
      AND (p.reversed_on IS NULL OR p.reversed_on>?)
    WHERE o.direction='incoming' AND (o.competence BETWEEN ? AND ? OR o.due BETWEEN ? AND ?
          OR p.received_on BETWEEN ? AND ?)
    ORDER BY direction,id,payment_id"""
    period = (today,today,scope.start,scope.end,scope.start,scope.end,scope.start,scope.end)
    groups = defaultdict(list)
    for row in _bounded(db,sql,(*period,*period)):
        if row['competence']<=today or row['paid_date']:
            groups[row['direction'],row['id']].append(dict(row))
    return groups


def local(value):
    return f'local:{value}' if value is not None else None


def recurrence_rows(groups):
    for (direction,id), rows in groups.items():
        row = rows[0]
        incoming = direction=='incoming'
        planned = Decimal(row['planned']).scaleb(-2)
        booked = [payment for payment in rows if payment['payment_id'] is not None]
        settled = Decimal(sum(payment['paid'] for payment in booked)).scaleb(-2)
        accounts = sorted({local(payment['paid_account']) for payment in booked if payment['paid_account'] is not None})
        ref = ('REVENUE_OCCURRENCE' if incoming else 'EXPENSE_OCCURRENCE',str(id))
        source = Source(ref,planned,'BRL',direction,row['competence'],row['due'],'POSTED' if booked else 'PENDING',
                        'INCOME' if incoming else 'EXPENSE',row['category'],row['category_id'],
                        account=local(row['account_id']),card=local(row['card_id']),description=row['description'],
                        classification={'state':'CLASSIFIED'})
        flags = []
        if not booked:
            flags.append('RECURRING_CARD_STATEMENT_REQUIRED' if source.card else 'RECURRING_PAYMENT_UNOBSERVED')
        elif settled != planned:
            flags.append('RECURRING_AMOUNT_DIVERGES')
        if source.account and any(account!=source.account for account in accounts):
            flags.append('RECURRING_ACCOUNT_DIVERGES')
        if any(payment['paid_date'][:7]!=row['competence'][:7] for payment in booked):
            flags.append('RECURRING_COMPETENCE_DIFFERS')
        yield source, flags, {
            'series_id':str(row['series']), 'planned_amount':decimal_text(planned),
            'observed_local_amount':decimal_text(settled), 'difference':decimal_text(settled-planned),
            'observed_local_accounts':accounts,
            'payments':[['REVENUE_RECEIPT' if incoming else 'EXPENSE_PAYMENT',str(p['payment_id'])] for p in booked],
        }


def brokerage(db, scope, today):
    sql = """SELECT a.account_id, a.activity_id, a.kind, a.provider_kind, a.date, a.settled,
                    a.currency, a.amount, a.fee, a.description, c.institution
             FROM st_activities a JOIN st_accounts b ON b.id=a.account_id
             JOIN st_connections c ON c.id=b.connection_id
             WHERE a.date BETWEEN ? AND ? AND b.state='AVAILABLE' AND c.archived=0 AND c.excluded=0
             ORDER BY a.account_id,a.activity_id"""
    return [dict(row) for row in _bounded(db,sql,(scope.start,min(scope.end,today)))]


def broker_rows(rows):
    for row in rows:
        signed = money(row['amount'])
        source = Source(('ST_ACTIVITY',row['account_id'],row['activity_id']),
                        abs(signed) if signed is not None else None,currency_code(row['currency']),
                        'outgoing' if signed is not None and signed<0 else 'incoming',
                        row['date'],row['date'],'POSTED',row['kind'],
                        institution=row['institution'],account=row['account_id'],description=row['description'])
        yield source, {'operation_kind':row['kind'],'provider_kind':row['provider_kind'],
                       'operation_date':row['date'],'settlement_date':row['settled'],
                       'provider_amount':decimal_text(signed),'provider_fee':decimal_text(money(row['fee']))}
