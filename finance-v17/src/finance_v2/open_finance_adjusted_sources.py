"""Read the existing financial sources in one transaction for the adjusted projection."""
from dataclasses import dataclass, field, replace
from decimal import Decimal
from functools import lru_cache
from hashlib import sha256
import json
import re
import time

from .open_finance import SyncError
from .open_finance_analytics import _category
from .open_finance_classification import Classifier, Facts, classification_contract, encode, money, normalize
from .open_finance_query import civil
from .open_finance_registry import connection_views

ZERO = Decimal(0)
MAX_ROWS = 60000
PROJECTION_SECONDS = 10


def currency_code(value):
    return value if isinstance(value,str) and re.fullmatch(r'[A-Z]{3}',value) else None


def objects(value):
    return value if isinstance(value,dict) else {}


def decimal_text(value):
    return format(value,'f') if value is not None else None


@dataclass(frozen=True, slots=True)
class Source:
    ref: tuple
    amount: Decimal | None
    currency: str | None
    direction: str
    original_date: str | None
    date: str | None
    status: str | None
    nature: str
    category: str | None = None
    category_id: int | None = None
    subcategory: str | None = None
    subcategory_id: int | None = None
    ticker: str | None = None
    connection: str | None = None
    institution: str | None = None
    connector: str | None = None
    account: str | None = None
    card: str | None = None
    bill: tuple | None = None
    classification: dict = field(default_factory=dict)
    fingerprint: str | None = None
    reversed_on: str | None = None
    historical: bool = False
    installment: tuple | None = None
    description: str | None = None
    provider_transaction_date: str | None = None
    provider_bill_post_date: str | None = None
    provider_event_identity: str | None = None

    @property
    def valid(self):
        return (self.status=='POSTED' and self.amount is not None and self.currency is not None
                and self.date is not None and self.direction in ('incoming','outgoing')
                and self.classification.get('eligible_event',True))

    @property
    def is_bank(self):
        return self.ref[0]=='OF_TRANSACTION' and self.classification.get('product')=='BANK'

    def decision(self, value, facts):
        contract = classification_contract(value,facts)
        return replace(self, **_decision_fields(contract,self.category))


def _decision_fields(contract, category):
    return {'nature':contract['nature'],'category':contract.get('category') or category,
            'category_id':contract.get('category_id'),'subcategory':contract.get('subcategory'),
            'subcategory_id':contract.get('subcategory_id'),'ticker':contract.get('asset'),
            'classification':contract}


@dataclass(frozen=True, slots=True)
class Bill:
    ref: tuple
    date: str | None
    currency: str | None
    total: Decimal | None
    connection: str | None
    institution: str | None
    connector: str | None
    card: str
    fingerprint: str | None
    historical: bool = False


@dataclass
class Snapshot:
    sources: dict
    bills: dict
    links: list
    facts: dict
    coverage: list
    connections: dict
    today: str
    bindings: dict
    link_revision: int
    deadline: float | None = None
    broker_transfers: dict = field(default_factory=dict)
    account_products: dict = field(default_factory=dict)
    instrument_associations: dict = field(default_factory=dict)

    def guard(self):
        if self.deadline is not None and time.monotonic()>self.deadline:
            raise SyncError('QUERY_BUDGET_EXCEEDED',503)


def _bounded(db, sql, params=()):
    cursor = db.execute(sql+' LIMIT ?', (*params, MAX_ROWS+1))
    try:
        for index,row in enumerate(cursor):
            if index==MAX_ROWS:
                raise SyncError('PROJECTION_ROW_LIMIT',503)
            yield row
    finally:
        cursor.close()


