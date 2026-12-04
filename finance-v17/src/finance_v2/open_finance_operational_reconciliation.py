"""Conservative reconciliation suggestions over the current projection snapshot."""
from collections import Counter, defaultdict
from datetime import date, timedelta
from decimal import Decimal
import re

from .open_finance_adjusted_sources import decimal_text
from .open_finance_classification import normalize
from .open_finance_query import civil
from .open_finance_reconciliation import accepted_links, fields, invalid, snapshot_token

OWN_HINT = re.compile(r'^(?:pix |ted |doc )?transferencia (?:entre contas (?:proprias|mesma titularidade)|mesma titularidade)(?: |$)')
PAYROLL = re.compile(r'\b(?:salario|salarial|folha|portabilidade|pro labore|beneficio inss)\b')
REVERSAL = re.compile(r'^(?:estorno (?:parcial )?(?:de )?(?:pix|compra|anuidade)|devolucao (?:de )?pix|cancelamento de compra)(?: |$)')
MAX_TOLERANCE = 7


def _request(body):
    fields(body,(),('start','end','own_accounts','tolerance_days','offset','limit','kind'))
    start,end = body.get('start','0001-01-01'),body.get('end','9999-12-31')
    if not all(isinstance(day,str) and len(day)==10 and civil(day)==day for day in (start,end)) or start>end:
        invalid('INVALID_PERIOD')
    days,offset,limit = body.get('tolerance_days',2),body.get('offset',0),body.get('limit',25)
    if (type(days) is not int or not 0<=days<=MAX_TOLERANCE or type(offset) is not int or not 0<=offset<=60000
        or type(limit) is not int or not 1<=limit<=50):
        invalid()
    kind = body.get('kind')
    if kind not in (None,'OWN_TRANSFER','BILL_PAYMENT','REVERSAL'):
        invalid()
    accounts = body.get('own_accounts',[])
    if not isinstance(accounts,list) or len(accounts)>100:
        invalid()
    keys = set()
    for account in accounts:
        fields(account,('connection_id','account_id'))
        key = (account['connection_id'],account['account_id'])
        if (not all(isinstance(x,str) and 0<len(x)<=200 for x in key) or key in keys):
            invalid()
        keys.add(key)
    return start,end,days,offset,limit,kind,keys


def _days(day, distance):
    center = date.fromisoformat(day).toordinal()
    return (date.fromordinal(value).isoformat() for value in
            range(max(1,center-distance),min(date.max.toordinal(),center+distance)+1))


def _item(kind,status,reason,source,others=(),proposal=None):
    return {'kind':kind,'status':status,'reason':reason,'date':source.date,'amount':decimal_text(source.amount),
            'currency':source.currency,'description':source.description,'source':list(source.ref),
            'candidate_count':len(others),'candidates':[list(other.ref) for other in others[:5]],
            **({'proposal':proposal} if proposal else {})}


def _proposal(kind,left,right,reason):
    return {'kind':kind,'left':list(left.ref),'right':list(right.ref),'amount':decimal_text(left.amount),
            'currency':left.currency,'evidence':reason}