def _official(db):
    sql = """SELECT 'EXPENSE_PAYMENT' AS kind,p.id,p.account_id,p.paid_on AS day,e.expense_date AS original,
                    p.amount_cents,e.category_id,c.name AS category,e.description,p.reversed_on,NULL AS card_id,
                    NULL AS invoice_id,NULL AS installment_series_id,NULL AS installment_number
             FROM expense_payments p JOIN expenses e ON e.id=p.expense_id JOIN categories c ON c.id=e.category_id
             UNION ALL
             SELECT 'REVENUE_RECEIPT',r.id,r.account_id,r.received_on,e.competence_date,
                    r.amount_cents,e.category_id,c.name,e.description,r.reversed_on,NULL,NULL,NULL,NULL
             FROM revenue_receipts r JOIN revenues e ON e.id=r.revenue_id JOIN categories c ON c.id=e.category_id
             UNION ALL
             SELECT 'LOCAL_CARD',e.id,i.payment_account_id,i.due_date,e.expense_date,
                    e.amount_cents,e.category_id,c.name,e.description,NULL,e.card_id,
                    i.id,e.installment_series_id,e.installment_number
             FROM expenses e JOIN invoices i ON i.id=e.invoice_id JOIN categories c ON c.id=e.category_id
             WHERE e.lifecycle_state='ACTIVE' AND e.planned_payment_method='CREDIT_CARD' AND i.state IN ('CLOSED','PAID')
             UNION ALL
             SELECT 'LOCAL_INVOICE_PAYMENT',p.id,p.account_id,p.paid_on,p.paid_on,p.amount_cents,
                    NULL,NULL,NULL,p.reversed_on,i.card_id,i.id,NULL,NULL
             FROM invoice_payments p JOIN invoices i ON i.id=p.invoice_id"""
    for row in _bounded(db,sql):
        kind = row['kind']
        nature = {'EXPENSE_PAYMENT':'EXPENSE','REVENUE_RECEIPT':'INCOME',
                  'LOCAL_CARD':'EXPENSE','LOCAL_INVOICE_PAYMENT':'CARD_PAYMENT'}[kind]
        ref = (kind,str(row['id']))
        yield Source(ref,Decimal(row['amount_cents']).scaleb(-2),'BRL',
                     'incoming' if kind=='REVENUE_RECEIPT' else 'outgoing',
                     row['original'], row['day'],'POSTED',nature,row['category'],row['category_id'],
                     account='local:'+str(row['account_id']) if row['account_id'] is not None else None,
                     card='local:'+str(row['card_id']) if row['card_id'] is not None else None,
                     bill=('LOCAL_INVOICE',str(row['invoice_id'])) if row['invoice_id'] is not None else None,
                     reversed_on=row['reversed_on'],
                     installment=(row['installment_series_id'],row['installment_number']) if row['installment_number'] is not None else None,
                     classification={'origin':'OFFICIAL','state':'CLASSIFIED','included':True,'participation':'DEFAULT'},
                     fingerprint=encode(dict(row)),description=row['description'])


def _provider(db, views, retain_facts):
    scope = encode(sorted(views))
    rows = _bounded(db, """SELECT r.connection_id,r.resource,r.parent_id,r.external_id,r.payload_json,
                    r.payload_hash,r.last_run_id,coalesce(s.sequence,0) AS first_sequence
             FROM of_resource_records r LEFT JOIN of_classification_import_order s ON s.run_id=r.first_run_id
             WHERE r.state='PRESENT' AND r.resource IN ('accounts','transactions','bills')
               AND r.connection_id IN (SELECT value FROM json_each(?))
             ORDER BY r.connection_id,r.resource,r.parent_id,r.external_id""", (scope,))
    accounts = {}
    bills = {}
    # Decoder and bounded memoization belong to this read transaction.
    decode_payload = json.JSONDecoder(parse_float=Decimal).decode
    normalize_text = lru_cache(maxsize=2048)(normalize)
    classifier = Classifier(db,views.keys(),normalize_text=normalize_text,
                            decode_decision=lru_cache(maxsize=1024)(json.loads))
    scopes = {cid:classifier.scope(cid) for cid in views}
    bill_links = {(r['connection_id'],r['source_parent_id'],r['source_external_id']):(r['target_external_id'],r['run_id'])
                  for r in _bounded(db, """SELECT connection_id,source_parent_id,source_external_id,target_external_id,run_id
                        FROM of_resource_links WHERE kind='TRANSACTION_BILL' AND state='MATCHED'
                          AND connection_id IN (SELECT value FROM json_each(?))""",(scope,))}
    sources = {}
    facts_index = {}
    # The query sorts each connection's accounts and bills before its transactions.
    for record in rows:
        cid, aid, tid = (record[key] for key in ('connection_id','parent_id','external_id'))
        view = views[cid]
        if record['resource']=='accounts':
            accounts[(cid,tid)] = json.loads(record['payload_json']).get('type')
            continue
        data = decode_payload(record['payload_json'])
        if record['resource']=='bills':
            ref = ('OF_BILL',cid,aid,tid)
            bills[ref] = Bill(ref,civil(data.get('dueDate')),currency_code(data.get('totalAmountCurrencyCode')),
                              money(data.get('totalAmount')),cid,view.institution,scopes[cid][0],
                              aid,record['payload_hash'],view.historical or not view.enabled)
            continue
        product = accounts.get((cid,aid))
        original = _category(data,cid)
        facts = Facts.from_observation(
            (cid,aid,tid),data,view.institution,product,original['key'],scopes[cid],
            record['first_sequence'],record['last_run_id'],normalize_text=normalize_text,
        )
        contract = classification_contract(classifier.classify(facts,original['key']),facts)
        meta = objects(data.get('creditCardMetadata'))
        matched_id, match_run = bill_links.get((cid,aid,tid),(None,None))
        expected = ('OF_BILL',cid,aid,matched_id)
        bill = expected if product=='CREDIT' and matched_id==meta.get('billId') and expected in bills else None
        ref = ('OF_TRANSACTION',*facts.key)
        fingerprint = encode([record['payload_hash'],record['last_run_id'],match_run,product])
        installment = (meta.get('installmentNumber'),meta.get('totalInstallments'))
        provider_id = data.get('providerId')
        provider_event = (sha256(encode([facts.connector_id,provider_id]).encode()).hexdigest()
                          if facts.connector_id and isinstance(provider_id,str) and 0<len(provider_id.strip())<=200 else None)
        sources[ref] = Source(
            ref,abs(facts.amount) if facts.amount is not None else None,currency_code(facts.currency),
            facts.direction,facts.date,facts.date,facts.status,connection=cid,
            institution=view.institution,connector=facts.connector_id,account=aid,
            card=aid if product=='CREDIT' else None,bill=bill,fingerprint=fingerprint,
            historical=view.historical or not view.enabled,description=facts.description,
            provider_transaction_date=civil(meta.get('transactionDateTime')),
            provider_bill_post_date=civil(meta.get('billPostDate')),provider_event_identity=provider_event,
            installment=installment if type(installment[0]) is int and type(installment[1]) is int else None,
            **_decision_fields(contract,original['name'] if original['key']!='missing' else None),
        )
        if facts.key in retain_facts:
            facts_index[ref] = facts
    coverage = [dict(row) for row in _bounded(db, """SELECT connection_id,resource,parent_id AS account_id,state,
                    last_complete_run_id,observed_at FROM of_collection_checkpoints
             WHERE resource IN ('transactions','bills') AND connection_id IN (SELECT value FROM json_each(?))
             ORDER BY connection_id,resource,parent_id""",(scope,))]
    return sources,bills,facts_index,coverage,classifier.bindings,accounts