def _transfer_suggestions(sources, labels, accounts, allocated, days):
    index,movements = defaultdict(list),[]
    for source in sources:
        if not source.is_bank or source.ref[1:3] not in accounts or source.ref in allocated or not source.valid:
            continue
        desc = labels[source.ref]
        if (source.nature not in ('OWN_TRANSFER','UNKNOWN','INTERNAL') or not source.amount
            or PAYROLL.search(desc)):
            continue
        movements.append(source)
        index[source.direction,source.currency,source.amount,source.date].append(source)

    def candidates(source):
        direction = 'incoming' if source.direction=='outgoing' else 'outgoing'
        return [other for day in _days(source.date,days) for other in index[direction,source.currency,source.amount,day]
                if other.ref[1:3]!=source.ref[1:3]
                and (source.nature=='OWN_TRANSFER' or other.nature=='OWN_TRANSFER'
                     or (OWN_HINT.search(labels[source.ref]) and OWN_HINT.search(labels[other.ref])))]

    emitted = set()
    for source in movements:
        if source.nature!='OWN_TRANSFER' and not OWN_HINT.search(labels[source.ref]):
            continue
        pairs = candidates(source)
        status,reason,proposal = 'REVIEW','OWN_TRANSFER_COUNTERPART_UNOBSERVED',None
        if len(pairs)==1:
            other = pairs[0]
            reciprocal = candidates(other)
            if len(reciprocal)==1 and reciprocal[0].ref==source.ref:
                key = tuple(sorted((source.ref,other.ref)))
                if key in emitted:
                    continue
                emitted.add(key)
                status,reason = 'ELIGIBLE','OWNER_DECLARED_ACCOUNTS_UNIQUE_COUNTERPART'
                proposal = _proposal('OWN_TRANSFER',source,other,reason)
            else:
                reason = 'OWN_TRANSFER_AMBIGUOUS'
        elif pairs:
            reason = 'OWN_TRANSFER_AMBIGUOUS'
        yield _item('OWN_TRANSFER',status,reason,source,pairs,proposal)


def _bill_suggestions(snapshot, sources, allocated, books, links, days):
    credits,bills,detail = defaultdict(list),defaultdict(list),Counter()
    bank = []
    for bill in snapshot.bills.values():
        if not bill.historical and bill.date and bill.currency and bill.total is not None:
            bills[bill.connection,bill.card,bill.currency].append(bill)
    for source in sources:
        if source.card and source.bill and source.valid and source.direction=='outgoing' and source.nature!='CARD_PAYMENT':
            detail[source.bill]+=1
        if (source.nature!='CARD_PAYMENT' or source.classification.get('state')!='CLASSIFIED'
            or not source.amount or source.ref in allocated):
            continue
        if source.is_bank and source.direction=='outgoing' and source.valid:
            bank.append(source)
        if source.card and source.direction=='incoming' and source.status in ('POSTED','PENDING'):
            credits[source.connection,source.currency,source.amount,source.date].append(source)
    reserved = set()
    for link in links:
        if link['kind']!='BILL_PAYMENT':
            continue
        payment = snapshot.sources.get(tuple(link['left']))
        bill = snapshot.bills.get(tuple(link['right']))
        if payment and bill and bill.connection and payment.date and payment.amount is not None:
            reserved.update(other.ref for day in _days(payment.date,days)
                            for other in credits[payment.connection,payment.currency,payment.amount,day]
                            if other.card==bill.card and other.bill in (None,bill.ref))
    matches = {source.ref:[other for day in _days(source.date,days)
                           for other in credits[source.connection,source.currency,source.amount,day]
                           if other.ref not in reserved] for source in bank}
    use = Counter(other.ref for candidates in matches.values() for other in candidates)
    planned_totals = defaultdict(Decimal)
    for source in sorted(bank,key=lambda x:(x.date,x.ref)):
        pairs = matches[source.ref]
        reason,status,proposal = 'PAYMENT_FALLBACK_UNPROVEN','REVIEW',None
        if len(pairs)>1 or len(pairs)==1 and use[pairs[0].ref]>1:
            reason = 'PAYMENT_COUNTERPART_AMBIGUOUS'
        elif pairs:
            card = pairs[0]
            if not card.valid:
                reason = 'PAYMENT_COUNTERPART_PENDING'
            else:
                effective_days = set(_days(card.date,days))
                candidates = [b for b in bills[card.connection,card.card,card.currency]
                              if b.ref==card.bill or not card.bill and b.total==card.amount
                              and b.date in effective_days]
                if len(candidates)==1:
                    bill = candidates[0]
                    available = bill.total-books.used[bill.ref]-planned_totals[bill.ref]
                    if source.amount<=available:
                        planned_totals[bill.ref]+=source.amount
                        reason = 'CARD_LEDGER_AND_BILL_CONFIRMED' if detail[bill.ref] else 'CARD_LEDGER_CONFIRMED_DETAIL_ABSENT'
                        status,proposal = 'ELIGIBLE',_proposal('BILL_PAYMENT',source,bill,reason)
                    else:
                        reason = 'PAYMENT_EXCEEDS_BILL'
                elif candidates:
                    reason = 'PAYMENT_BILL_AMBIGUOUS'
                else:
                    reason = 'PAYMENT_BILL_UNPROVEN'
        yield _item('BILL_PAYMENT',status,reason,source,pairs,proposal)