def _broker_transfers(db, refs):
    if not refs:
        return {}
    rows = _bounded(db, """SELECT a.account_id,a.activity_id,a.provider_kind,a.date,a.currency,a.amount,
        a.description,c.institution FROM st_activities a JOIN st_accounts b ON b.id=a.account_id
        JOIN st_connections c ON c.id=b.connection_id
        WHERE a.kind='TRANSFER' AND b.state='AVAILABLE' AND c.archived=0 AND c.excluded=0
          AND (a.account_id,a.activity_id) IN
          (SELECT json_extract(value,'$[1]'),json_extract(value,'$[2]') FROM json_each(?))""",
        (encode(sorted(refs)),))
    result = {}
    for row in rows:
        amount,day,currency = money(row['amount']),civil(row['date']),currency_code(row['currency'])
        if amount is None or amount<=0 or not day or not currency:
            continue
        ref = ('ST_ACTIVITY',row['account_id'],row['activity_id'])
        result[ref] = Source(ref,amount,currency,'incoming',day,day,'POSTED','TRANSFER',
                             institution=row['institution'],account=row['account_id'],
                             fingerprint=encode(dict(row)),description=row['description'])
    return result


def load_snapshot(db, settings, today, deadline=None, *, retain_facts=(), broker_refs=()):
    views = connection_views(db,settings)
    sources,bills,facts,coverage,bindings,accounts = _provider(db,views,frozenset(retain_facts))
    sources.update((source.ref,source) for source in _official(db))
    sql = """SELECT i.id,i.card_id,i.due_date,
                    coalesce((SELECT r.new_total_cents FROM invoice_total_revisions r
                              WHERE r.invoice_id=i.id ORDER BY r.id DESC LIMIT 1),i.closed_total_cents) AS total
             FROM invoices i WHERE i.state IN ('CLOSED','PAID')"""
    for row in _bounded(db,sql):
        ref = ('LOCAL_INVOICE',str(row['id']))
        bills[ref] = Bill(ref,row['due_date'],'BRL',Decimal(row['total']).scaleb(-2) if row['total'] is not None else None,
                          None,None,None,'local:'+str(row['card_id']),encode(dict(row)))
    links = [{**dict(row),'definition':json.loads(row['definition'])}
             for row in _bounded(db,'''SELECT e.* FROM finance_projection_link_events e
                 JOIN finance_projection_current_links active ON active.link_id=e.link_id AND active.revision=e.revision
                 ORDER BY e.rowid''')]
    link_revision = db.execute('SELECT coalesce(max(rowid),0) FROM finance_projection_link_events').fetchone()[0]
    refs = set(broker_refs)
    refs.update(tuple(row['definition']['right']) for row in links if row['kind']=='CROSS_CURRENCY_TRANSFER')
    from collections import defaultdict
    from .open_finance_instrument_evidence import active_associations
    instruments = defaultdict(list)
    for row in active_associations(db):
        instruments[row['connection_id'],row['provider_ref']].append(row)
    snapshot = Snapshot(sources,bills,links,facts,coverage,views,str(today),bindings,link_revision,deadline,
                        _broker_transfers(db,refs),accounts,dict(instruments))
    snapshot.guard()
    return snapshot