def _reversal_suggestions(sources, labels):
    purchases = defaultdict(list)
    for source in sources:
        if source.valid and source.direction=='outgoing' and source.nature in ('EXPENSE','CHARGE','UNKNOWN','TAX'):
            purchases[source.ref[1:3],source.currency,labels[source.ref]].append(source)
    for source in sources:
        if not source.valid or source.direction!='incoming' or source.nature not in ('REVERSAL','UNKNOWN'):
            continue
        match = REVERSAL.match(labels[source.ref])
        if not match or not source.amount:
            continue
        merchant = labels[source.ref][match.end():].strip()
        partial = ' parcial ' in match[0]
        before = date.fromisoformat(source.date).toordinal()
        candidates = [other for other in purchases[source.ref[1:3],source.currency,merchant]
                      if 0<=before-date.fromisoformat(other.date).toordinal()<=120
                      and (other.amount==source.amount or partial and other.amount>source.amount)]
        reason = ('REVERSAL_COUNTERPART_UNPROVEN' if not candidates else 'REVERSAL_COUNTERPART_AMBIGUOUS'
                  if len(candidates)>1 else 'REVERSAL_PARTIAL_MATCH' if partial else 'REVERSAL_EXACT_MATCH')
        yield _item('REVERSAL','REVIEW',reason,source,candidates)


def suggestions(snapshot,body):
    start,end,days,offset,limit,kind,accounts = _request(body)
    books,links,_ = accepted_links(snapshot)
    allocated = {tuple(link[side]) for link in links for side in ('left','right')
                 if side in link and link[side][0]=='OF_TRANSACTION'}
    sources = [source for source in snapshot.sources.values() if source.ref[0]=='OF_TRANSACTION'
               and not source.historical and source.date and source.currency and source.amount is not None]
    labels = {source.ref:normalize(source.description or '') for source in sources}
    available_accounts = {source.ref[1:3] for source in sources if source.is_bank}
    if accounts-available_accounts:
        invalid('RECONCILIATION_OWN_ACCOUNT_UNAVAILABLE',404)
    entries = []
    if kind in (None,'OWN_TRANSFER'):
        entries.extend(_transfer_suggestions(sources,labels,accounts,allocated,days))
    if kind in (None,'BILL_PAYMENT'):
        entries.extend(_bill_suggestions(snapshot,sources,allocated,books,links,days))
    if kind in (None,'REVERSAL'):
        entries.extend(_reversal_suggestions(sources,labels))
    ordered = sorted((entry for entry in entries if start<=entry['date']<=end),
                     key=lambda entry:(entry['date'],entry['kind'],entry['source']))
    items = ordered[offset:offset+limit]
    eligible = [entry for entry in items if 'proposal' in entry]
    if eligible:
        token = snapshot_token(snapshot)
        for entry in eligible:
            entry['proposal']['evidence'] = f"OPERATIONAL:{entry['reason']}:{token}"
    snapshot.guard()
    return {'contract':'FINANCE-RECONCILIATION-SUGGESTIONS/1','total':len(ordered),'offset':offset,
            'counts':dict(Counter(entry['reason'] for entry in ordered)),'items':items}
